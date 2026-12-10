"""تنزيل صور الأقمار الصناعية: Sentinel-2 cloudless 2016 من EOX (رخصة CC BY 4.0 — مجانية مع ذكر المصدر)
الاستخدام: python satellite.py <out-dir> <minLon,minLat,maxLon,maxLat> <minZ> <maxZ>"""
import math, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import urllib.request

URL = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg"
UA = {"User-Agent": "aoun-maps/1.0 (Aoun search & rescue association; offline pack builder)"}

out, bbox, minz, maxz = sys.argv[1], [float(v) for v in sys.argv[2].split(",")], int(sys.argv[3]), int(sys.argv[4])

def lon2x(lon, z): return int((lon + 180) / 360 * 2 ** z)
def lat2y(lat, z):
    r = math.radians(lat)
    return int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z)

jobs = []
for z in range(minz, maxz + 1):
    for x in range(lon2x(bbox[0], z), lon2x(bbox[2], z) + 1):
        for y in range(lat2y(bbox[3], z), lat2y(bbox[1], z) + 1):
            jobs.append((z, x, y))
print(f"satellite: {len(jobs)} tiles", flush=True)

failed = 0
def fetch(job):
    global failed
    z, x, y = job
    path = os.path.join(out, str(z), str(x), str(y))
    if os.path.exists(path): return
    for attempt in range(5):
        try:
            req = urllib.request.Request(URL.format(z=z, x=x, y=y), headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f: f.write(data)
            return
        except Exception as e:
            time.sleep(1 + attempt * 2)
    failed += 1

with ThreadPoolExecutor(6) as ex:
    for i, _ in enumerate(ex.map(fetch, jobs)):
        if i % 1000 == 0: print(f"satellite {i}/{len(jobs)}", flush=True)
print(f"satellite done, failed {failed}", flush=True)
if failed > len(jobs) * 0.02: sys.exit("too many failures")
