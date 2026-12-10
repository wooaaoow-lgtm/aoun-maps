#!/usr/bin/env bash
# بناء حزمة خرائط منطقة: ./build.sh <region> [test]
set -euo pipefail
cd "$(dirname "$0")"
REGION="$1"; TEST="${2:-}"
BBOX=$(python3 -c "import json;print(','.join(map(str,json.load(open('regions.json'))['$REGION']['bbox'])))")
# الحدود القصوى للتكبير (التطبيق يكبّر ما بعدها تلقائيًا)
S_MIN=6; S_MAX=14; SAT_MAX=13; T_MAX=12
if [ "$TEST" = "test" ]; then
  # تجربة: مربع صغير حول المدينة بكل مستويات التكبير
  BBOX=$(python3 -c "import json;b=json.load(open('regions.json'))['$REGION']['bbox'];c=((b[0]+b[2])/2,(b[1]+b[3])/2);print('41.55,27.40,41.85,27.65' if '$REGION'=='hail' else f'{c[0]-.15},{c[1]-.12},{c[0]+.15},{c[1]+.12}')")
  WORK="work/$REGION-test"
fi
WORK="${WORK:-work/$REGION}"; mkdir -p "$WORK" dist

if [ ! -f "$WORK/streets.pmtiles" ]; then
  for d in 0 1 2 3 4 5 6; do
    DATE=$(date -u -d "-$d day" +%Y%m%d)
    if curl -sfI "https://build.protomaps.com/$DATE.pmtiles" >/dev/null; then break; fi
  done
  echo "Protomaps build $DATE"
  ./pmtiles extract "https://build.protomaps.com/$DATE.pmtiles" "$WORK/streets.pmtiles" --bbox="$BBOX" --maxzoom=$S_MAX
fi
python3 terrain.py "$WORK/terrain" "$BBOX" $S_MIN $T_MAX &
TP=$!
python3 satellite.py "$WORK/satellite" "$BBOX" $S_MIN $SAT_MAX &
SP=$!
SPR=$(ls -d assets/sprites/v* | sort -V | tail -1)
xvfb-run -a node streets.mjs "$WORK/streets.pmtiles" assets/fonts "$SPR" "$WORK/streets" "$BBOX" $S_MIN $S_MAX
wait $TP; wait $SP
python3 package.py "$WORK" "$REGION" dist
