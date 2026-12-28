// The download of the whole Red Line at each graphics quality, for LEVELS lineMB in src/qualityLevels.js: the models,
// the pictures they share and the sounds, as the published site sends them (it gzips the models). Reads assets/ only.
//   cd sim && node scripts/quality-sizes.mjs [megabytes the first visit has loaded already, for lineMB]
// startMB is counted in the browser, from a first visit through the menu to the cab.
import { readFileSync, statSync } from 'node:fs';
import { LEVELS } from '../src/qualityLevels.js';

const ASSETS = new URL('../../assets/', import.meta.url);
const json = (path) => JSON.parse(readFileSync(new URL(path, ASSETS), 'utf8'));
const MB = 1e6;

const { files } = json('optimized.json');
const models = json('sf/models.json').models.filter(({ route }) => !route || route === 'red');
const landmarks = json('landmarks/landmarks.json').landmarks.flatMap(({ near, far }) => [near, far]);
const sounds = json('audio/manifest.json').clips.reduce((sum, { url }) => sum + statSync(new URL(url, ASSETS)).size, 0);

const sentBytes = (url) => files[url]?.gzBytes ?? files[url]?.webBytes ?? statSync(new URL(url, ASSETS)).size;
const pictureBytes = (urls) => [...new Set(urls.flatMap((url) => files[url]?.textures ?? []))].reduce((sum, name) => sum + statSync(new URL(`textures/${name}`, ASSETS)).size, 0);

const already = Number(process.argv[2] ?? 0);
for (const [id, { farTown }] of Object.entries(LEVELS)) {
  const urls = [...new Set([...models.filter(({ part }) => farTown || part !== 'outer').map(({ url }) => url), ...landmarks])];
  const total = (urls.reduce((sum, url) => sum + sentBytes(url), 0) + pictureBytes(urls)) / MB;
  console.log(`${id}: models and pictures ${total.toFixed(1)} MB, every sound ${(sounds / MB).toFixed(1)} MB, left after the first ${already} MB: ${(total - already).toFixed(0)} MB`);
}
