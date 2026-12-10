#!/usr/bin/env bash
# بناء حزمة خرائط منطقة: ./build.sh <region> [test]
# LAYERS (اختياري): الطبقات المطلوبة، الافتراضي كلها
set -euo pipefail
cd "$(dirname "$0")"
REGION="$1"; TEST="${2:-}"
LAYERS="${LAYERS:-streets satellite terrain labels towers}"
has() { [[ " $LAYERS " == *" $1 "* ]]; }
BBOX=$(python3 -c "import json;print(','.join(map(str,json.load(open('regions.json'))['$REGION']['bbox'])))")
# الحدود القصوى للتكبير (التطبيق يكبّر ما بعدها تلقائيًا)
S_MIN=6; S_MAX=14; SAT_MAX=13; T_MAX=12
if [ "$TEST" = "test" ]; then
  # تجربة: مربع صغير حول المدينة بكل مستويات التكبير
  BBOX=$(python3 -c "import json;b=json.load(open('regions.json'))['$REGION']['bbox'];c=((b[0]+b[2])/2,(b[1]+b[3])/2);print('41.55,27.40,41.85,27.65' if '$REGION'=='hail' else f'{c[0]-.15},{c[1]-.12},{c[0]+.15},{c[1]+.12}')")
  WORK="work/$REGION-test"
fi
WORK="${WORK:-work/$REGION}"; mkdir -p "$WORK" dist

# أسماء الجبال والأودية + أبراج الاتصالات من OpenStreetMap
if has labels || has towers || has streets; then
  if [ ! -f work/gcc.osm.pbf ]; then
    # مصدران لبيانات OpenStreetMap: Geofabrik ثم الموقع الفرنسي الاحتياطي
    curl -sfL --retry 4 --retry-delay 20 --retry-all-errors -o work/gcc.osm.pbf https://download.geofabrik.de/asia/gcc-states-latest.osm.pbf \
      || curl -sfL --retry 4 --retry-delay 20 --retry-all-errors -o work/gcc.osm.pbf https://download.openstreetmap.fr/extracts/asia/saudi_arabia-latest.osm.pbf
  fi
  osmium extract -b "$BBOX" work/gcc.osm.pbf -o "$WORK/area.osm.pbf" --overwrite
  osmium tags-filter "$WORK/area.osm.pbf" \
    nwr/natural=peak,hill,valley,saddle,ridge,cliff,volcano nwr/waterway=wadi,stream,river \
    nwr/man_made=mast,tower,communications_tower -o "$WORK/feat.osm.pbf" --overwrite
  osmium export "$WORK/feat.osm.pbf" -f geojsonseq -o "$WORK/feat.geojsonseq" --overwrite
  python3 osm.py "$WORK/feat.geojsonseq" "$WORK"
  if has towers; then mkdir -p "$WORK/towers"; cp "$WORK/towers.json" "$WORK/towers/$REGION.json"; fi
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
if has terrain; then python3 terrain.py "$WORK/terrain" "$BBOX" $S_MIN $T_MAX & PIDS+=($!); fi
if has satellite; then python3 satellite.py "$WORK/satellite" "$BBOX" $S_MIN $SAT_MAX & PIDS+=($!); fi
SPR=$(ls -d assets/sprites/v* | sort -V | tail -1)
export NAMES="$WORK/names.geojson"
if has streets; then xvfb-run -a node streets.mjs "$WORK/streets.pmtiles" assets/fonts "$SPR" "$WORK/streets" "$BBOX" $S_MIN $S_MAX; fi
if has labels; then MODE=labels xvfb-run -a node streets.mjs "$WORK/streets.pmtiles" assets/fonts "$SPR" "$WORK/labels" "$BBOX" $S_MIN $S_MAX; fi
for p in "${PIDS[@]}"; do wait "$p"; done
python3 package.py "$WORK" "$REGION" dist
