// The one address the browser checks look at: this folder as it is now, served on port 5181.
//   npx vite --port 5181 --strictPort        (in another terminal, from sim/)
// SIM_URL, or a script's own argument, names another server: a trial copy or a built site, which is taken as it is.
import { readdirSync, readFileSync } from 'node:fs';

const LIVE = 'http://localhost:5181/';
const PLAY_COPY_PORT = '5173'; // npm run dev, for playing. Ours is an older copy, and a check of it once passed for a check of today's game.
const SOURCE = new URL('../src/', import.meta.url);

const sourceFiles = () => readdirSync(SOURCE, { recursive: true }).filter((name) => /^[^.].*\.js$/.test(name) && !name.includes('/.'));

/** Whether a server hands out one source file just as it is here. Vite gives the text itself for ?raw. */
async function same(url, name) {
  const response = await fetch(new URL(`src/${name}?raw`, url));
  const served = (await response.text()).match(/^export default (".*")/s)?.[1];
  return response.ok && served !== undefined && JSON.parse(served) === readFileSync(new URL(name, SOURCE), 'utf8');
}

/** The source files a server hands out otherwise than they are here. */
export async function outdatedFiles(url, names = sourceFiles()) {
  const checked = await Promise.all(names.map(async (name) => ((await same(url, name)) ? null : name)));
  return checked.filter(Boolean);
}

function stop(why) {
  console.error(why);
  process.exit(2);
}

/**
 * The address to open, with a slash at its end. Ends the script when it is the play copy's, or when nothing is named and
 * the server on 5181 is down or does not have the code that is here.
 * @param {string} [named] an address from the command line, before SIM_URL
 */
export async function simAddress(named = process.env.SIM_URL) {
  if (named) {
    if (new URL(named).port === PLAY_COPY_PORT) stop(`Port ${PLAY_COPY_PORT} is the copy for playing. Leave SIM_URL out to check ${LIVE}`);
    return named.replace(/\/?$/, '/');
  }
  let outdated = await outdatedFiles(LIVE).catch((error) => stop(`${LIVE} does not answer (${error.cause?.code ?? error.message}). Start it in sim/: npx vite --port 5181 --strictPort`));
  if (outdated.length) {
    await new Promise((resolve) => setTimeout(resolve, 1000)); // saved a moment ago: the server may not have seen it yet
    outdated = await outdatedFiles(LIVE, outdated);
  }
  if (outdated.length) stop(`${LIVE} does not serve the code in sim/src. Different: ${outdated.slice(0, 5).join(', ')}${outdated.length > 5 ? ` and ${outdated.length - 5} more` : ''}`);
  return LIVE;
}
