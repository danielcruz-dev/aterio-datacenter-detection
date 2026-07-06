"""Smoke test: one SentinelHub Statistical API call over a buffered point."""
import json, urllib.request, urllib.parse, math
from dotenv import dotenv_values

env = dotenv_values(r"C:\Aterio_example\.env")
cid = (env.get("CDSE_S3_ACCESS_KEY") or "").strip().strip('"')
csec = (env.get("CDSE_S3_SECRET_KEY") or "").strip().strip('"')

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STATS_URL = "https://sh.dataspace.copernicus.eu/api/v1/statistics"

def get_token():
    data = urllib.parse.urlencode({"grant_type": "client_credentials",
                                   "client_id": cid, "client_secret": csec}).encode()
    req = urllib.request.Request(TOKEN_URL, data=data,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["access_token"]

def bbox_from_point(lat, lon, radius_m=200):
    dlat = radius_m / 111320.0
    dlon = radius_m / (111320.0 * math.cos(math.radians(lat)))
    return [lon - dlon, lat - dlat, lon + dlon, lat + dlat]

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
  var valid = (scl==4||scl==5||scl==6||scl==7) ? 1 : 0;
  var ndbi = (s.B11 - s.B08) / (s.B11 + s.B08 + 1e-6);
  var ndvi = (s.B08 - s.B04) / (s.B08 + s.B04 + 1e-6);
  return {ndbi:[ndbi], swir:[s.B11], ndvi:[ndvi], dataMask:[s.dataMask * valid]};
}"""

def stats(token, bbox, dfrom, dto):
    body = {
      "input": {"bounds": {"bbox": bbox,
                "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}},
                "data": [{"type": "sentinel-2-l2a",
                          "dataFilter": {"maxCloudCoverage": 80}}]},
      "aggregation": {"timeRange": {"from": dfrom, "to": dto},
                      "aggregationInterval": {"of": "P1M"},
                      "resx": 10, "resy": 10, "evalscript": EVAL},
      "calculations": {"ndbi": {}, "swir": {}, "ndvi": {}}
    }
    req = urllib.request.Request(STATS_URL, data=json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)

tok = get_token()
print("token OK")
bbox = bbox_from_point(26.308142, -97.572770, 200)  # Soluna TX, constr start 2025-09
print("bbox:", [round(x,5) for x in bbox])
res = stats(tok, bbox, "2024-01-01T00:00:00Z", "2026-06-20T00:00:00Z")
data = res.get("data", [])
print("intervals returned:", len(data))
ok = 0
for d in data[:8]:
    interval = d["interval"]["from"][:7]
    st = d.get("outputs", {})
    nd = st.get("ndbi", {}).get("bands", {}).get("B0", {}).get("stats", {})
    sw = st.get("swir", {}).get("bands", {}).get("B0", {}).get("stats", {})
    if nd.get("mean") is not None:
        ok += 1
        print(f"  {interval}  ndbi_mean={nd.get('mean'):+.3f}  swir_mean={sw.get('mean'):.3f}  n={nd.get('sampleCount')}-{nd.get('noDataCount')}")
    else:
        print(f"  {interval}  (no valid data)")
print("months with valid stats (first 8 shown):", ok)
