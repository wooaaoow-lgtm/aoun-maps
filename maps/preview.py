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
for layer in ("streets", "satellite", "terrain", "labels"):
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
        if layer == "labels":
            im2 = Image.new("RGBA", (768, 768), (0, 0, 0, 0))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    f = f"{root}/{z}/{cx+dx}/{cy+dy}"
                    if os.path.exists(f):
                        im2.paste(Image.open(f).convert("RGBA").resize((256, 256)), ((dx + 1) * 256, (dy + 1) * 256))
            satroot = next((d for d in (f"work/{region}-test/satellite", f"work/{region}/satellite") if os.path.isdir(d)), "")
            base = Image.new("RGBA", (768, 768), (60, 60, 60, 255))
            sz = min(z, 13)
            if satroot:
                sx, sy = xy(sz)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        f = f"{satroot}/{sz}/{sx+dx}/{sy+dy}"
                        if os.path.exists(f) and sz == z:
                            base.paste(Image.open(f).convert("RGBA").resize((256, 256)), ((dx + 1) * 256, (dy + 1) * 256))
            Image.alpha_composite(base, im2).convert("RGB").save(f"{out}/labels-z{z}.jpg", quality=80)
        else:
            im.save(f"{out}/{layer}-z{z}.jpg", quality=80)

