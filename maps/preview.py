"""صورة معاينة 3×3 بلاطات حول مدينة المنطقة لكل طبقة ولكل مستوى تكبير"""
import math, os, sys
from PIL import Image
CENTERS = {"hail": (41.69, 27.52)}
region, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
lon, lat = CENTERS.get(region, (41.69, 27.52))
def xy(z):
    r = math.radians(lat)
    return int((lon + 180) / 360 * 2 ** z), int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z)
for layer in ("streets", "satellite", "terrain"):
    root = next((d for d in (f"work/{region}-test/{layer}", f"work/{region}/{layer}") if os.path.isdir(d)), "")
    if not root: continue
    for z in sorted(int(d) for d in os.listdir(root)):
        cx, cy = xy(z)
        im = Image.new("RGB", (768, 768), "white")
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                f = f"{root}/{z}/{cx+dx}/{cy+dy}"
                if os.path.exists(f):
                    im.paste(Image.open(f).convert("RGB").resize((256, 256)), ((dx + 1) * 256, (dy + 1) * 256))
        im.save(f"{out}/{layer}-z{z}.jpg", quality=80)
