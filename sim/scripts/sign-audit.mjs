// Audit of the red LED platform signs in every station model: how many boards
// each station hangs, and any two that line up one behind the other from a cab (faces parallel,
// side by side within a board's width, under LINE_UP_M apart along the track), which the real
// stations do not have. Reads the plain .glb files, so it runs in node with no browser.
//
//   node scripts/sign-audit.mjs          prints each station's boards and every pair that lines up
//   test/platformSigns.test.js           fails when any pair lines up
import { readFileSync } from 'node:fs';
import { eachTriangle, readGlb } from './clearance.mjs';
import { LED_MATERIAL, signFaces } from '../src/platformSigns.js';
import { tracksFor } from '../src/platformTracks.js';
import { createTrack, loadChained } from '../src/track.js';

const ASSETS = new URL('../../assets/', import.meta.url);
const LINE_UP_M = 10; // boards this close along the track read as one board hung in front of another

/** Every station model's sign faces: [{ url, name, faces }]. */
export function stationSigns() {
  const index = JSON.parse(readFileSync(new URL('sf/models.json', ASSETS))).models;
  const stations = index.filter((m) => m.kind === 'station' || m.url.includes('/stations/'));
  return stations.map((m) => {
    const p = [];
    eachTriangle(readGlb(new URL(m.url, ASSETS)), (a, b, c, name) => {
      if (LED_MATERIAL.test(name.split(':').pop())) p.push(...a, ...b, ...c);
    });
    return { url: m.url, name: m.name, faces: p.length ? [...signFaces(new Float32Array(p), null)] : [] };
  });
}

/** Pairs of boards that line up one behind the other, as [a, b, metres apart]. */
export function linedUp(faces) {
  const out = [];
  for (let i = 0; i < faces.length; i++) {
    for (let j = i + 1; j < faces.length; j++) {
      const [a, b] = [faces[i], faces[j]];
      if (Math.abs(a.normal[0] * b.normal[0] + a.normal[2] * b.normal[2]) < 0.9) continue;
      const d = [b.centre[0] - a.centre[0], b.centre[2] - a.centre[2]];
      const along = Math.abs(d[0] * a.normal[0] + d[1] * a.normal[2]);
      const side = Math.abs(d[0] * a.right[0] + d[1] * a.right[2]);
      if (along < LINE_UP_M && side < (a.width + b.width) / 2) out.push([a, b, along]);
    }
  }
  return out;
}

const REACH_M = 250; // a board this far from every station centre belongs to none
const SAME_TRACK_M = 2; // the two ways' tracks this close are one track, as platformSigns.js has it

/** The two Red Line tracks, as the game builds them. */
async function redTracks() {
  const read = async (url) => JSON.parse(readFileSync(new URL(`sf${url}`, ASSETS)));
  return Promise.all(['/centerline_red_millbrae.json', '/centerline_red_toward_millbrae.json'].map(async (url) => createTrack(await loadChained(url, read))));
}

/** The arclength of a track's point nearest p, within s0 to s1, in 0.5 m steps. */
function nearestS(track, p, s0, s1) {
  let best = { s: s0, d: Infinity };
  for (let s = s0; s <= s1; s += 0.5) {
    const q = track.at(s);
    const d = Math.hypot(p[0] - q[0], p[2] - q[2]);
    if (d < best.d) best = { s, d };
  }
  return best.s;
}

/** Metres left of track at s, for a point p (x east, z minus north). */
function leftOf(track, s, p) {
  const [a, b, q] = [track.at(s - 1), track.at(s + 1), track.at(s)];
  const n = Math.hypot(b[0] - a[0], b[2] - a[2]);
  return ((p[0] - q[0]) * (b[2] - a[2]) - (p[2] - q[2]) * (b[0] - a[0])) / n;
}

/**
 * Boards that hang over the middle of an island, between the two Red Line tracks, as the game reads them (platformTracks.js
 * tracksFor gives such a board to both). BART hangs none there: at every island one board hangs over each half.
 * @returns {Promise<{name: string, centre: number[], l: number[]}[]>}
 */
export async function middleBoards(signs = stationSigns()) {
  const [north, south] = await redTracks();
  const out = [];
  for (const { name, faces } of signs) {
    for (const face of faces) {
      const st = north.stations.find((x) => { const c = north.at(x.s_center); return Math.hypot(c[0] - face.centre[0], c[2] - face.centre[2]) < REACH_M; });
      const other = st && south.stations.find((x) => x.name === st.name);
      if (!other) continue;
      const s = nearestS(north, face.centre, st.s_platform_start - 60, st.s_platform_end + 60);
      const q = south.at(nearestS(south, face.centre, other.s_platform_start - 60, other.s_platform_end + 60));
      const tracks = [{ id: 'north', l: 0, y: north.at(s)[1] }, { id: 'south', l: leftOf(north, s, q), y: q[1] }];
      if (Math.abs(tracks[1].l) < SAME_TRACK_M && Math.abs(tracks[1].y - tracks[0].y) < SAME_TRACK_M) continue; // both ways on one track (SFO, Millbrae)
      const l = leftOf(north, s, face.centre);
      if (tracksFor(l, face.centre[1], tracks).length > 1) out.push({ name, centre: face.centre, l: [l, tracks[1].l] });
    }
  }
  return out;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  for (const { name, faces } of stationSigns()) {
    const pairs = linedUp(faces);
    console.log(`${(name ?? '').padEnd(36)} ${String(faces.length).padStart(3)} boards${pairs.length ? `, ${pairs.length} pairs lined up` : ''}`);
    for (const [a, , along] of pairs) console.log(`    ${along.toFixed(1)} m apart near (${a.centre.map((v) => v.toFixed(0)).join(', ')})`);
  }
}
