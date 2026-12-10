"""خريطة التضاريس: ظلال التضاريس + ألوان الارتفاع + خطوط الكنتور
من بيانات الارتفاعات المفتوحة (Terrain Tiles على AWS — مجانية)
الاستخدام: python terrain.py <out-dir> <minLon,minLat,maxLon,maxLat> <minZ> <maxZ>"""
import io, math, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import urllib.request
import numpy as np
from scipy.ndimage import gaussian_filter
from PIL import Image

URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
out, bbox, minz, maxz = sys.argv[1], [float(v) for v in sys.argv[2].split(",")], int(sys.argv[3]), int(sys.argv[4])

def lon2x(lon, z): return int((lon + 180) / 360 * 2 ** z)
def lat2y(lat, z):
    r = math.radians(lat)
    return int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z)
def y2lat(y, z):
    n = math.pi - 2 * math.pi * y / 2 ** z
    return math.degrees(math.atan(math.sinh(n)))

@lru_cache(maxsize=4096)
def elev(z, x, y):
    n = 2 ** z
    x %= n
    y = min(max(y, 0), n - 1)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(URL.format(z=z, x=x, y=y), timeout=30) as r:
                a = np.asarray(Image.open(io.BytesIO(r.read())).convert("RGB"), dtype=np.float32)
            return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
        except Exception:
            time.sleep(1 + attempt * 2)
    raise RuntimeError(f"terrain tile {z}/{x}/{y} failed")

# ألوان الارتفاع (متر) — مناسبة لتضاريس المملكة
STOPS = np.array([0, 200, 500, 800, 1100, 1400, 1800, 2400, 3000], dtype=np.float32)
COLS = np.array([
    [196, 222, 186], [226, 234, 190], [242, 236, 196], [238, 222, 176], [226, 200, 150],
    [208, 176, 130], [186, 152, 116], [168, 140, 120], [236, 236, 236]], dtype=np.float32)

def tint(e):
    out = np.empty(e.shape + (3,), np.float32)
    for c in range(3): out[..., c] = np.interp(e, STOPS, COLS[:, c])
    return out

def contour_interval(z):
    return {10: 100, 11: 50, 12: 25}.get(z)

def render(job):
    z, x, y = job
    path = os.path.join(out, str(z), str(x), str(y))
    if os.path.exists(path): return
    big = np.block([[elev(z, x + dx, y + dy) for dx in (-1, 0, 1)] for dy in (-1, 0, 1)])
    lat = y2lat(y + 0.5, z)
    res = 156543.03 * math.cos(math.radians(lat)) / 2 ** z  # متر لكل بكسل
    exag = 1.0 if z >= 12 else 1.6 if z >= 9 else 3.0
    gy, gx = np.gradient(big * exag, res)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    shade = np.zeros_like(big)
    # إضاءة من عدة اتجاهات (أوضح من اتجاه واحد)
    for az, w in ((315, 0.5), (270, 0.25), (360, 0.25)):
        a, alt = math.radians(az), math.radians(45)
        shade += w * (math.sin(alt) * np.cos(slope) + math.cos(alt) * np.sin(slope) * np.cos(a - aspect))
    s = slice(256, 512)
    e, sh = big[s, s], np.clip(shade[s, s], 0, 1)
    rgb = tint(e) * (0.35 + 0.8 * sh[..., None])
    iv = contour_interval(z)
    if iv:
        sm = gaussian_filter(big, 2.5 if z >= 12 else 1.5)  # تنعيم قبل الكنتور حتى لا تظهر نقاط في الأراضي المستوية
        band = np.floor(sm / iv)
        edge = (band[s, s] != band[s, 257:513]) | (band[s, s] != band[257:513, s])
        b5 = np.floor(sm / (iv * 5))
        bold = (b5[s, s] != b5[s, 257:513]) | (b5[s, s] != b5[257:513, s])
        rgb[edge] = rgb[edge] * 0.62 + np.array([120, 80, 40]) * 0.38
        rgb[bold] = rgb[bold] * 0.35 + np.array([110, 70, 30]) * 0.65
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, "JPEG", quality=84, optimize=True)

jobs = []
for z in range(minz, maxz + 1):
    for x in range(lon2x(bbox[0], z), lon2x(bbox[2], z) + 1):
        for y in range(lat2y(bbox[3], z), lat2y(bbox[1], z) + 1):
            jobs.append((z, x, y))
# الترتيب حسب الصفوف يجعل التخزين المؤقت للجيران فعّالًا
jobs.sort()
print(f"terrain: {len(jobs)} tiles", flush=True)
with ThreadPoolExecutor(4) as ex:
    for i, _ in enumerate(ex.map(render, jobs)):
        if i % 500 == 0: print(f"terrain {i}/{len(jobs)}", flush=True)
print("terrain done", flush=True)
