import datetime, json, urllib.request
from dotenv import dotenv_values
env = dotenv_values(r"C:\Aterio_example\.env")
ak = (env.get("CDSE_S3_ACCESS_KEY") or "").strip().strip('"')
sk = (env.get("CDSE_S3_SECRET_KEY") or "").strip().strip('"')

# 1) STAC search (no auth) over a Dallas parcel bbox, recent window
bbox = "-96.72,32.97,-96.69,32.99"  # Richardson area
url = ("https://catalogue.dataspace.copernicus.eu/stac/search"
       "?collections=SENTINEL-2&bbox=" + bbox +
       "&datetime=2025-05-01T00:00:00Z/2025-06-20T00:00:00Z&limit=5")
try:
    with urllib.request.urlopen(url, timeout=60) as r:
        data = json.load(r)
    feats = data.get("features", [])
    print("STAC search OK, features:", len(feats))
    if feats:
        f = feats[0]
        print("  id:", f["id"])
        props = f.get("properties", {})
        print("  datetime:", props.get("datetime"))
        print("  cloud:", props.get("eo:cloud_cover"))
        # find an S3 path in assets
        for k,v in f.get("assets", {}).items():
            href = v.get("href","")
            if href.startswith("s3://") or "eodata" in href:
                print("  asset", k, "->", href[:90]); break
        # also print product s3 path if present
        print("  s3path prop:", props.get("productIdentifier") or props.get("s3Path"))
except Exception as e:
    print("STAC ERROR:", e)

# 2) S3 access test against CDSE eodata
try:
    import boto3
    from botocore.config import Config
    s3 = boto3.client("s3", endpoint_url="https://eodata.dataspace.copernicus.eu",
                      aws_access_key_id=ak, aws_secret_access_key=sk,
                      region_name="default", config=Config(signature_version="s3v4"))
    resp = s3.list_objects_v2(Bucket="eodata", Prefix="Sentinel-2/MSI/L2A/2025/05/", MaxKeys=3)
    keys = [o["Key"] for o in resp.get("Contents", [])]
    print("S3 list OK, sample keys:", len(keys))
    for k in keys: print("  ", k)
except Exception as e:
    print("S3 ERROR:", repr(e)[:300])
