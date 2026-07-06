"""
Filter the data-center database to stage = Construction, extract the point
coordinates, and de-duplicate so identical coordinates are analysed once.
Writes construction_points.csv (one row per unique coordinate).
"""
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "Libro1.csv")
OUT = os.path.join(HERE, "construction_points.csv")

df = pd.read_csv(CSV_PATH, dtype=str, keep_default_na=False)
print("Total rows:", len(df))
print("datacenter_stage values:")
print(df["datacenter_stage"].value_counts().to_string())

con = df[df["datacenter_stage"].str.strip().str.lower() == "construction"].copy()
print(f"\nConstruction-stage rows: {len(con)}")

# numeric coords, drop rows without usable coordinates
con["lat"] = pd.to_numeric(con["location_latitude"], errors="coerce")
con["lon"] = pd.to_numeric(con["location_longitude"], errors="coerce")
bad = con["lat"].isna() | con["lon"].isna()
if bad.any():
    print(f"Dropping {int(bad.sum())} rows with missing/invalid coordinates")
con = con[~bad].copy()

# de-duplicate on rounded coordinate (6 dp ~= 0.1 m); aggregate building names
con["coord_key"] = con["lat"].round(6).astype(str) + "," + con["lon"].round(6).astype(str)
dups = len(con) - con["coord_key"].nunique()
print(f"Duplicate coordinates collapsed: {dups}")

agg = (con.sort_values("datacenter_building_name")
          .groupby("coord_key")
          .agg(lat=("lat", "first"),
               lon=("lon", "first"),
               n_buildings=("datacenter_building_name", "size"),
               building_names=("datacenter_building_name", lambda s: " | ".join(sorted(set(s)))),
               building_ids=("aterio_datacenter_building_unique_id", lambda s: " | ".join(sorted(set(s)))),
               provider=("provider_name", "first"),
               full_address=("full_address", "first"),
               state_code=("state_code", "first"),
               announced_date=("announced_date", "first"),
               construction_started_date=("construction_started_date", "first"),
               construction_completed_date=("construction_completed_date", "first"),
               activation_date=("activation_date", "first"),
               pct_construction_status=("pct_construction_status", "first"))
          .reset_index())

print(f"\nUnique construction coordinates: {len(agg)}")
print("With a construction_started_date:", int((agg["construction_started_date"].str.strip() != "").sum()))
print("In US (state_code present):", int((agg["state_code"].str.strip() != "").sum()))

agg.to_csv(OUT, index=False, encoding="utf-8")
print(f"\nWrote {OUT}")
print(agg[["lat", "lon", "n_buildings", "provider", "state_code",
           "construction_started_date"]].head(20).to_string(index=False))
