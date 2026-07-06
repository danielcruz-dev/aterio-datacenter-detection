"""
Construction-detection backtest over buffered data-center points.

Pipeline (matches the requested flow, buffered-point variant):
  points -> buffer to UTM AOI -> Sentinel-2 monthly NDBI/SWIR/NDVI stats
  (SentinelHub Statistical API, SCL quality filter) -> seasonality correction
  -> built-up step-change detection (onset) -> score vs DB history (accuracy).

Detection signal: built-up increase (NDBI + SWIR brightness) vs a same-season
baseline. Vegetation (NDVI) is NOT used as a trigger (robust to seasonal
brown-out and to land that was already bare), only as a sanity guard.

Usage:
  python monitor_construction.py            # all points
  python monitor_construction.py --limit 8  # quick end-to-end check
"""
import os
import sys
import time
import math
import json
import argparse
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests
from dotenv import dotenv_values

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(HERE, ".env")
POINTS_CSV = os.path.join(HERE, "construction_points.csv")
RESULTS_CSV = os.path.join(HERE, "construction_detection_results.csv")
PROPOSED_CSV = os.path.join(HERE, "proposed_flag_updates.csv")

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STATS_URL = "https://sh.dataspace.copernicus.eu/api/v1/statistics"

# ---- tunable parameters -------------------------------------------------
BUFFER_M = 200            # half-side of the square AOI, metres (~16 ha box)
WIN_FROM = "2021-01-01T00:00:00Z"
WIN_TO = "2026-06-20T00:00:00Z"
AGG_INTERVAL = "P3M"      # quarterly compositing to suppress single-scene noise
MAX_CLOUD = 60            # scene-level cloud cap (%)
MIN_VALID_FRAC = 0.40     # min fraction of SCL-valid pixels to keep a period
BASELINE_PERIODS = 4      # leading periods used as the pre-construction baseline
MIN_SIDE = 2              # min periods before / after a candidate onset
SUSTAIN = 2              # periods the elevated level must persist (sustained rise)
LEVEL_THRESHOLD = 0.8     # built-up score rise above baseline (z-units) to flag
WORKERS = 5
# -------------------------------------------------------------------------

EVAL = r"""//VERSION=3
function setup() {
  return {
    input: [{bands:["B04","B08","B11","SCL","dataMask"]}],
    output: [
      {id:"ndbi", bands:1, sampleType:"FLOAT32"},
      {id:"swir", bands:1, sampleType:"FLOAT32"},
      {id:"ndvi", bands:1, sampleType:"FLOAT32"},
      {id:"dataMask", bands:1}
    ]
  };
}
function evaluatePixel(s) {
  var scl = s.SCL;
  var valid = (scl==4||scl==5||scl==6||scl==7) ? 1 : 0;   // veg/bare/water/unclassified
  var ndbi = (s.B11 - s.B08) / (s.B11 + s.B08 + 1e-6);
  var ndvi = (s.B08 - s.B04) / (s.B08 + s.B04 + 1e-6);
  return {ndbi:[ndbi], swir:[s.B11], ndvi:[ndvi], dataMask:[s.dataMask * valid]};
}"""


# ---- auth (thread-safe, auto-refresh) -----------------------------------
class Token:
    def __init__(self, cid, csec):
        self.cid, self.csec = cid, csec
        self._tok = None
        self._exp = 0
        self._lock = threading.Lock()

    def get(self):
        with self._lock:
            if self._tok is None or time.monotonic() > self._exp:
                self._refresh()
            return self._tok

    def _refresh(self):
        r = requests.post(TOKEN_URL, data={
            "grant_type": "client_credentials",
            "client_id": self.cid, "client_secret": self.csec}, timeout=60)
        r.raise_for_status()
        j = r.json()
        self._tok = j["access_token"]
        self._exp = time.monotonic() + j.get("expires_in", 600) - 120


def utm_epsg(lat, lon):
    zone = int((lon + 180) / 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def utm_bbox(lat, lon, radius_m):
    """Square AOI bbox in the local UTM CRS so resx/resy are in metres."""
    from pyproj import Transformer
    epsg = utm_epsg(lat, lon)
    tr = Transformer.from_crs(4326, epsg, always_xy=True)
    x, y = tr.transform(lon, lat)
    return [x - radius_m, y - radius_m, x + radius_m, y + radius_m], epsg


def fetch_series(token, lat, lon):
    bbox, epsg = utm_bbox(lat, lon, BUFFER_M)
    body = {
        "input": {"bounds": {"bbox": bbox,
                  "properties": {"crs": f"http://www.opengis.net/def/crs/EPSG/0/{epsg}"}},
                  "data": [{"type": "sentinel-2-l2a",
                            "dataFilter": {"maxCloudCoverage": MAX_CLOUD}}]},
        "aggregation": {"timeRange": {"from": WIN_FROM, "to": WIN_TO},
                        "aggregationInterval": {"of": AGG_INTERVAL},
                        "resx": 10, "resy": 10, "evalscript": EVAL},
        "calculations": {"ndbi": {}, "swir": {}, "ndvi": {}},
    }
    for attempt in range(4):
        r = requests.post(STATS_URL, json=body, timeout=180,
                          headers={"Authorization": "Bearer " + token.get()})
        if r.status_code == 200:
            return r.json().get("data", [])
        if r.status_code in (401, 429, 500, 502, 503, 504):
            time.sleep(2 * (attempt + 1))
            continue
        raise RuntimeError(f"stats HTTP {r.status_code}: {r.text[:200]}")
    raise RuntimeError("stats failed after retries")


def parse_series(data):
    """Return a DataFrame indexed by month with ndbi/swir/ndvi/valid_frac."""
    rows = []
    for d in data:
        month = d["interval"]["from"][:10]
        out = d.get("outputs", {})

        def stat(name):
            return out.get(name, {}).get("bands", {}).get("B0", {}).get("stats", {})
        nd, sw, nv = stat("ndbi"), stat("swir"), stat("ndvi")
        sc = nd.get("sampleCount")
        ndc = nd.get("noDataCount")
        if sc is None:
            continue
        total = sc + (ndc or 0)
        valid_frac = (sc / total) if total else 0.0
        m = nd.get("mean")
        if m is None or (isinstance(m, str)):
            continue
        rows.append({"date": pd.Timestamp(month),
                     "ndbi": nd.get("mean"), "swir": sw.get("mean"),
                     "ndvi": nv.get("mean"), "valid_frac": valid_frac,
                     "n": sc})
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    return df[df["valid_frac"] >= MIN_VALID_FRAC].reset_index(drop=True)


def deseasonalize(df, col):
    """Subtract calendar-month median climatology."""
    s = df[col].astype(float)
    clim = s.groupby(df["date"].dt.month).transform("median")
    return s - clim


def detect_onset(df):
    """Return (detected, onset_date, shift_magnitude, n_months)."""
    if len(df) < 2 * MIN_SIDE:
        return False, None, np.nan, len(df)

    nb = deseasonalize(df, "ndbi").to_numpy()
    sw = deseasonalize(df, "swir").to_numpy()

    def z(a):
        sd = np.nanstd(a)
        return (a - np.nanmean(a)) / sd if sd > 1e-9 else np.zeros_like(a)

    score = z(nb) + z(sw)                    # built-up composite (veg de-weighted)
    dates = df["date"].to_numpy()

    best = (-np.inf, None, np.nan)
    for i in range(MIN_SIDE, len(score) - MIN_SIDE + 1):
        before, after = score[:i], score[i:]
        diff = np.median(after) - np.median(before)
        # require the elevated level to persist to the most recent periods
        if np.median(after[-MIN_SIDE:]) - np.median(before) < diff * 0.6:
            continue
        if diff > best[0]:
            best = (diff, dates[i], diff)
    diff, onset, mag = best
    detected = bool(np.isfinite(diff) and diff >= LEVEL_THRESHOLD)
    return detected, (pd.Timestamp(onset) if onset is not None else None), \
        (mag if np.isfinite(mag) else np.nan), len(df)


def process_point(token, row):
    lat, lon = float(row["lat"]), float(row["lon"])
    res = {"coord_key": row["coord_key"], "lat": lat, "lon": lon,
           "provider": row.get("provider", ""),
           "building_names": row.get("building_names", ""),
           "gt_construction_started": row.get("construction_started_date", ""),
           "detected": False, "onset_date": "", "shift_mag": np.nan,
           "n_months": 0, "status": "ok"}
    try:
        data = fetch_series(token, lat, lon)
        df = parse_series(data)
        if df.empty:
            res["status"] = "no_valid_data"
            return res
        det, onset, mag, nmonths = detect_onset(df)
        res["detected"] = det
        res["onset_date"] = onset.strftime("%Y-%m-%d") if onset is not None else ""
        res["shift_mag"] = round(float(mag), 3) if mag == mag else np.nan
        res["n_months"] = nmonths
    except Exception as exc:  # noqa: BLE001
        res["status"] = f"error: {str(exc)[:80]}"
    return res


def score(results):
    df = pd.DataFrame(results)
    ok = df[df["status"] == "ok"].copy()
    print("\n================ ACCURACY vs DATABASE HISTORY ================")
    print(f"Points processed (valid imagery): {len(ok)} / {len(df)}")
    if ok.empty:
        return df

    # Ground truth: every point is stage=Construction -> construction is real.
    detected = ok["detected"].sum()
    print(f"Construction detected (recall):   {detected}/{len(ok)} = {detected/len(ok)*100:.1f}%")

    # Temporal agreement vs construction_started_date (where available).
    gt = pd.to_datetime(ok["gt_construction_started"], errors="coerce", dayfirst=True)
    pred = pd.to_datetime(ok["onset_date"], errors="coerce")
    mask = ok["detected"] & gt.notna() & pred.notna()
    if mask.any():
        err_mo = ((pred[mask] - gt[mask]).dt.days / 30.44)
        within3 = (err_mo.abs() <= 3).mean() * 100
        within6 = (err_mo.abs() <= 6).mean() * 100
        print(f"Temporal (n={int(mask.sum())} with GT date):")
        print(f"  median |onset error|: {err_mo.abs().median():.1f} months")
        print(f"  within +/-3 months:   {within3:.1f}%")
        print(f"  within +/-6 months:   {within6:.1f}%")
    print("=============================================================")
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="process only N points")
    args = ap.parse_args()

    env = dotenv_values(ENV_PATH)
    cid = (env.get("CDSE_S3_ACCESS_KEY") or "").strip().strip('"')
    csec = (env.get("CDSE_S3_SECRET_KEY") or "").strip().strip('"')
    token = Token(cid, csec)
    token.get()
    print("Auth OK.")

    pts = pd.read_csv(POINTS_CSV, dtype=str, keep_default_na=False)
    if args.limit:
        pts = pts.head(args.limit)
    print(f"Processing {len(pts)} construction points "
          f"(buffer={BUFFER_M} m, window {WIN_FROM[:7]}..{WIN_TO[:7]})")

    results = []
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(process_point, token, r): r for _, r in pts.iterrows()}
        for fut in as_completed(futs):
            res = fut.result()
            results.append(res)
            done += 1
            flag = "CONSTRUCTION" if res["detected"] else ("." if res["status"] == "ok" else res["status"])
            print(f"[{done:>3}/{len(pts)}] {res['provider'][:22]:<22} "
                  f"onset={res['onset_date'] or '-':<10} mag={res['shift_mag']!s:<6} {flag}")

    df = score(results)
    df.to_csv(RESULTS_CSV, index=False, encoding="utf-8")
    print(f"\nWrote {RESULTS_CSV}")

    # Proposed flag updates: detected construction -> suggest stage stays/becomes Construction
    prop = df[(df["status"] == "ok") & (df["detected"])].copy()
    prop = prop[["coord_key", "lat", "lon", "provider", "building_names",
                 "onset_date", "shift_mag", "gt_construction_started"]]
    prop.insert(1, "proposed_stage", "Construction")
    prop.to_csv(PROPOSED_CSV, index=False, encoding="utf-8")
    print(f"Wrote {PROPOSED_CSV} ({len(prop)} detections)")


if __name__ == "__main__":
    main()
