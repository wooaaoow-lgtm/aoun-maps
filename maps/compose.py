"""يجمع manifest.json من كل ملفات *-meta.json في الإصدار"""
import glob, json, sys
d = sys.argv[1]
man = {"version": 1, "regions": {}, "attribution": {}}
for f in sorted(glob.glob(f"{d}/*-meta.json")):
    m = json.load(open(f, encoding="utf-8"))
    key = m.pop("key")
    man["attribution"].update(m.pop("attribution", {}))
    man["regions"][key] = m
man["regions"] = dict(sorted(man["regions"].items(), key=lambda kv: kv[1].get("order", 999)))
json.dump(man, open(f"{d}/manifest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("regions:", list(man["regions"]))
