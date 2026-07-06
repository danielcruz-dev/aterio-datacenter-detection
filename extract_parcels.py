

"""
Extract cadastral parcel polygons from the Regrid API for the sample
data-center points in Libro1.csv and write them to an Esri File Geodatabase.

- Uses only real Regrid parcels. Honors ALLOW_POINT_BUFFER_FALLBACK from .env:
  when false, points with no parcel are recorded as "not found" (no geometry
  is fabricated by buffering the point).
- For each point, the parcel that geometrically CONTAINS the coordinate is
  chosen. If none contains it, the nearest returned parcel is used and flagged.
"""

import os
import sys
import time
import json

import requests
import pandas as pd
import geopandas as gpd
from shapely.geometry import shape, Point, MultiPolygon
from dotenv import dotenv_values

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "Libro1.csv")
ENV_PATH = os.path.join(HERE, ".env")
GDB_PATH = os.path.join(HERE, "datacenter_parcels.gdb")
LAYER = "datacenter_parcels"
NOTFOUND_CSV = os.path.join(HERE, "parcels_not_found.csv")

POINT_URL = "https://app.regrid.com/api/v2/parcels/point"

# Curated Regrid parcel fields to carry into the geodatabase (kept short so the
# GDB schema is tidy). The full attribute set is preserved as JSON as well.
REGRID_FIELDS = [
    "ll_uuid", "parcelnumb", "address", "saddno", "saddstr",
    "scity", "county", "state2", "szip", "owner", "mailadd",
    "usedesc", "zoning", "zoning_description", "ll_gisacre",
    "gisacre", "ll_bldg_footprint_sqft", "lat", "lon",
]

# Identity columns carried over from the CSV.
CSV_KEEP = [
    "aterio_datacenter_building_unique_id",
    "datacenter_campus_name",
    "datacenter_building_name",
    "provider_name",
    "full_address",
    "state_code",
    "country_code",
    "location_latitude",
    "location_longitude",
]


def get_parcels(lat, lon, token, retries=3):
    """Return the list of GeoJSON parcel features at a point (may be empty)."""
    params = {"lat": lat, "lon": lon, "token": token}
    for attempt in range(retries):
        try:
            r = requests.get(POINT_URL, params=params, timeout=30)
            if r.status_code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json().get("parcels", {}).get("features", []) or []
        except Exception as exc:  # noqa: BLE001
            if attempt == retries - 1:
                print(f"    request failed: {exc}")
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def choose_feature(features, lon, lat):
    """Pick the parcel containing the point, else the nearest one.

    Returns (feature, geometry, match_type).
    """
    pt = Point(lon, lat)
    geoms = []
    for f in features:
        try:
            g = shape(f["geometry"])
        except Exception:  # noqa: BLE001
            continue
        geoms.append((f, g))

    # 1) parcel that contains the point
    for f, g in geoms:
        if g.contains(pt):
            return f, g, "contains"

    # 2) nearest parcel by distance
    if geoms:
        f, g = min(geoms, key=lambda fg: fg[1].distance(pt))
        return f, g, "nearest"

    return None, None, "none"


def main():
    env = dotenv_values(ENV_PATH)
    token = (env.get("REGRID_TOKEN") or "").strip().strip('"')
    if not token:
        sys.exit("REGRID_TOKEN not found in .env")
    allow_buffer = (env.get("ALLOW_POINT_BUFFER_FALLBACK") or "").strip().strip('"').lower() == "true"
    print(f"ALLOW_POINT_BUFFER_FALLBACK = {allow_buffer}")

    df = pd.read_csv(CSV_PATH, dtype=str, keep_default_na=False)
    samples = df[df["flag_sample"] == "Y"].copy()
    print(f"Sample (flag_sample=Y) rows: {len(samples)}")

    records = []      # rows that produced a polygon -> GeoDataFrame
    not_found = []    # rows with no real parcel

    for i, (_, row) in enumerate(samples.iterrows(), 1):
        name = row.get("datacenter_building_name", "")
        try:
            lat = float(row["location_latitude"])
            lon = float(row["location_longitude"])
        except (ValueError, KeyError):
            print(f"[{i:>2}/{len(samples)}] {name[:40]:<40} -> bad coordinates, skipped")
            not_found.append({**{k: row.get(k, "") for k in CSV_KEEP}, "reason": "bad_coordinates"})
            continue

        feats = get_parcels(lat, lon, token)
        if feats is None:
            not_found.append({**{k: row.get(k, "") for k in CSV_KEEP}, "reason": "request_error"})
            print(f"[{i:>2}/{len(samples)}] {name[:40]:<40} -> request error")
            continue
        if not feats:
            not_found.append({**{k: row.get(k, "") for k in CSV_KEEP}, "reason": "no_parcel_found"})
            print(f"[{i:>2}/{len(samples)}] {name[:40]:<40} -> no parcel found")
            time.sleep(0.2)
            continue

        feature, geom, match = choose_feature(feats, lon, lat)
        if geom is None:
            not_found.append({**{k: row.get(k, "") for k in CSV_KEEP}, "reason": "no_valid_geometry"})
            print(f"[{i:>2}/{len(samples)}] {name[:40]:<40} -> no valid geometry")
            continue

        if geom.geom_type == "Polygon":
            geom = MultiPolygon([geom])

        props = feature.get("properties", {}) or {}
        fields = props.get("fields", {}) or {}

        rec = {k: row.get(k, "") for k in CSV_KEEP}
        rec["parcel_match_type"] = match
        rec["regrid_headline"] = props.get("headline", "")
        for fld in REGRID_FIELDS:
            rec[fld] = fields.get(fld, "")
        rec["regrid_fields_json"] = json.dumps(fields, ensure_ascii=False)
        rec["geometry"] = geom
        records.append(rec)

        print(f"[{i:>2}/{len(samples)}] {name[:40]:<40} -> parcel ({match}): {props.get('headline','')[:40]}")
        time.sleep(0.2)

    print(f"\nPolygons extracted: {len(records)} | not found: {len(not_found)}")

    if not records:
        sys.exit("No polygons extracted; nothing to write.")

    gdf = gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326")

    # Write Esri File Geodatabase (overwrite if it exists).
    if os.path.exists(GDB_PATH):
        import shutil
        shutil.rmtree(GDB_PATH)
    gdf.to_file(GDB_PATH, layer=LAYER, driver="OpenFileGDB")
    print(f"Wrote {len(gdf)} polygons to {GDB_PATH} (layer: {LAYER})")

    if not_found:
        pd.DataFrame(not_found).to_csv(NOTFOUND_CSV, index=False, encoding="utf-8")
        print(f"Wrote {len(not_found)} not-found rows to {NOTFOUND_CSV}")


if __name__ == "__main__":
    main()
