// The streets, parks, water and airports under the BART lines on the system map (ui/networkMap.js),
// from OpenStreetMap. The data is assets/map/streets.json for the whole map and, once it is zoomed
// in, assets/map/streets_near.json with every street near the Red Line, both built by
// pipeline/build_street_map.py, whose header describes the format.
//
// Stroking thousands of streets every frame would be slow, so they are drawn once into a layer, a
// canvas a little larger than the screen, and the layer is copied to the screen each frame: moved
// as the map is dragged, stretched a little as it is zoomed. It is drawn again when the view
// leaves it, when the zoom has changed by a third, or when the zoom comes to rest (layerIsStale).
// Each tile's streets are one Path2D in metres, built the first time the tile is seen, so drawing
// the layer strokes a few dozen paths.
import { assetUrl } from '../assetUrl.js';

const WIDE_URL = '/map/streets.json';
const NEAR_URL = '/map/streets_near.json';
const NEAR_SCALE = 0.045; // px per metre: from here on the fine streets are fetched and drawn
const LAYER_MARGIN = 0.25; // of the screen, drawn past each edge
const MAX_STRETCH = 1.33; // how far the layer is stretched or shrunk before it is drawn again
const SETTLE_MS = 140; // a zoom this long at rest is drawn sharp
const MAX_LAYER_RATIO = 2; // a phone's 3 pixels to the point would make the layer needlessly large

// Muted, so the lines stand out: land darkest, roads a step lighter the more they carry.
export const COLOURS = {
  land: '#1a1d21', water: '#10293b', shore: '#234a63', park: '#1e2f26', airport: '#262a32', runway: '#3d434e', casing: '#15181b',
};

// The roads in the order they are drawn. Each shows from a zoom on (px per metre), as wide as its
// carriageway in metres but never thinner than `min` pixels.
export const ROADS = [
  { kind: 'ramp', from: 0.11, metres: 7, min: 0.7, colour: '#4c4b42' },
  { kind: 'street', from: 0.085, metres: 8, min: 0.55, colour: '#2f353c' },
  { kind: 'tertiary', from: 0.05, metres: 10, min: 0.7, colour: '#3a4149' },
  { kind: 'secondary', from: 0.022, metres: 13, min: 0.75, colour: '#434b55' },
  { kind: 'primary', from: 0, metres: 15, min: 0.7, colour: '#4f5965' },
  { kind: 'freeway', from: 0, metres: 15, min: 1.1, colour: '#6e6b56' },
];
const CASING_SCALE = 0.16; // from here on the roads have a dark edge, which keeps crossings clear
const CASING_PX = 1.5;

/** [x, y, dx, dy, ...] as points [[x, y], ...]: each step added to the point before it. */
export function unpack(steps, from = 0) {
  const points = [[steps[from], steps[from + 1]]];
  for (let k = from + 2; k < steps.length; k += 2) {
    const [x, y] = points.at(-1);
    points.push([x + steps[k], y + steps[k + 1]]);
  }
  return points;
}

/** The tiles ("column,row") that a box in metres touches. */
export function tilesIn({ x0, y0, x1, y1 }, tileM) {
  const keys = [];
  for (let col = Math.floor(x0 / tileM); col <= Math.floor(x1 / tileM); col++) {
    for (let row = Math.floor(y0 / tileM); row <= Math.floor(y1 / tileM); row++) keys.push(`${col},${row}`);
  }
  return keys;
}

/** The box in metres that a screen shows, `margin` of its size past each edge. */
export function viewBounds(view, width, height, margin = 0) {
  const halfX = (width * (0.5 + margin)) / view.scale;
  const halfY = (height * (0.5 + margin)) / view.scale;
  return { x0: view.x - halfX, y0: view.y - halfY, x1: view.x + halfX, y1: view.y + halfY };
}

/**
 * Whether the layer must be drawn again for a view.
 * @param {{view: object, width: number, height: number} | null} layer the view and the screen it was drawn for
 * @param {{x: number, y: number, scale: number}} view
 * @param {number} restingMs how long the zoom has stood still
 */
export function layerIsStale(layer, view, width, height, restingMs) {
  if (!layer || layer.width !== width || layer.height !== height) return true;
  const stretch = view.scale / layer.view.scale;
  if (stretch > MAX_STRETCH || stretch < 1 / MAX_STRETCH || (stretch !== 1 && restingMs >= SETTLE_MS)) return true;
  const drawn = viewBounds(layer.view, width, height, LAYER_MARGIN);
  const shown = viewBounds(view, width, height);
  return shown.x0 < drawn.x0 || shown.y0 < drawn.y0 || shown.x1 > drawn.x1 || shown.y1 > drawn.y1;
}

/** Add a ring or a street to a path. */
function trace(path, points, closed) {
  points.forEach(([x, y], k) => (k ? path.lineTo(x, y) : path.moveTo(x, y)));
  if (closed) path.closePath();
}

function areaPath(polygons, points = unpack) {
  const path = new Path2D();
  for (const rings of polygons) for (const ring of rings) trace(path, points(ring), true);
  return path;
}

/** One of the two files, with its paths. A tile's paths are built when it is first asked for. */
function prepare(json) {
  const built = new Map();
  return {
    ...json,
    areaPaths: Object.fromEntries(Object.entries(json.areas).map(([kind, polygons]) => [kind, areaPath(polygons)])),
    tilePaths(key) {
      if (!built.has(key)) {
        const paths = {};
        for (const [kind, streets] of Object.entries(json.tiles[key] ?? {})) {
          paths[kind] = new Path2D();
          for (const street of streets) trace(paths[kind], unpack(street, 1), false);
        }
        built.set(key, paths);
      }
      return built.get(key);
    },
  };
}

/** The street map, with nothing loaded yet. */
export function createStreetMap() {
  const files = { wide: null, near: null };
  const loading = {};
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d', { alpha: false });
  let layer = null; // { view, width, height }: what the canvas was drawn for
  let shore = null; // the bay and the ocean, from bart_map.json
  let lastScale = 0;
  let scaleChangedAt = 0;

  /** Fetch one of the files. The map works without it, so a failure is logged and the next opening tries again. */
  function load(name, url) {
    loading[name] ??= fetch(assetUrl(url))
      .then((response) => {
        if (!response.ok) throw new Error(`${url} answered ${response.status}`);
        return response.json();
      })
      .then((json) => {
        files[name] = prepare(json);
        layer = null;
      })
      .catch((error) => console.error("The system map's streets did not load", error));
    return loading[name];
  }

  /** The files that show at a scale, the whole map's first. */
  const shown = (scale) => [files.wide, scale >= NEAR_SCALE ? files.near : null].filter(Boolean);

  function drawAreas(sources) {
    const fill = (kind, colour) => {
      ctx.fillStyle = colour;
      for (const { areaPaths } of sources) if (areaPaths[kind]) ctx.fill(areaPaths[kind], 'evenodd');
    };
    fill('park', COLOURS.park);
    ctx.fillStyle = COLOURS.water;
    ctx.fill(shore, 'evenodd');
    ctx.strokeStyle = COLOURS.shore;
    ctx.lineWidth = 1 / layer.view.scale;
    ctx.stroke(shore);
    fill('lake', COLOURS.water);
    fill('airport', COLOURS.airport);
    ctx.strokeStyle = COLOURS.runway;
    ctx.lineCap = 'butt';
    for (const [width, ...steps] of files.wide?.runways ?? []) {
      const path = new Path2D();
      trace(path, unpack(steps), false);
      ctx.lineWidth = Math.max(width, 1.2 / layer.view.scale);
      ctx.stroke(path);
    }
  }

  function drawRoads(sources, bounds) {
    const { scale } = layer.view;
    const tiles = sources.flatMap((file) => tilesIn(bounds, file.tileM).map((key) => file.tilePaths(key)));
    const stroke = (kind, px, colour) => {
      ctx.lineWidth = px / scale;
      ctx.strokeStyle = colour;
      for (const paths of tiles) if (paths[kind]) ctx.stroke(paths[kind]);
    };
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    for (const { kind, from, metres, min, colour } of ROADS) {
      if (scale < from) continue;
      const px = Math.max(min, metres * scale);
      if (scale >= CASING_SCALE) stroke(kind, px + CASING_PX, COLOURS.casing);
      stroke(kind, px, colour);
    }
  }

  function drawLayer(view, width, height) {
    const ratio = Math.min(MAX_LAYER_RATIO, window.devicePixelRatio || 1);
    canvas.width = Math.ceil(width * (1 + 2 * LAYER_MARGIN) * ratio);
    canvas.height = Math.ceil(height * (1 + 2 * LAYER_MARGIN) * ratio);
    layer = { view, width, height, ratio };
    ctx.fillStyle = COLOURS.land;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const k = view.scale * ratio; // from here on the context is in metres, y up
    ctx.setTransform(k, 0, 0, -k, canvas.width / 2 - view.x * k, canvas.height / 2 + view.y * k);
    const sources = shown(view.scale);
    drawAreas(sources);
    drawRoads(sources, viewBounds(view, width, height, LAYER_MARGIN));
  }

  return {
    /** Start loading, with the bay's polygons from bart_map.json ([ring, holes...] of plain points). */
    open(water) {
      shore ??= areaPath(water, (ring) => ring);
      if (!files.wide) load('wide', WIDE_URL);
    },
    /** Give back the layer's memory until the map opens again, and let a file that failed be tried again. */
    close() {
      layer = null;
      canvas.width = canvas.height = 0;
      for (const name of Object.keys(files)) if (!files[name]) delete loading[name];
    },
    /**
     * Copy the streets to the screen, drawing the layer again first if the view has left it.
     * @param {CanvasRenderingContext2D} screen in CSS pixels
     * @returns {boolean} whether the layer was drawn again, so the names should be chosen again too
     */
    draw(screen, view, width, height, now = performance.now()) {
      if (view.scale !== lastScale) [lastScale, scaleChangedAt] = [view.scale, now];
      if (view.scale >= NEAR_SCALE && !files.near) load('near', NEAR_URL);
      const redraw = layerIsStale(layer, view, width, height, now - scaleChangedAt);
      if (redraw) drawLayer({ ...view }, width, height);
      const stretch = view.scale / layer.view.scale;
      const [w, h] = [(canvas.width / layer.ratio) * stretch, (canvas.height / layer.ratio) * stretch];
      let x = width / 2 + (layer.view.x - view.x) * view.scale - w / 2;
      let y = height / 2 - (layer.view.y - view.y) * view.scale - h / 2;
      // At rest the layer goes on whole device pixels, or thin streets blur as the map follows the train.
      if (stretch === 1) [x, y] = [x, y].map((at) => Math.round(at * layer.ratio) / layer.ratio);
      screen.drawImage(canvas, x, y, w, h);
      return redraw;
    },
    /** The files that show at a scale, for their names (ui/mapLabels.js). */
    shown,
  };
}
