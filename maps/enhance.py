"""تحسين صور الأقمار الصناعية بألوان طبيعية: وضوح الإضاءة (CLAHE على الإضاءة فقط) + تظليل خفيف للتضاريس
لا تتحرك أي نقطة من مكانها ولا تتغير الألوان الأصلية — الإضاءة فقط.
الاستخدام: python enhance.py <sat-dir> <region-key>"""
import json, math, os, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
import numpy as np, cv2

root, region = sys.argv[1], sys.argv[2]
cfg = json.load(open(os.path.join(os.path.dirname(__file__), "regions.json"), encoding="utf-8"))[region].get("enhance", {})
CLIP = float(cfg.get("clahe", 1.6))      # قوة الوضوح
SHADE = float(cfg.get("shade", 0.3))     # قوة التجسيم
B = 8                                    # حجم الكتلة بالبلاطات (مع حافة بلاطة من كل جهة لتفادي الفواصل)
R = 6378137.0

def num2deg(x, y, z):
    n = 2 ** z
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))), x / n * 360 - 180
def merc(lat, lon):
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

def block(args):
    z, bx, by = args
    x0, y0 = bx * B - 1, by * B - 1
    n = B + 2; W = 256 * n
    mos = np.zeros((W, W, 3), np.uint8); have = np.zeros((n, n), bool)
    for i in range(n):
        for j in range(n):
            f = f"{root}/{z}/{x0+i}/{y0+j}"
            if os.path.exists(f):
                im = cv2.imread(f, cv2.IMREAD_COLOR)
                if im is not None and im.shape[:2] == (256, 256):
                    mos[j*256:(j+1)*256, i*256:(i+1)*256] = im; have[j, i] = True
    inner = have[1:-1, 1:-1]
    if not inner.any(): return 0
    if not have.all():  # نملأ الفراغ بمتوسط اللون حتى لا يتأثر الوضوح عند الأطراف
        mean = mos[np.repeat(np.repeat(have, 256, 0), 256, 1)].reshape(-1, 3).mean(0).astype(np.uint8)
        for j in range(n):
            for i in range(n):
                if not have[j, i]: mos[j*256:(j+1)*256, i*256:(i+1)*256] = mean
    lab = cv2.cvtColor(mos, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=CLIP, tileGridSize=(W // 128, W // 128)).apply(lab[..., 0])
    out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR).astype(np.float32)
    if SHADE > 0:
        north, west = num2deg(x0, y0, z); south, east = num2deg(x0 + n, y0 + n, z)
        mx0, my0 = merc(south, west); mx1, my1 = merc(north, east)
        with tempfile.TemporaryDirectory() as td:
            d, h = f"{td}/d.tif", f"{td}/h.tif"
            r = subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-te", str(mx0), str(my0), str(mx1), str(my1),
                                "-ts", str(W), str(W), "-r", "cubic" if z >= 10 else "average", "-dstnodata", "0", "dem.vrt", d], capture_output=True)
            if r.returncode == 0 and subprocess.run(["gdaldem", "hillshade", "-q", "-multidirectional", "-z", "2", d, h], capture_output=True).returncode == 0:
                hs = cv2.imread(h, cv2.IMREAD_UNCHANGED)
                if hs is not None and hs.shape == (W, W):
                    hs = hs.astype(np.float32) / 255.0
                    hs[hs == 0] = 0.71  # بلا بيانات = أرض مستوية
                    out *= ((1 - SHADE * 0.71) + SHADE * hs)[..., None]  # الأرض المستوية تبقى كما هي
    out = np.clip(out, 0, 255).astype(np.uint8)
    cnt = 0
    for i in range(1, n - 1):
        for j in range(1, n - 1):
            if have[j, i]:
                cv2.imwrite(f"{root}/{z}/{x0+i}/{y0+j}.tmp.jpg", out[j*256:(j+1)*256, i*256:(i+1)*256], [cv2.IMWRITE_JPEG_QUALITY, 85])
                os.replace(f"{root}/{z}/{x0+i}/{y0+j}.tmp.jpg", f"{root}/{z}/{x0+i}/{y0+j}"); cnt += 1
    return cnt

jobs = []
for z in sorted(int(d) for d in os.listdir(root) if d.isdigit()):
    blocks = set()
    for xd in os.listdir(f"{root}/{z}"):
        for yf in os.listdir(f"{root}/{z}/{xd}"):
            if yf.isdigit(): blocks.add((int(xd) // B, int(yf) // B))
    jobs += [(z, bx, by) for bx, by in blocks]
print(f"enhance: {len(jobs)} blocks, clahe={CLIP}, shade={SHADE}", flush=True)
done = 0
with ProcessPoolExecutor(os.cpu_count() or 2) as ex:
    for i, c in enumerate(ex.map(block, jobs, chunksize=2)):
        done += c
        if i % 50 == 0: print(f"enhance {i}/{len(jobs)}", flush=True)
print(f"enhance done: {done} tiles", flush=True)
