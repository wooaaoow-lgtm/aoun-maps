#!/usr/bin/env bash
# بناء حزمة خرائط منطقة: ./build.sh <region> [test]
# LAYERS (اختياري): الطبقات المطلوبة، الافتراضي كلها
set -euo pipefail
cd "$(dirname "$0")"
REGION="$1"; TEST="${2:-}"
LAYERS="${LAYERS:-streets satellite terrain labels towers water names}"
# الأبراج والمياه في حزمة المملكة فقط (منعًا للتكرار في حزم المناطق)
if [ "${REGION:-${1:-}}" != "ksa" ]; then LAYERS="${LAYERS// towers/}"; fi
has() { [[ " $LAYERS " == *" $1 "* ]]; }
BBOX=$(python3 -c "import json;print(','.join(map(str,json.load(open('regions.json'))['$REGION']['bbox'])))")
# الحدود القصوى للتكبير (التطبيق يكبّر ما بعدها تلقائيًا)
S_MIN=6; S_MAX=14; SAT_MAX=13; T_MAX=12; SAT_MIN=6; T_MIN=6; L_MIN=6; L_MAX=14
# حدود تكبير خاصة بالمنطقة (مثل الخريطة العامة للمملكة)
eval "$(python3 -c "
import json;r=json.load(open('regions.json'))['$REGION'];z=r.get('zoom',{})
for k,(a,b) in {'S':z.get('streets',[6,14]),'SAT':z.get('satellite',[6,13]),'T':z.get('terrain',[6,12]),'L':z.get('labels',[6,14])}.items(): print(f'{k}_MIN={a}; {k}_MAX={b}')
print('HAS_WATER=' + ('1' if r.get('water') else '0'))
")"
if [ "$TEST" = "test" ]; then
  # تجربة: مربع صغير حول المدينة بكل مستويات التكبير
  BBOX=$(python3 -c "import json;b=json.load(open('regions.json'))['$REGION']['bbox'];c=((b[0]+b[2])/2,(b[1]+b[3])/2);print('41.55,27.40,41.85,27.65' if '$REGION'=='hail' else f'{c[0]-.15},{c[1]-.12},{c[0]+.15},{c[1]+.12}')")
  WORK="work/$REGION-test"
fi
WORK="${WORK:-work/$REGION}"; mkdir -p "$WORK" dist

# أسماء الجبال والأودية + أبراج الاتصالات من OpenStreetMap
if has labels || has towers || has streets || has water || has names; then
  # نسخة مخزنة من بيانات OpenStreetMap في الإصدار نفسه (أسرع ولا تُرفض)
  [ -f work/gcc.osm.pbf ] || gh release download maps-v1 -p 'osm-gcc.osm.pbf' -O work/gcc.osm.pbf 2>/dev/null || true
  if [ ! -f work/gcc.osm.pbf ]; then
    # مصدران لبيانات OpenStreetMap: Geofabrik ثم الموقع الفرنسي الاحتياطي
    curl -sfL --retry 4 --retry-delay 20 --retry-all-errors -o work/gcc.osm.pbf https://download.geofabrik.de/asia/gcc-states-latest.osm.pbf \
      || curl -sfL --retry 4 --retry-delay 20 --retry-all-errors -o work/gcc.osm.pbf https://download.openstreetmap.fr/extracts/asia/saudi_arabia-latest.osm.pbf
    cp work/gcc.osm.pbf work/osm-gcc.osm.pbf && (gh release upload maps-v1 work/osm-gcc.osm.pbf --clobber || true) && rm -f work/osm-gcc.osm.pbf
  fi
  osmium extract -b "$BBOX" work/gcc.osm.pbf -o "$WORK/area.osm.pbf" --overwrite
  osmium tags-filter "$WORK/area.osm.pbf" \
    nwr/natural=peak,hill,valley,saddle,ridge,cliff,volcano nwr/waterway=wadi,stream,river \
    nwr/man_made=mast,tower,communications_tower,water_well,water_tower,storage_tank,reservoir_covered \
    nwr/natural=spring,oasis nwr/amenity=drinking_water,water_point nwr/place=oasis nwr/landuse=oasis \
    -o "$WORK/feat.osm.pbf" --overwrite
  osmium export "$WORK/feat.osm.pbf" -f geojsonseq -o "$WORK/feat.geojsonseq" --overwrite
  python3 osm.py "$WORK/feat.geojsonseq" "$WORK"
  if has towers; then mkdir -p "$WORK/towers"; cp "$WORK/towers.json" "$WORK/towers/$REGION.json"; fi
  if has water && [ "$HAS_WATER" = "1" ]; then mkdir -p "$WORK/water"; cp "$WORK/water.json" "$WORK/water/$REGION.json"; fi
  if has names; then
    # أسماء المعالم كنص (يرسمها التطبيق بحجم ثابت مهما قرّب العضو)
    osmium tags-filter "$WORK/area.osm.pbf" n/place w/place r/place nwr/natural=peak,hill,ridge,valley,saddle,sand,dune,scrub,wetland,bare_rock,cave_entrance,sinkhole,heath,grassland w/waterway=wadi,river,stream r/waterway=wadi,river,stream -o "$WORK/names.osm.pbf" --overwrite
    osmium export "$WORK/names.osm.pbf" -f geojsonseq -o "$WORK/names.geojsonseq" --overwrite
    mkdir -p "$WORK/names" && python3 names.py "$WORK/names.geojsonseq" "$WORK/names/$REGION.json"
  fi
fi

if has streets || has labels; then
  if [ ! -f "$WORK/streets.pmtiles" ]; then
    for d in 0 1 2 3 4 5 6; do
      DATE=$(date -u -d "-$d day" +%Y%m%d)
      if curl -sfI "https://build.protomaps.com/$DATE.pmtiles" >/dev/null; then break; fi
    done
    echo "Protomaps build $DATE"
    ./pmtiles extract "https://build.protomaps.com/$DATE.pmtiles" "$WORK/streets.pmtiles" --bbox="$BBOX" --maxzoom=$S_MAX
  fi
fi
PIDS=()
if has terrain; then python3 terrain.py "$WORK/terrain" "$BBOX" $T_MIN $T_MAX & PIDS+=($!); fi
if has satellite; then python3 satellite.py "$WORK/satellite" "$BBOX" $SAT_MIN $SAT_MAX & PIDS+=($!); fi
SPR=$(ls -d assets/sprites/v* | sort -V | tail -1)
export NAMES="$WORK/names.geojson"
if has streets; then xvfb-run -a node streets.mjs "$WORK/streets.pmtiles" assets/fonts "$SPR" "$WORK/streets" "$BBOX" $S_MIN $S_MAX; fi
if has labels; then MODE=labels xvfb-run -a node streets.mjs "$WORK/streets.pmtiles" assets/fonts "$SPR" "$WORK/labels" "$BBOX" $L_MIN $L_MAX; fi
for p in "${PIDS[@]}"; do wait "$p"; done
# تحسين الأقمار الصناعية بألوان طبيعية + تظليل التضاريس من Copernicus DEM (مجاني)
if has satellite && [ "${ENHANCE:-1}" = "1" ]; then
  SHADE=$(python3 -c "import json;print(json.load(open('regions.json'))['$REGION'].get('enhance',{}).get('shade',0.3))")
  [ "$SHADE" != "0" ] && python3 - "$BBOX" <<'PY'
import math, os, subprocess, sys
b = [float(v) for v in sys.argv[1].split(",")]
os.makedirs("work/dem", exist_ok=True)
for la in range(math.floor(b[1]), math.ceil(b[3])):
    for lo in range(math.floor(b[0]), math.ceil(b[2])):
        n = f"Copernicus_DSM_COG_10_{'N' if la >= 0 else 'S'}{abs(la):02d}_00_{'E' if lo >= 0 else 'W'}{abs(lo):03d}_00_DEM"
        f = f"work/dem/{n}.tif"
        if not os.path.exists(f):
            subprocess.run(["curl", "-sfL", "--retry", "3", "-o", f, f"https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com/{n}/{n}.tif"])
PY
  [ "$SHADE" != "0" ] && ls work/dem/*.tif >/dev/null 2>&1 && gdalbuildvrt -q -overwrite dem.vrt work/dem/*.tif || true
  python3 enhance.py "$WORK/satellite" "$REGION"
fi
python3 package.py "$WORK" "$REGION" dist
