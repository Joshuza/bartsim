// The credits screen's full list: every film, photo, recording, dataset and document the sim is
// built from, each as its title, linked to where it comes from, and its author. It reads
// sim/credits.json, which pipeline/build_credits.py writes from the builds' source lists. The licences
// and what was changed in each work are in licences.txt, behind "Licenses and notices" under the list
// (scripts/publishing.mjs). If the file cannot be read, the short credits written in index.html stay.

const CREDITS_URL = new URL('../../credits.json', import.meta.url);

/** A link that opens in a new tab, kept only when it is a web address. */
function link(text, url) {
  const anchor = Object.assign(document.createElement('a'), { textContent: text, target: '_blank', rel: 'noopener' });
  if (/^https?:\/\//.test(String(url))) anchor.href = url;
  return anchor;
}

function element(tag, ...children) {
  const node = document.createElement(tag);
  node.append(...children);
  return node;
}

/** One work as a line: its title and who made it. */
const workLine = ({ title, url, author }) => [link(title, url), ` by ${author}`];

/** Each section's heading (data, films and photos, sounds, typefaces, software), then its blocks of works. */
export function creditElements(credits) {
  return credits.sections.flatMap((section) => [
    element('h3', section.heading),
    ...section.blocks.flatMap((block) => [
      element('p', element('strong', block.heading)),
      element('ul', ...block.works.map((work) => element('li', ...workLine(work)))),
    ]),
  ]);
}

let asked = null;
/** Replace the fallback credits in #credits-list with the full list, when it loads. It is fetched once, or again when it did not come. */
export const showCredits = () => (asked ??= fillCredits());

async function fillCredits() {
  const response = await fetch(CREDITS_URL).catch(() => null);
  const credits = response?.ok ? await response.json().catch(() => null) : null;
  if (!Array.isArray(credits?.sections)) {
    console.warn('sim/credits.json did not load; the credits screen shows the short list');
    asked = null;
    return;
  }
  document.getElementById('credits-list').replaceChildren(...creditElements(credits));
}
