// Write ../assets/licences.txt, the page behind "Licenses and notices" under the credits, for the sim on this
// computer. pipeline/build_credits.py runs it after it writes sim/credits.json. The site gets one of its own, for
// the sounds it ships (build-site.mjs).
//   cd sim && node scripts/licences.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import { licenceTexts } from './publishing.mjs';

const credits = JSON.parse(readFileSync(new URL('../credits.json', import.meta.url), 'utf8'));
writeFileSync(new URL('../../assets/licences.txt', import.meta.url), licenceTexts(credits));
