"""
Export true-color Sentinel-2 change imagery for the detected-construction sites
in construction_detection_results.csv.

Two layout modes (--anchor):
  fixed  : 2-panel BEFORE (2021 H1) vs AFTER (2026 H1)     -> change_pngs/
  onset  : 3-panel PRE-ONSET -> AT-ONSET -> LATEST, with the two leading windows
           timed to each site's detected onset_date         -> change_pngs_onset/

Onset mode answers "show me when construction first started": the pre/at windows
bracket the detected onset (Sentinel-2 reaches back to ~2017, so a genuine
pre-onset image is available even for 2021 onsets), and a 2026 chip shows today.

Usage:
  python export_change_pngs.py                          # fixed 2-panel (default)
  python export_change_pngs.py --anchor onset           # onset-timed 3-panel
  python export_change_pngs.py --anchor onset --limit 5 # quick check
  python export_change_pngs.py --anchor onset --workers 3
"""
import os
import io
import re
import argparse
from datetime import date
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from monitor_construction import Token, utm_bbox, BUFFER_M
from dotenv import dotenv_values

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(HERE, ".env")
RESULTS_CSV = os.path.join(HERE, "construction_detection_results.csv")

PROCESS_URL = "https://sh.dataspace.copernicus.eu/api/v1/process"

# Fixed-mode windows.
BEFORE_WIN = ("2021-01-01T00:00:00Z", "2021-07-01T00:00:00Z")
AFTER_WIN = ("2026-01-01T00:00:00Z", "2026-07-01T00:00:00Z")

# Onset-mode window offsets (months relative to the detected onset).
PRE_FROM, PRE_TO = -8, -2      # clearly before construction
AT_FROM, AT_TO = -1, 5        # first construction visible
LATEST_WIN = ("2026-01-01T00:00:00Z", "2026-07-01T00:00:00Z")

CHIP_PX = 512
MAX_CLOUD = 40
CAPTION_H = 78
SUBLABEL_H = 40

EVAL_TRUECOLOR = """//VERSION=3
function setup() {
  return {input: ["B02","B03","B04","dataMask"], output: {bands: 4}};
}
function evaluatePixel(s) {
  var g = 2.5;
  function c(v){ return Math.max(0, Math.min(1, v * g)); }
  return [c(s.B04), c(s.B03), c(s.B02), s.dataMask];
}"""


def _font(size):
    for name in ("arialbd.ttf", "arial.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:  # noqa: BLE001
            continue
    return ImageFont.load_default()


def shift_months(iso_date, months):
    """iso_date 'YYYY-MM-DD' shifted by whole months -> 'YYYY-MM-01T..Z'."""
    y, m, _ = map(int, iso_date.split("-"))
    idx = (y * 12 + (m - 1)) + months
    ny, nm = divmod(idx, 12)
    return f"{ny:04d}-{nm + 1:02d}-01T00:00:00Z"


def win_label(win):
    """'YYYY-MM..YYYY-MM' short label from a (from,to) window."""
    return f"{win[0][:7]}..{win[1][:7]}"


def windows_for_onset(onset):
    """Return [(label, sublabel, window), ...] for the 3-panel onset layout."""
    pre = (shift_months(onset, PRE_FROM), shift_months(onset, PRE_TO))
    at = (shift_months(onset, AT_FROM), shift_months(onset, AT_TO))
    return [
        ("PRE-ONSET", win_label(pre), pre),
        (f"AT ONSET  {onset[:7]}", win_label(at), at),
        ("LATEST", "2026 H1", LATEST_WIN),
    ]


def fetch_chip(token, lat, lon, win):
    """Return a PIL.Image (RGB) least-cloud true-color composite, or None."""
    bbox, epsg = utm_bbox(lat, lon, BUFFER_M)
    body = {
        "input": {
            "bounds": {"bbox": bbox,
                       "properties": {"crs": f"http://www.opengis.net/def/crs/EPSG/0/{epsg}"}},
            "data": [{"type": "sentinel-2-l2a",
                      "dataFilter": {"maxCloudCoverage": MAX_CLOUD,
                                     "mosaickingOrder": "leastCC",
                                     "timeRange": {"from": win[0], "to": win[1]}}}],
        },
        "output": {"width": CHIP_PX, "height": CHIP_PX,
                   "responses": [{"identifier": "default",
                                  "format": {"type": "image/png"}}]},
        "evalscript": EVAL_TRUECOLOR,
    }
    import time
    for attempt in range(4):
        r = requests.post(PROCESS_URL, json=body, timeout=180,
                          headers={"Authorization": "Bearer " + token.get()})
        if r.status_code == 200:
            img = Image.open(io.BytesIO(r.content)).convert("RGBA")
            bg = Image.new("RGBA", img.size, (0, 0, 0, 255))
            return Image.alpha_composite(bg, img).convert("RGB")
        if r.status_code in (401, 429, 500, 502, 503, 504):
            time.sleep(2 * (attempt + 1))
            continue
        raise RuntimeError(f"process HTTP {r.status_code}: {r.text[:180]}")
    raise RuntimeError("process failed after retries")


def compose(chips, labels, sublabels, header, onset):
    """Stitch N chips left-to-right into one captioned PNG."""
    n = len(chips)
    w = CHIP_PX * n
    h = CAPTION_H + CHIP_PX + SUBLABEL_H
    canvas = Image.new("RGB", (w, h), (18, 18, 20))
    d = ImageDraw.Draw(canvas)

    d.text((14, 12), header, fill=(240, 240, 240), font=_font(22))
    if onset:
        d.text((14, 46), f"detected construction onset: {onset}",
                fill=(150, 200, 150), font=_font(18))

    for i, chip in enumerate(chips):
        x = i * CHIP_PX
        canvas.paste(chip, (x, CAPTION_H))
        if i > 0:  # thin divider between chips
            d.line([(x, CAPTION_H), (x, CAPTION_H + CHIP_PX)], fill=(18, 18, 20), width=3)
        d.text((x + 14, CAPTION_H + CHIP_PX + 4), labels[i],
               fill=(230, 230, 230), font=_font(20))
        d.text((x + 14, CAPTION_H + CHIP_PX + 22), sublabels[i],
               fill=(150, 150, 156), font=_font(15))
    return canvas


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(s)).strip("_")[:60]


def process_site(token, idx, row, anchor, out_dir):
    provider = row.get("provider", "") or "site"
    coord = row.get("coord_key", "")
    onset = row.get("onset_date", "")
    lat, lon = float(row["lat"]), float(row["lon"])
    fname = f"{idx:03d}_{safe_name(provider)}_{safe_name(coord)}.png"
    fpath = os.path.join(out_dir, fname)
    rec = {"idx": idx, "provider": provider, "coord_key": coord,
           "onset_date": onset, "file": fname, "status": "ok"}
    try:
        if anchor == "onset":
            if not onset:
                raise RuntimeError("no onset_date")
            plan = windows_for_onset(onset)
        else:
            plan = [("BEFORE  2021 H1", win_label(BEFORE_WIN), BEFORE_WIN),
                    ("AFTER  2026 H1", win_label(AFTER_WIN), AFTER_WIN)]
        chips = [fetch_chip(token, lat, lon, w) for _, _, w in plan]
        labels = [lbl for lbl, _, _ in plan]
        subs = [sub for _, sub, _ in plan]
        header = f"{provider}  |  {coord}  |  buffer {BUFFER_M} m"
        compose(chips, labels, subs, header, onset).save(fpath, "PNG")
    except Exception as exc:  # noqa: BLE001
        rec["status"] = f"error: {str(exc)[:80]}"
        rec["file"] = ""
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anchor", choices=["fixed", "onset"], default="fixed",
                    help="fixed = 2021/2026 before/after; onset = 3-panel timed to onset")
    ap.add_argument("--limit", type=int, default=0, help="process only N detected sites")
    ap.add_argument("--workers", type=int, default=3, help="parallel workers (keep low)")
    args = ap.parse_args()

    out_dir = os.path.join(HERE, "change_pngs_onset" if args.anchor == "onset" else "change_pngs")
    manifest_path = os.path.join(out_dir, "_manifest.csv")

    env = dotenv_values(ENV_PATH)
    cid = (env.get("CDSE_S3_ACCESS_KEY") or "").strip().strip('"')
    csec = (env.get("CDSE_S3_SECRET_KEY") or "").strip().strip('"')
    token = Token(cid, csec)
    token.get()
    print("Auth OK.")

    df = pd.read_csv(RESULTS_CSV, dtype=str, keep_default_na=False)
    det = df[df["detected"].str.lower() == "true"].reset_index(drop=True)
    if args.limit:
        det = det.head(args.limit)
    os.makedirs(out_dir, exist_ok=True)
    print(f"Exporting {args.anchor} imagery for {len(det)} detected sites "
          f"-> {out_dir}  (workers={args.workers})")

    manifest, done = [], 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(process_site, token, i + 1, r, args.anchor, out_dir): i
                for i, r in det.iterrows()}
        for fut in as_completed(futs):
            rec = fut.result()
            manifest.append(rec)
            done += 1
            flag = "OK " if rec["status"] == "ok" else rec["status"]
            print(f"[{done:>3}/{len(det)}] {rec['provider'][:22]:<22} {flag}  {rec['file']}")

    man = pd.DataFrame(manifest).sort_values("idx")
    man.to_csv(manifest_path, index=False, encoding="utf-8")
    ok = (man["status"] == "ok").sum()
    print(f"\nExported {ok}/{len(man)} PNGs to {out_dir}")
    print(f"Manifest: {manifest_path}")
    if ok < len(man):
        print(f"Skipped {len(man) - ok} (see manifest 'status').")


if __name__ == "__main__":
    main()
