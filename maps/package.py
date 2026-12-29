"""تجميع كل طبقة في ملف zip (بدون ضغط — الصور مضغوطة أصلًا) + manifest.json
الاستخدام: python package.py <work-dir> <region-key> <dist-dir>"""
import json, os, sys, time, zipfile
work, key, dist = sys.argv[1:4]
regions = json.load(open(os.path.join(os.path.dirname(__file__), "regions.json"), encoding="utf-8"))
os.makedirs(dist, exist_ok=True)
layers = {}
for layer in ("streets", "satellite", "terrain", "labels"):
    src = os.path.join(work, layer)
    if not os.path.isdir(src): continue
    name = f"{key}-{layer}.zip"
    zs, count = set(), 0
    with zipfile.ZipFile(os.path.join(dist, name), "w", zipfile.ZIP_STORED) as z:
        for root, _, files in os.walk(src):
            for f in files:
                p = os.path.join(root, f)
                rel = os.path.relpath(p, src).replace(os.sep, "/")
                z.write(p, rel)
                zs.add(int(rel.split("/")[0])); count += 1
    layers[layer] = {"file": name, "size": os.path.getsize(os.path.join(dist, name)), "tiles": count, "minZoom": min(zs), "maxZoom": max(zs), "version": int(time.time() * 1000)}
    print(name, layers[layer], flush=True)
import shutil
for jl in ("towers", "water", "names"):
    tw = os.path.join(work, jl, f"{key}.json")
    if os.path.exists(tw):
        name = f"{key}-{jl}.json"
        shutil.copy(tw, os.path.join(dist, name))
        layers[jl] = {"file": name, "size": os.path.getsize(tw), "count": len(json.load(open(tw, encoding="utf-8"))), "version": int(time.time() * 1000)}
        print(name, layers[jl], flush=True)
man_path = os.path.join(dist, "manifest.json")
man = json.load(open(man_path, encoding="utf-8")) if os.path.exists(man_path) else {"version": 1, "regions": {}}
old = man["regions"].get(key, {}).get("layers", {})
old.update(layers)  # نحدّث الطبقات المبنية فقط ونبقي الباقي كما هو
man["regions"][key] = {"name": regions[key]["name"], "bbox": regions[key]["bbox"], "order": regions[key].get("order", 999), "layers": old}
man["attribution"] = {
    "streets": "© OpenStreetMap contributors · Protomaps",
    "satellite": "Sentinel-2 cloudless 2016 — s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2016 & 2017) · تظليل التضاريس: Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA",
    "terrain": "Terrain Tiles (Mapzen / AWS Open Data) — SRTM, GMTED, ETOPO1",
    "labels": "© OpenStreetMap contributors · Protomaps",
    "towers": "© OpenStreetMap contributors — قد لا تشمل كل الأبراج، وقد تختلف مواقعها",
    "names": "© OpenStreetMap contributors — أسماء المعالم للاسترشاد وقد تختلف",
    "water": "© OpenStreetMap contributors — مواقع المياه للاسترشاد فقط، وقد تختلف عن الواقع أو يتغير حالها. يُرجى التأكد منها ميدانيًا قبل الاعتماد عليها.",
}
json.dump(man, open(man_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ملف وصف المنطقة وحدها (يُجمع منه manifest.json بعد كل بناء — حتى لا تتعارض البناءات المتوازية)
meta = {"key": key, **man["regions"][key], "attribution": man["attribution"]}
json.dump(meta, open(os.path.join(dist, f"{key}-meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
