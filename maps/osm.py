"""استخراج أسماء الجبال والأودية ومواقع أبراج الاتصالات من بيانات OpenStreetMap
الاستخدام: python osm.py <features.geojsonseq> <work-dir>"""
import json, sys

src, work = sys.argv[1], sys.argv[2]

def label(p):
    return p.get("name:ar") or p.get("name") or p.get("name:en")

def center(g):
    t, c = g["type"], g["coordinates"]
    if t == "Point": return c
    pts = c if t == "LineString" else c[0] if t == "Polygon" else c[0][0] if t == "MultiPolygon" else [c[0]]
    if t == "MultiLineString": pts = c[0]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return [sum(xs) / len(xs), sum(ys) / len(ys)]

KIND_AR = {"peak": "جبل", "hill": "تل", "valley": "وادي", "ridge": "سلسلة", "saddle": "ثنية", "cliff": "جرف",
           "wadi": "وادي", "stream": "شعيب", "river": "وادي"}
names, towers, water = [], [], []
WATER_AR = {"water_well": "بئر", "spring": "عين", "water_tower": "خزان مياه", "storage_tank": "خزان مياه", "reservoir_covered": "خزان مياه",
            "drinking_water": "نقطة ماء صالح للشرب", "water_point": "نقطة تعبئة ماء", "oasis": "واحة"}
with open(src, encoding="utf-8") as f:
    for line in f:
        line = line.strip().lstrip("\x1e")
        if not line: continue
        ft = json.loads(line)
        p, g = ft.get("properties") or {}, ft.get("geometry")
        if not g: continue
        mm = p.get("man_made")
        # مصادر المياه
        wkind = None
        if mm in ("water_well", "water_tower", "reservoir_covered"): wkind = mm
        elif mm == "storage_tank" and (p.get("content") == "water" or "ماء" in (label(p) or "") or "مياه" in (label(p) or "")): wkind = mm
        elif p.get("natural") == "spring": wkind = "spring"
        elif p.get("amenity") in ("drinking_water", "water_point"): wkind = p["amenity"]
        elif "oasis" in (p.get("place"), p.get("natural"), p.get("landuse")) or (label(p) or "").startswith("واحة"): wkind = "oasis"
        if wkind:
            lon, lat = center(g)
            water.append({"lat": round(lat, 6), "lng": round(lon, 6), "kind": wkind, "type": WATER_AR[wkind], "name": label(p) or "",
                          "drinking": p.get("drinking_water", ""), "operator": p.get("operator") or ""})
            continue
        is_comm = p.get("tower:type") == "communication" or mm == "communications_tower" or any(k.startswith("communication:") for k in p)
        if mm in ("mast", "tower", "communications_tower") and (is_comm or mm == "mast"):
            lon, lat = center(g)
            towers.append({
                "lat": round(lat, 6), "lng": round(lon, 6),
                "type": "برج اتصالات" if is_comm else "سارية",
                "operator": p.get("operator") or "", "height": p.get("height") or "", "name": label(p) or "",
            })
            continue
        nm = label(p)
        if not nm: continue
        kind = p.get("natural") or p.get("waterway")
        if not kind: continue
        geom = g
        if g["type"] in ("Polygon", "MultiPolygon"):
            geom = {"type": "Point", "coordinates": center(g)}
        names.append({"type": "Feature", "geometry": geom, "properties": {"label": nm, "kind": kind, "kindAr": KIND_AR.get(kind, "")}})

json.dump({"type": "FeatureCollection", "features": names}, open(f"{work}/names.geojson", "w", encoding="utf-8"), ensure_ascii=False)
json.dump(towers, open(f"{work}/towers.json", "w", encoding="utf-8"), ensure_ascii=False)
json.dump(water, open(f"{work}/water.json", "w", encoding="utf-8"), ensure_ascii=False)
print(f"osm: {len(names)} named features, {len(towers)} towers/masts, {len(water)} water sources", flush=True)
