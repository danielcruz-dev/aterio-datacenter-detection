import json, urllib.request, urllib.parse
from dotenv import dotenv_values
env = dotenv_values(r"C:\Aterio_example\.env")
cid = (env.get("CDSE_S3_ACCESS_KEY") or "").strip().strip('"')
csec = (env.get("CDSE_S3_SECRET_KEY") or "").strip().strip('"')

# A) List STAC collections to get exact Sentinel-2 collection id
try:
    with urllib.request.urlopen("https://catalogue.dataspace.copernicus.eu/stac/collections", timeout=60) as r:
        cols = json.load(r)
    ids = [c["id"] for c in cols.get("collections", [])]
    print("STAC collections:", ids)
except Exception as e:
    print("collections ERROR:", e)

# B) Try SentinelHub CDSE OAuth token with the creds
def try_token(token_url):
    data = urllib.parse.urlencode({"grant_type":"client_credentials","client_id":cid,"client_secret":csec}).encode()
    req = urllib.request.Request(token_url, data=data, headers={"Content-Type":"application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            tok = json.load(r)
        print("TOKEN OK at", token_url, "-> keys:", list(tok.keys()), "expires_in:", tok.get("expires_in"))
        return tok.get("access_token")
    except Exception as e:
        body = getattr(e, "read", lambda: b"")()
        print("TOKEN FAIL at", token_url, "->", repr(e)[:120], body[:200])
        return None

t = try_token("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token")
