// رسم الخريطة الميدانية (طرق وأسماء بالعربي) من بيانات OpenStreetMap المفتوحة (Protomaps)
// الاستخدام: node streets.mjs <pmtiles> <fonts-dir> <sprites-dir> <out-dir> <minLon,minLat,maxLon,maxLat> <minZ> <maxZ>
import fs from "node:fs";
import path from "node:path";
import mbgl from "@maplibre/maplibre-gl-native";
import sharp from "sharp";
import { PMTiles } from "pmtiles";
import { layers, namedFlavor } from "@protomaps/basemaps";

const [pmPath, fontsDir, spritesDir, outDir, bboxStr, minZs, maxZs] = process.argv.slice(2);
const bbox = bboxStr.split(",").map(Number);
const minZ = Number(minZs), maxZ = Number(maxZs);
const WORKERS = Number(process.env.WORKERS || 4);
// MODE=labels: أسماء فقط بخلفية شفافة (تُعرض فوق الأقمار الصناعية والتضاريس)
const LABELS = process.env.MODE === "labels";
const NAMES = process.env.NAMES; // ملف أسماء الجبال والأودية من OpenStreetMap
const RATIO = 2; // صور 512 بكسل لشاشات الجوال الحادة

class NodeSource {
  constructor(p) { this.p = p; this.fd = fs.openSync(p, "r"); }
  getKey() { return this.p; }
  async getBytes(offset, length) {
    const buf = Buffer.alloc(length);
    fs.readSync(this.fd, buf, 0, length, offset);
    return { data: buf.buffer.slice(buf.byteOffset, buf.byteOffset + length) };
  }
}
const pm = new PMTiles(new NodeSource(pmPath));
const header = await pm.getHeader();
const dataMaxZ = header.maxZoom;

let baseLayers = layers("protomaps", namedFlavor("light"), { lang: "ar" });
const sources = { protomaps: { type: "vector", tiles: ["pmt://{z}/{x}/{y}"], maxzoom: dataMaxZ, minzoom: 0 } };
const halo = LABELS ? { "text-color": "#ffffff", "text-halo-color": "rgba(0,0,0,0.85)", "text-halo-width": 1.8 } : null;
if (LABELS) {
  baseLayers = baseLayers.filter((l) => l.type === "symbol" && !["roads_oneway", "address_label"].includes(l.id)).map((l) => ({ ...l, paint: { ...(l.paint || {}), ...halo } }));
}
const extra = [];
if (NAMES && fs.existsSync(NAMES)) {
  sources.aoun = { type: "geojson", data: JSON.parse(fs.readFileSync(NAMES, "utf8")) };
  const isLine = ["==", ["geometry-type"], "LineString"];
  const water = ["in", ["get", "kind"], ["literal", ["wadi", "stream", "river", "valley"]]];
  const relief = ["in", ["get", "kind"], ["literal", ["peak", "hill", "ridge", "saddle", "cliff", "volcano"]]];
  const wadiPaint = LABELS ? { "text-color": "#bfe3ff", "text-halo-color": "rgba(0,0,0,0.85)", "text-halo-width": 1.8 } : { "text-color": "#2a6fb0", "text-halo-color": "#ffffff", "text-halo-width": 1.6 };
  const reliefPaint = LABELS ? { "text-color": "#ffe2b0", "text-halo-color": "rgba(0,0,0,0.85)", "text-halo-width": 1.8 } : { "text-color": "#7a4a1c", "text-halo-color": "#ffffff", "text-halo-width": 1.6 };
  extra.push(
    { id: "aoun-wadi-line", type: "symbol", source: "aoun", minzoom: 10, filter: ["all", water, isLine],
      layout: { "symbol-placement": "line", "text-field": ["get", "label"], "text-font": ["Noto Sans Medium"], "text-size": 13, "symbol-spacing": 350 }, paint: wadiPaint },
    { id: "aoun-wadi-point", type: "symbol", source: "aoun", minzoom: 10, filter: ["all", water, ["!", isLine]],
      layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Medium"], "text-size": 13 }, paint: wadiPaint },
    { id: "aoun-relief-dot", type: "circle", source: "aoun", minzoom: 9, filter: ["all", relief, ["==", ["geometry-type"], "Point"]],
      paint: { "circle-radius": 3, "circle-color": "#7a4a1c", "circle-stroke-color": "#ffffff", "circle-stroke-width": 1 } },
    { id: "aoun-relief", type: "symbol", source: "aoun", minzoom: 9, filter: relief,
      layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Medium"], "text-size": 13, "text-offset": [0, 0.9], "text-anchor": "top" }, paint: reliefPaint },
  );
}
const style = {
  version: 8,
  glyphs: "glyph://{fontstack}/{range}",
  sprite: "sprite://light",
  sources,
  layers: [...baseLayers, ...extra],
};

function request(req, cb) {
  const u = req.url;
  try {
    let m;
    if ((m = u.match(/^pmt:\/\/(\d+)\/(\d+)\/(\d+)/))) {
      pm.getZxy(+m[1], +m[2], +m[3]).then((r) => cb(null, r ? { data: Buffer.from(r.data) } : {})).catch(() => cb(null, {}));
      return;
    }
    if ((m = u.match(/^glyph:\/\/(.+)\/(\d+-\d+)$/))) {
      const stack = decodeURIComponent(m[1]).split(",")[0].trim();
      const f = path.join(fontsDir, stack, m[2] + ".pbf");
      return fs.readFile(f, (e, d) => cb(null, e ? {} : { data: d }));
    }
    if ((m = u.match(/^sprite:\/\/(.+)$/))) {
      return fs.readFile(path.join(spritesDir, m[1]), (e, d) => cb(null, e ? {} : { data: d }));
    }
  } catch (e) { /* نتجاهل */ }
  cb(null, {});
}

const lon2x = (lon, z) => Math.floor(((lon + 180) / 360) * 2 ** z);
const lat2y = (lat, z) => { const r = (lat * Math.PI) / 180; return Math.floor(((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * 2 ** z); };
const x2lon = (x, z) => (x / 2 ** z) * 360 - 180;
const y2lat = (y, z) => { const n = Math.PI - (2 * Math.PI * y) / 2 ** z; return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n))); };

// مهام الرسم: نرسم «بلاطة كبيرة» 4×4 ثم نقصّها — حتى لا تنقطع الأسماء عند الحواف
const jobs = [];
for (let z = minZ; z <= maxZ; z++) {
  const m = Math.min(4, 2 ** z);
  const x0 = lon2x(bbox[0], z), x1 = lon2x(bbox[2], z), y0 = lat2y(bbox[3], z), y1 = lat2y(bbox[1], z);
  for (let mx = Math.floor(x0 / m) * m; mx <= x1; mx += m)
    for (let my = Math.floor(y0 / m) * m; my <= y1; my += m) jobs.push({ z, m, mx, my, x0, x1, y0, y1 });
}
console.log(`streets: ${jobs.length} metatiles z${minZ}-${maxZ}, data maxzoom ${dataMaxZ}`);

function makeMap() {
  const map = new mbgl.Map({ request, ratio: RATIO });
  map.load(style);
  return map;
}
const render = (map, opts) => new Promise((res, rej) => map.render(opts, (e, buf) => (e ? rej(e) : res(buf))));

let done = 0, tiles = 0;
async function worker() {
  let map = makeMap();
  while (jobs.length) {
    const j = jobs.shift();
    const size = 256 * j.m;
    const cx = x2lon(j.mx + j.m / 2, j.z), cy = y2lat(j.my + j.m / 2, j.z);
    let buf;
    try {
      buf = await render(map, { zoom: j.z - 1, center: [cx, cy], width: size, height: size });
    } catch (e) {
      console.error("render failed", j.z, j.mx, j.my, e.message);
      map.release();
      map = makeMap();
      continue;
    }
    const W = size * RATIO;
    const raw = await sharp(buf, { raw: { width: W, height: W, channels: 4, premultiplied: true } }).raw().toBuffer();
    for (let dx = 0; dx < j.m; dx++) for (let dy = 0; dy < j.m; dy++) {
      const x = j.mx + dx, y = j.my + dy;
      if (x < j.x0 || x > j.x1 || y < j.y0 || y > j.y1) continue;
      const T = 256 * RATIO, left = dx * T, top = dy * T;
      if (LABELS) {
        // نتخطى البلاطة الشفافة بالكامل (لا أسماء فيها)
        let any = false;
        for (let r = top; r < top + T && !any; r++) {
          const row = r * W * 4;
          for (let c = left; c < left + T; c++) if (raw[row + c * 4 + 3] > 8) { any = true; break; }
        }
        if (!any) continue;
      }
      const dir = path.join(outDir, String(j.z), String(x));
      fs.mkdirSync(dir, { recursive: true });
      let tile = sharp(raw, { raw: { width: W, height: W, channels: 4 } }).extract({ left, top, width: T, height: T });
      if (!LABELS) tile = tile.removeAlpha();
      await tile.png({ palette: true, quality: LABELS ? 90 : 85, compressionLevel: 9 }).toFile(path.join(dir, String(y)));
      tiles++;
    }
    if (++done % 50 === 0) console.log(`streets ${done} metatiles, ${tiles} tiles`);
  }
  map.release();
}
await Promise.all(Array.from({ length: WORKERS }, worker));
console.log(`streets done: ${tiles} tiles`);
