"""أسماء المعالم كنقاط نصية (يرسمها التطبيق كتابة ثابتة الحجم) من OpenStreetMap
الاستخدام: python names.py <features.geojsonseq> <out.json>
كل عنصر: a=خط العرض، o=خط الطول، n=الاسم، k=النوع، z=أقل تكبير يظهر فيه، r=الأولوية (الأصغر أهم)"""
import json, math, sys

src, out = sys.argv[1], sys.argv[2]
# النوع: (أقل تكبير، الأولوية)
KINDS = {
    "city": (6, 0), "town": (8, 1), "village": (10, 2), "hamlet": (12, 4), "locality": (12, 5), "isolated_dwelling": (14, 7),
    "mountain": (10, 2), "ridge": (11, 3), "peak": (11, 3), "hill": (13, 6), "saddle": (13, 6),
    "valley": (11, 3), "wadi": (11, 3), "river": (11, 3), "stream": (13, 6),
    "sand": (10, 3), "dune": (12, 5), "scrub": (12, 5), "wetland": (12, 5),
    "cave": (13, 5), "sinkhole": (13, 5), "plain": (12, 5),
}

def label(p):
    return p.get("name:ar") or p.get("name")

def kind_of(p, gtype):
    if p.get("place") in KINDS: return p["place"]
    w = p.get("waterway")
    if w in ("wadi", "river", "stream"): return w
    n = p.get("natural")
    if n == "bare_rock": return "mountain"          # كتل جبلية مسماة (جبال جرع…)
    if n == "cave_entrance": return "cave"
    if n in ("sand", "dune", "scrub", "wetland", "sinkhole", "peak", "hill", "ridge", "valley", "saddle"): return n
    if n in ("heath", "grassland"): return "plain"
    return None

def lines(g):
    t, c = g["type"], g["coordinates"]
    return [c] if t == "LineString" else c if t == "MultiLineString" else []

def ring(g):
    t, c = g["type"], g["coordinates"]
    return c[0] if t == "Polygon" else max((p[0] for p in c), key=len) if t == "MultiPolygon" else None

def km(a, b):
    return math.hypot((a[0] - b[0]) * 111 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 111)

pts = []
with open(src, encoding="utf-8") as f:
    for line in f:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        ft = json.loads(line); p = ft.get("properties") or {}; g = ft.get("geometry")
        nm = label(p)
        if not g or not nm: continue
        k = kind_of(p, g["type"])
        if not k: continue
        z, r = KINDS[k]
        where = []
        if g["type"] == "Point":
            where = [g["coordinates"]]
        elif lines(g):
            for ln in lines(g):
                # منتصف الخط + نقطة كل ١٢ كم تقريبًا للأودية الطويلة
                total = sum(km(ln[i], ln[i + 1]) for i in range(len(ln) - 1))
                marks = [total / 2] if total < 24 else [d for d in range(6, int(total), 12)]
                acc, i = 0.0, 0
                for m in marks:
                    while i < len(ln) - 1 and acc + km(ln[i], ln[i + 1]) < m:
                        acc += km(ln[i], ln[i + 1]); i += 1
                    where.append(ln[min(i, len(ln) - 1)])
        else:
            rg = ring(g)
            if rg:
                xs = [q[0] for q in rg]; ys = [q[1] for q in rg]
                where = [[sum(xs) / len(xs), sum(ys) / len(ys)]]
                # المساحات الكبيرة تظهر من تكبير أبعد
                size = km((min(xs), min(ys)), (max(xs), max(ys)))
                if size > 20: z = max(8, z - 2)
                elif size > 8: z = max(9, z - 1)
        for lon, lat in where:
            pts.append({"a": round(lat, 5), "o": round(lon, 5), "n": nm, "k": k, "z": z, "r": r})

# إزالة التكرار: نفس الاسم والنوع خلال ٢ كم
pts.sort(key=lambda x: (x["r"], x["z"]))
keep, grid = [], {}
for q in pts:
    cell = (round(q["a"] * 50), round(q["o"] * 50))
    dup = False
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for o in grid.get((cell[0] + dx, cell[1] + dy), []):
                if o["n"] == q["n"] and km((o["o"], o["a"]), (q["o"], q["a"])) < 2: dup = True
    if not dup:
        keep.append(q); grid.setdefault(cell, []).append(q)
json.dump(keep, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
from collections import Counter
print("names:", len(keep), dict(Counter(q["k"] for q in keep).most_common()))
