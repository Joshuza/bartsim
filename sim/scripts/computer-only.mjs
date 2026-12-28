// Keeps phones and tablets from downloading the game. Browsers read ahead in a page and
// fetch every script, stylesheet and picture it names, before the page's own code has run. So
// this takes those tags out of index.html and leaves one line in their place, which writes them
// back in, and only on a computer. The check that tells the two apart is at the top of
// index.html, and it puts the class "phone" on the page. Used by vite.config.js, in
// development and in a build alike.
const FILE_TAGS = /<script\b[^>]*\bsrc=[^>]*><\/script>|<link\b[^>]*\brel="(?:stylesheet|preload|modulepreload)"[^>]*>/g;
const PLACE = '<!-- game files -->';

/** The page with its file tags written by a line of script where PLACE stands. */
export function holdBackFiles(html) {
  if (!html.includes(PLACE)) throw new Error(`index.html has no ${PLACE} in its head for the game's files`);
  const tags = html.match(FILE_TAGS) ?? [];
  // "<\/" so the browser does not take a tag inside the text for the end of this script.
  const text = JSON.stringify(tags.join('')).replaceAll('</', '<\\/');
  const line = `<script>if (!document.documentElement.classList.contains('phone')) document.write(${text})</script>`;
  // A function, so a "$" in a file's name is not read as a replacement pattern.
  return html.replace(FILE_TAGS, '').replace(PLACE, () => line);
}

export const computerOnly = () => ({
  name: 'computer-only',
  transformIndexHtml: { order: 'post', handler: (html, { path }) => (path === '/index.html' ? holdBackFiles(html) : html) }, // not the pages about the game
});
