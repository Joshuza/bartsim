// What a hosted copy of the sim may contain and must carry. Used by build-site.mjs.
import { readFileSync } from 'node:fs';
import { OWNERSHIP } from './copyNotice.mjs';

/** The code libraries built into the page; their licence (MIT) asks that its text goes with every copy. */
const LIBRARIES = ['three', 'three-mesh-bvh'];
const OPEN_SANS_LICENCE = 'src/ui/fonts/OFL.txt'; // the typeface asks the same
const RVO2_LICENCE = 'src/peopleOrca.LICENSE.txt'; // RVO2, which peopleOrca.js ports, asks the same (Apache 2.0)

const readSim = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8').trim();

/** The licence texts of everything built into the page. */
function codeLicences() {
  const parts = LIBRARIES.map((name) => [name, readSim(`node_modules/${name}/LICENSE`)]);
  return [...parts, ['Open Sans', readSim(OPEN_SANS_LICENCE)], ['RVO2 Library', readSim(RVO2_LICENCE)]].map(([name, text]) => `${name}\n\n${text}\n`).join('\n\n');
}

const OPEN_LICENCE = /^(CC0|CC BY(-SA)?|Public domain)(?![-\w])/i; // not CC BY-NC or CC BY-ND
const OPEN_TERMS = /^(ODbL|PDDL|OFL|MIT|Apache)(?![-\w])/; // the open licences of data, typefaces and code

const heading = (text) => `${text}\n${'='.repeat(text.length)}\n`;
const nameLines = ({ title, author, url }) => [title, `  by ${author}`, `  ${url}`];

/** One openly licensed work: its licence, what it is used for and what was changed in it. */
const licensedWork = (work, block) => [
  ...nameLines(work),
  `  License: ${work.terms}, ${work.terms_url}`,
  ...(work.uses ? [`  Used for: ${work.uses.join('; ')}`] : []),
  `  Changes: ${(work.changes ?? [block.changes]).join('; ')}`,
].join('\n');

/**
 * licences.txt, the page behind "Licenses and notices" under the credits: each openly licensed work with
 * its licence and what was changed in it, the other works by title, author and source, and the licence texts of
 * the code and the typeface.
 * @param {object} credits sim/credits.json, or the part of it that belongs to this copy (creditsOfShipped)
 */
export function licenceTexts(credits) {
  const works = credits.sections.flatMap(({ blocks }) => blocks.flatMap((block) => block.works.map((work) => ({ work, block }))));
  const isOpen = ({ work: { terms = '' } }) => OPEN_LICENCE.test(terms) || OPEN_TERMS.test(terms);
  return [
    '\uFEFFbartsim: licenses and notices\n', // the mark at its start tells a browser that the file is UTF-8
    `${OWNERSHIP}\n`,
    heading('Works under an open license'),
    ...works.filter(isOpen).map(({ work, block }) => `${licensedWork(work, block)}\n`),
    heading('Other works'),
    ...works.filter((entry) => !isOpen(entry)).map(({ work }) => `${nameLines(work).join('\n')}\n`),
    heading('License texts'),
    codeLicences(),
  ].join('\n');
}

/**
 * Whether a sound may go into the public release: every part of it must be openly licensed, or made
 * by a machine in nobody's voice, or built from plain tones for this project (made_here). Whatever says anything else stays out: the Lucent platform voices,
 * and BART's own announcement files, which came without a licence (docs/credits.md, "Not under an open license").
 * @param {{credit: object, also_credit?: object[]}} clip an entry of assets/audio/manifest.json
 */
export function clearedForPublishing(clip) {
  return [clip.credit, ...(clip.also_credit ?? [])].every((credit) => {
    if (credit?.made_here) return true;
    if (credit?.generated) return !credit.url.includes('text-to-speech');
    return OPEN_LICENCE.test(credit?.license ?? '');
  });
}

const creditsOf = ({ credit, also_credit: others = [] }) => [credit, ...others].map(({ url }) => url);

/**
 * The credits (sim/credits.json) for a copy that ships only some of the sounds: without the works
 * that only the sounds left out were made from. Films and photos stay, since the models were made from them.
 * @param {object} credits
 * @param {object[]} clips every entry of assets/audio/manifest.json
 * @param {{url: string}[]} shipped the entries that are in this copy; forPlayers may have taken their credit off
 */
export function creditsOfShipped(credits, clips, shipped) {
  const here = new Set(shipped.map(({ url }) => url));
  const used = new Set(clips.filter(({ url }) => here.has(url)).flatMap(creditsOf));
  const leftOut = new Set(clips.flatMap(creditsOf).filter((url) => !used.has(url)));
  const trim = (block) => ({ ...block, works: block.works.filter(({ url }) => !leftOut.has(url)) });
  const sections = credits.sections.map((section) => (section.id === 'sounds' ? { ...section, blocks: section.blocks.map(trim) } : section));
  return { ...credits, sections };
}

/** The credits as the site sends them: what the credits screen shows (ui/credits.js) and nothing else. */
export const creditsForScreen = ({ sections }) => ({
  sections: sections.map((section) => ({
    heading: section.heading,
    blocks: section.blocks.map((block) => ({ heading: block.heading, works: block.works.map(({ title, author, url, note }) => ({ title, author, url, note })) })),
  })),
});

/** A sound's entry as the site sends it: without the notes on its source and its check, which the game does not read. */
export const forPlayers = ({ credit, also_credit, speech_check, ...clip }) => clip;
