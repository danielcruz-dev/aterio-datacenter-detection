"""Dump monthly SWIR/NDBI for one point, with and without harmonizeValues,
to check for the 2022-01 Sentinel-2 processing-baseline offset artifact."""
import json, math, time
import requests
from pyproj import Transformer
from dotenv import dotenv_values

env = dotenv_values(r"C:\Aterio_example\.env")
cid = (env.get("CDSE_S3_ACCESS_KEY") or "").strip().strip('"')
csec = (env.get("CDSE_S3_SECRET_KEY") or "").strip().strip('"')
tok = requests.post("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
                    data={"grant_type":"client_credentials","client_id":cid,"client_secret":csec}).json()["access_token"]

EVAL = r"""//VERSION=3
function setup(){return{input:[{bands:["B08","B11","SCL","dataMask"]}],
 output:[{id:"swir",bands:1,sampleType:"FLOAT32"},{id:"ndbi",bands:1,sampleType:"FLOAT32"},{id:"dataMask",bands:1}]};}
function evaluatePixel(s){var v=(s.SCL==4||s.SCL==5||s.SCL==6||s.SCL==7)?1:0;
 return{swir:[s.B11],ndbi:[(s.B11-s.B08)/(s.B11+s.B08+1e-6)],dataMask:[s.dataMask*v]};}"""

lat, lon = 29.219500, -98.832020
zone = int((lon+180)/6)+1; epsg = 32600+zone
x,y = Transformer.from_crs(4326,epsg,always_xy=True).transform(lon,lat)
bbox=[x-200,y-200,x+200,y+200]

def run(harmonize):
    data={"input":{"bounds":{"bbox":bbox,"properties":{"crs":f"http://www.opengis.net/def/crs/EPSG/0/{epsg}"}},
          "data":[{"type":"sentinel-2-l2a","dataFilter":{"maxCloudCoverage":60},
                   **({"processing":{"harmonizeValues":True}} if harmonize else {})}]},
          "aggregation":{"timeRange":{"from":"2021-01-01T00:00:00Z","to":"2026-06-20T00:00:00Z"},
          "aggregationInterval":{"of":"P1M"},"resx":10,"resy":10,"evalscript":EVAL},
          "calculations":{"swir":{},"ndbi":{}}}
    r=requests.post("https://sh.dataspace.copernicus.eu/api/v1/statistics",json=data,
                    headers={"Authorization":"Bearer "+tok},timeout=180)
    r.raise_for_status()
    out=[]
    for d in r.json().get("data",[]):
        o=d.get("outputs",{})
        sw=o.get("swir",{}).get("bands",{}).get("B0",{}).get("stats",{})
        if sw.get("mean") is not None and not isinstance(sw.get("mean"),str):
            out.append((d["interval"]["from"][:7], sw["mean"]))
    return dict(out)

raw=run(False); harm=run(True)
print(f"{'month':<9}{'swir_raw':>10}{'swir_harm':>12}")
for m in sorted(set(raw)|set(harm)):
    print(f"{m:<9}{raw.get(m,float('nan')):>10.4f}{harm.get(m,float('nan')):>12.4f}")
