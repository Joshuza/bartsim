// The list of every file the published site ships, checked before anything is written. Used by build-site.mjs.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { DAYLIGHT } from '../src/config.js';
import { packLamps } from '../src/packedLamps.js';
import { packLanes, packPoints } from '../src/packedPoints.js';
import { reelFiles } from '../src/ui/reel.js';
import { isSilenced } from '../src/trains.js';
import { LINES } from '../src/ui/routes.js';
import { clearedForPublishing, forPlayers } from './publishing.mjs';
import { SITE } from './site-address.mjs';
import { modelFile, siteIndex } from './site-index.mjs';
import { SPOTS } from './station-spots.mjs';

// Files the sim fetches by a fixed name. test-models/publishing.test.js fails when the sim asks for one that is not here.
export const FIXED = [
  'sf/other_trains_southbound.json', 'sf/other_trains_northbound.json', 'sf/speed_profile.json', 'sf/sections.json',
  'sf/ground_tile.jpg', // the close-up laid over the ground, drawn by pipeline/ground_tile.py
  'sf/built_wear.webp', 'sf/wall_paint.webp', 'sf/street_grid.png', 'sf/trackside.png', // the wear on what people built beside the track: pipeline/built_wear.py, street_grid.py, trackside_map.py
  'sf/station_grain.jpg', // the wear laid over plain station surfaces, drawn by pipeline/station_grain.py
  'grade/film.cube', ...[...Object.values(DAYLIGHT.skies), ...DAYLIGHT.lowSkies].map(({ url }) => url.slice(1)),
  'sf/dressing.glb', 'sf/dressing.webp', 'sf/dressing.json', // the small things in the stations
  'sf/pigeon.glb', 'sf/pigeons.json', // the station pigeons and where each may walk
  'sf/far_lights.bin', // the far lights at night
  'people/people.json', 'people/ridership.json', 'people/platforms_red.json', 'people/seats.json', 'people/floors.json', 'landmarks/landmarks.json',
  'people/rider_load.json', 'people/standing.json', // riders in the train, by hour and standing (riders.js)
  'people/staff.json', // the platform staff: busker, cleaner, police (peopleStaff.js)
  'people/roofs.json', // the open-air stations' roof maps, for their sky cover (coverMap.js)
  'map/bart_map.json', 'map/play_schematic.json', 'map/streets.json', 'map/streets_near.json',
  'ui/trains/fotf.jpg', 'ui/trains/legacy.jpg', // the two trains on the Play screen, drawn by scripts/train-cards.mjs
  ...['cab', 'embarcadero', 'oakland', 'portal', 'sfo'].map((name) => `ui/about/${name}.webp`), // the about page's pictures, frames of the menu's film
  'ui/icon.png', 'ui/share-train.jpg', // the page's icon and the picture a shared link shows, made by pipeline/site_icon.py
  'ui/menu_click.wav', 'ui/menu_music.m4a', 'ui/reel_poster.jpg', // the picture behind the main menu, rendered by the sim
  ...['film.jpg', 'film.mp4', 'film_h264.mp4', 'cab.webp', 'map.webp'].map((name) => `ui/phone/${name}`), // the phone page's film, its still and its pictures
  ...reelFiles(),
  ...['performance', 'balanced', 'high'].map((id) => `ui/quality/${id}.jpg`), // the pictures on the graphics step (qualityScreen.js OFFERED)
  ...Object.keys(SPOTS).map((code) => `ui/stations/${code}.avif`), // the stations' pictures on the Play screen
];
export const FIXED_MODELS = ['train/fotf_d_car.glb', 'train/fotf_e_car.glb', 'train/legacy_a_car.glb', 'train/legacy_b_car.glb', 'train/legacy_c_car.glb', 'people/people.glb', 'people/riders.glb', 'people/staff.glb', 'sf/road_vehicles.glb', 'sf/street_lamp.glb'];
/** Files the build writes for the site instead of copying them, with the lines' centerlines beside them. */
export const WRITTEN = ['sf/models.json', 'optimized.json', 'audio/manifest.json', 'sf/lamps.bin', 'sf/road_traffic.json'];

const jsonReader = (assets) => (path) => {
  try {
    return JSON.parse(readFileSync(join(assets, path), 'utf8'));
  } catch (error) {
    throw new Error(`cannot read assets/${path}: ${error.message}`);
  }
};

/** Every direction's centerline, and the ones each continues into (src/track.js loadChained). */
function centerlinesOf(lines, readJson) {
  const found = new Set();
  for (const { centerlineUrl } of lines.flatMap((line) => line.directions)) {
    for (let url = centerlineUrl.slice(1); url && !found.has(url);) {
      found.add(url);
      const next = readJson(url).continues?.centerline;
      url = next ? url.replace(/[^/]*$/, next) : null;
    }
  }
  return [...found];
}

/** What the site needs, read from the lists in the assets folder: the models, the other files and the sounds. */
function gather(readJson, lines, isPublic) {
  // A line still being built is left out, with the models only it needs (src/ui/routes.js).
  const building = new Set(lines.filter((line) => line.building).map((line) => line.id));
  const models = readJson('sf/models.json').models.filter((entry) => !building.has(entry.route));
  const optimized = readJson('optimized.json').files;
  const landmarks = readJson('landmarks/landmarks.json').landmarks.flatMap(({ near, far }) => [near, far]);
  const urls = [...new Set([...models.map((entry) => entry.url), ...FIXED_MODELS, ...landmarks])];
  const textures = new Set(urls.flatMap((url) => optimized[url]?.textures ?? [])); // pictures two or more models share
  const manifest = readJson('audio/manifest.json');
  const clips = manifest.clips.filter((clip) => !isSilenced(clip) && (!isPublic || clearedForPublishing(clip))); // not what no train says
  const plain = [
    ...FIXED, ...[...textures].map((name) => `textures/${name}`), ...clips.map((clip) => clip.url), manifest.traction_tones,
    ...(manifest.traction_tones_legacy ? [manifest.traction_tones_legacy] : []),
  ];
  const centerlines = centerlinesOf(lines.filter((line) => !line.building), readJson);
  return { models, optimized, urls, manifest, clips, plain, centerlines };
}

/** The street lamps' list as the site sends it, a third of the download (src/packedLamps.js). */
function packedLamps(assets) {
  const bytes = readFileSync(join(assets, 'sf/lamps.bin'));
  return packLamps(new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)));
}

/** What is wrong with a model's optimized copy, or null. */
function modelProblem(assets, url, copy, packing) {
  if (!existsSync(join(assets, url))) return `${url} is not there`;
  if (!copy) return `${url} has no optimized copy: run npm run optimize`;
  if (modelFile(assets, url, copy).stale) return `${url} changed after its optimized copy was made: run npm run optimize`;
  if (copy.pictures !== packing) return `${url} has an optimized copy packed the old way: run npm run optimize`;
  return null;
}

/** Models a build script registered that the sim's list does not have, such as a station whose export failed. */
function notListed(assets, readJson) {
  const listed = new Set(readJson('sf/models.json').models.map((entry) => entry.url));
  const registered = readdirSync(join(assets, 'sf/models.d')).filter((name) => name.endsWith('.json')).map((name) => readJson(`sf/models.d/${name}`).url);
  return registered.filter((url) => !listed.has(url)).map((url) => `${url} is in sf/models.d but not in sf/models.json: run pipeline/build_models_index.py`);
}

/** What is wrong with a file about to be copied, or null. */
function fileProblem(path, name) {
  const bytes = readFileSync(path);
  if (!bytes.length) return `${name} is empty`;
  return bytes.includes(homedir()) ? `${name} names a folder on this computer` : null;
}

const SHOWN = 20; // a build after many exports can have hundreds of old copies

function stopFor(problems) {
  const found = problems.filter(Boolean);
  if (!found.length) return;
  const more = found.length > SHOWN ? `\n  and ${found.length - SHOWN} more` : '';
  throw new Error(`the site was not built:\n  ${found.slice(0, SHOWN).join('\n  ')}${more}`);
}

/**
 * Everything the site ships besides the page itself. It only reads, and throws with the whole list
 * of what is missing or out of date, so a build stops before it has written anything.
 * @param {string} assets the assets folder
 * @param {{packing: string, isPublic?: boolean, lines?: object[]}} options packing: how the pictures are packed
 *   now (webPictures.mjs PICTURES); isPublic leaves out every sound without an open licence,
 *   where the usual copy leaves out only those for non-commercial use (publishing.mjs)
 * @returns {{copies: {from: string, to: string}[], written: Record<string, object | Uint8Array>, sounds: {shipped: number, all: number}}}
 *   copies: from a path in assets to a path on the site; written: the files made for the site (WRITTEN), JSON unless they are bytes
 */
export function siteFiles(assets, { packing, isPublic = false, lines = LINES }) {
  const readJson = jsonReader(assets);
  const { models, optimized, urls, manifest, clips, plain, centerlines } = gather(readJson, lines, isPublic);
  stopFor([
    ...notListed(assets, readJson),
    ...urls.map((url) => modelProblem(assets, url, optimized[url], packing)),
    ...[...plain, 'sf/lamps.bin'].map((path) => (existsSync(join(assets, path)) ? null : `${path} is not there`)),
    models.some((entry) => entry.kind === 'track') ? null : 'sf/models.json lists no track',
    clips.length ? null : 'audio/manifest.json lists no sound to ship',
  ]);
  const copies = [
    ...urls.map((url) => ({ from: modelFile(assets, url, optimized[url]).from, to: url })),
    ...plain.map((path) => ({ from: path, to: path })),
  ];
  stopFor(copies.map(({ from }) => fileProblem(join(assets, from), from)));
  return {
    copies,
    written: {
      'sf/models.json': { models },
      'optimized.json': siteIndex(assets, optimized, urls),
      'audio/manifest.json': { ...manifest, clips: clips.map(forPlayers), indexes: undefined },
      'sf/lamps.bin': packedLamps(assets),
      'sf/road_traffic.json': packLanes(readJson('sf/road_traffic.json')),
      ...Object.fromEntries(centerlines.map((url) => [url, packPoints(readJson(url))])), // src/packedPoints.js
    },
    sounds: { shipped: clips.length, all: manifest.clips.length },
  };
}

/**
 * The files index.html names that the built site does not have, or names from outside the site's folder.
 * @param {string} page index.html, also where its tags are written inside a line of script (computer-only.mjs)
 * @param {string} folder the built site
 * @param {string} base the site's path on its server, such as /bartsim/
 */
export function brokenLinks(page, folder, base) {
  const links = [...page.matchAll(/(?:href|src)=\\?"(\/[^"\\]*)/g)].map(([, url]) => url.replace(/[?#].*$/, '')); // a version mark (?v=) is not part of the file's name
  return links.filter((url) => !url.startsWith(base) || !existsSync(join(folder, url.slice(base.length))) || !statSync(join(folder, url.slice(base.length))).isFile());
}

/** index.html without its notes: they are for whoever works on it. */
export const withoutNotes = (page) => page.replace(/[ \t]*<!--[^]*?-->\n?/g, '');

/** The list of pages for search engines: the game and the pages about it, with the day they were last built. */
export const sitemap = (built, pages = []) => `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${['', ...pages].map((page) => `  <url><loc>${SITE}${page}</loc><lastmod>${built.toISOString().slice(0, 10)}</lastmod></url>`).join('\n')}
</urlset>
`;
