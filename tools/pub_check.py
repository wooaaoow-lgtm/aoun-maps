import json, sys, urllib.request, yaml
CUT = "2026-12-18T08:18:00"
lock = yaml.safe_load(open("tools/pub/pubspec.lock"))["packages"]
over, report = {}, []
for name, p in sorted(lock.items()):
    if p.get("source") != "hosted": continue
    v = p["version"]
    d = json.load(urllib.request.urlopen(f"https://pub.dev/api/packages/{name}", timeout=30))
    pub = {x["version"]: x["published"] for x in d["versions"]}
    if pub.get(v, "") > CUT:
        older = sorted([(t, ver) for ver, t in pub.items() if t <= CUT and "-" not in ver])
        if older:
            over[name] = older[-1][1]
            report.append(f"{name}: {v} ({pub[v][:10]}) -> {older[-1][1]} ({older[-1][0][:10]})")
open("tools/pub/overrides.json", "w").write(json.dumps(over, indent=1))
print("\n".join(report) or "no newer packages")
