import math, json, os, sys, subprocess, urllib.request, io
import numpy as np, cv2
from PIL import Image
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.patheffects as pe
from matplotlib import font_manager as fm

Z = int(os.environ.get("Z", 15)); N = int(os.environ.get("N", 7))
PLACES = {"aja_inside": (27.42, 41.42, ""), "aja_nafud": (27.40, 41.29, "")} if Z == 15 else {"eox_aja": (27.42, 41.42, ""), "eox_jura": (27.40, 41.29, "")} if Z == 13 else {"close_aja": (27.4256, 41.4086, ""), "close_jura": (27.4098, 41.2802, "")}
os.makedirs("out", exist_ok=True)
FONT = fm.FontProperties(fname="font.ttf")

def deg2num(lat, lon, z):
    n = 2 ** z; x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y
def num2deg(x, y, z):
    n = 2 ** z; lon = x / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))); return lat, lon
def merc(lat, lon):
    R = 6378137; return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

feats = [json.loads(l.strip("\x1e")) for l in open("hail.geojsonseq", encoding="utf-8")]

for key, (lat, lon, title) in PLACES.items():
    cx, cy = deg2num(lat, lon, Z); x0 = int(cx) - N // 2; y0 = int(cy) - N // 2
    img = Image.new("RGB", (256 * N, 256 * N))
    for i in range(N):
        for j in range(N):
            u = (f"https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{Z}/{y0+j}/{x0+i}.jpg" if os.environ.get("SRC") == "eox" else f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{Z}/{y0+j}/{x0+i}")
            img.paste(Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})).read())).convert("RGB"), (256 * i, 256 * j))
    W = H = 256 * N
    north, west = num2deg(x0, y0, Z); south, east = num2deg(x0 + N, y0 + N, Z)
    img.save(f"out/{key}_1_before.jpg", quality=88)
    # hillshade
    mx0, my0 = merc(south, west); mx1, my1 = merc(north, east)
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-te", str(mx0), str(my0), str(mx1), str(my1), "-ts", str(W), str(H), "-r", "cubic", "dem.vrt", "d.tif"], check=True)
    subprocess.run(["gdaldem", "hillshade", "-q", "-multidirectional", "-z", "2", "d.tif", "hs.tif"], check=True)
    hs = np.array(Image.open("hs.tif")).astype(np.float32) / 255.0
    a = np.array(img)
    lab = cv2.cvtColor(a, cv2.COLOR_RGB2LAB)
    NAT = os.environ.get("NAT") == "1"
    lab[..., 0] = cv2.createCLAHE(clipLimit=(1.6 if NAT else (2.8 if Z == 15 else 3.2)), tileGridSize=(8, 8)).apply(lab[..., 0])
    b = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    hsv = cv2.cvtColor(b, cv2.COLOR_RGB2HSV).astype(np.float32); hsv[..., 1] = np.clip(hsv[..., 1] * (1.0 if NAT else (1.35 if Z == 15 else 1.4)), 0, 255)
    b = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)
    shade = (0.8 + 0.3 * hs) if NAT else ((0.55 + 0.6 * hs) if Z == 15 else (0.75 + 0.35 * hs))  # 0.55..1.15
    c = np.clip(b * shade[..., None], 0, 255).astype(np.uint8)
    blur = cv2.GaussianBlur(c, (0, 0), 1.2 if Z == 15 else 1.6); c = cv2.addWeighted(c, 1.35 if Z == 15 else 1.6, blur, -0.35 if Z == 15 else -0.6, 0)
    Image.fromarray(c).save(f"out/{key}_2_enhanced.jpg", quality=88)
    # labels
    def px(lo, la):
        x, y = deg2num(la, lo, Z); return (x - x0) * 256, (y - y0) * 256
    fig = plt.figure(figsize=(W / 150, H / 150), dpi=150); ax = fig.add_axes([0, 0, 1, 1]); ax.imshow(c); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    st = [pe.withStroke(linewidth=2.6, foreground="white")]
    labels = []
    for f in feats:
        p = f["properties"]; g = f["geometry"]; nm = p.get("name:ar") or p.get("name")
        def parts(g):
            t = g["type"]; co = g["coordinates"]
            return [co] if t == "LineString" else [co[0]] if t == "Polygon" else [q[0] for q in co] if t == "MultiPolygon" else co if t == "MultiLineString" else []
        if p.get("waterway") in ("river", "stream", "wadi"):
            for r in parts(g):
                pts = [px(*q) for q in r]
                if any(0 <= x <= W and 0 <= y <= H for x, y in pts):
                    xs, ys = zip(*pts); ax.plot(xs, ys, color="#4fc3f7", lw=1.1 if p["waterway"] == "river" else .6, alpha=.75)
                    if nm and p["waterway"] == "river": m = pts[len(pts) // 2]; labels.append((m[0], m[1], nm, "#0d47a1", 9, 3))
        elif p.get("highway") == "track":
            for r in parts(g):
                pts = [px(*q) for q in r]; xs, ys = zip(*pts); ax.plot(xs, ys, color="#ffb74d", lw=.8, alpha=.8)
        elif g["type"] == "Point" and nm:
            x, y = px(*g["coordinates"]); nat = p.get("natural"); pl = p.get("place")
            if nat == "peak": ax.plot(x, y, "^", ms=5, color="#5d2b14", mec="white", mew=.7); labels.append((x, y - 16, nm, "#5d2b14", 10, 5))
            elif nat == "valley": labels.append((x, y, nm, "#0d47a1", 9, 4))
            elif pl in ("village", "town", "hamlet"): ax.plot(x, y, "o", ms=4, color="#222", mec="white"); labels.append((x, y - 16, nm, "#111", 10.5, 6))
            elif pl == "locality": labels.append((x, y, nm, "#1b5e20", 9, 3))
            elif p.get("man_made") == "water_well" or nat == "spring": ax.plot(x, y, "o", ms=5, color="#1e88e5", mec="white"); labels.append((x, y + 16, nm, "#0d47a1", 9, 4))
            elif nat in ("cave_entrance", "sinkhole", "dune"): labels.append((x, y, nm, "#000", 9, 4))
        elif g["type"] in ("Polygon", "MultiPolygon") and nm and p.get("natural") in ("scrub", "sand", "wetland", "mud", "bare_rock", "dune"):
            r = parts(g)[0]; pts = [px(*q) for q in r]; x = sum(q[0] for q in pts) / len(pts); y = sum(q[1] for q in pts) / len(pts)
            labels.append((x, y, nm, {"scrub": "#1b5e20", "wetland": "#01579b", "mud": "#4e342e"}.get(p["natural"], "#6d3b00"), 9, 2))
    placed = []
    for x, y, t, col, s, pr in sorted(labels, key=lambda l: -l[5]):
        if not (20 < x < W - 20 and 15 < y < H - 15): continue
        w = len(t) * s * 1.05; h = s * 2.4
        if any(abs(x - a) < (w + bw) / 2 and abs(y - b) < h for a, b, bw in placed): continue
        placed.append((x, y, w)); ax.text(x, y, t, fontproperties=FONT, fontsize=s, color=col, ha="center", va="center", path_effects=st)
    fig.savefig(f"out/{key}_3_labels.jpg", dpi=150, pil_kwargs={"quality": 88}); plt.close(fig)
    print(key, len(placed))
