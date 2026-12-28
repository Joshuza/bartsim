// The game's heavy files (models, textures, recordings, the menu film) from a second host, so that a busy day does not use up what GitHub Pages
// gives a site in a month, 100 GB. The page itself, its code and its lists always come from the site.
//
// The site keeps a copy of every file, and is asked for it whenever the host is not up to date, does not answer, breaks off or
// sends something else. So the game never depends on the host: with it gone, everything loads as if FILE_HOST were empty.
// scripts/file-host.mjs makes the host's copy and it goes online before the page that uses it.

/** The host's address with a slash at the end. Empty: every file comes from the site. */
export const FILE_HOST = '';

/** Which files the host has, by their path on the site. */
export const HEAVY = /\.(?:glb|bin)$|^textures\/|^audio\/.+\.m4a$|^ui\/reel_\w+\.mp4$/;
/**
 * Where a video element is to look for a film, in this order: a browser goes on to the next address when one fails. Only the
 * built game asks the host, so a new cut can be seen before it is online.
 */
export const filmAddresses = (name, address, host = import.meta.env?.PROD ? FILE_HOST : '') => (host && HEAVY.test(name) ? [`${host}${address.slice(address.indexOf(name))}`, address] : [address]);
/** Those it keeps gzipped, under their name and .gz: half the download, and Cloudflare does not compress these types itself. */
export const ZIPPED = /\.(?:glb|bin)$/;

const ANSWER_WAIT_MS = 1500; // a host that has not said its version by then is left out for this visit
const MOST_FAILURES = 3; // files that did not come from the host before it is left out

/** Whether the one who asked for the file gave it up, such as for another trip. A stall ends it too (steadyFetch.js), and that is the host's fault. */
const givenUp = (signal) => Boolean(signal?.aborted) && signal.reason?.othersMoved === undefined;

/**
 * fetch() that asks the host first for the heavy files.
 * @param {typeof fetch} native the browser's own
 * @param {{host?: string, folder?: string, page?: string}} [where] host: FILE_HOST; folder: the site's folder on its server;
 *   page: the page's address
 * @returns {typeof fetch} goes under makeSteady, which asks again for a file that broke off: then it comes from the site
 */
export function hostFirst(native, { host = FILE_HOST, folder = import.meta.env?.BASE_URL ?? '/', page = globalThis.location?.href } = {}) {
  if (!host || typeof DecompressionStream !== 'function') return native;
  const failed = new Set();

  const versionAt = (address) => native(`${address}version.txt`, { cache: 'no-cache' }).then((response) => (response.ok ? response.text() : null));
  const upToDate = Promise.all([versionAt(folder), versionAt(host)]).then(([site, there]) => Boolean(site) && site === there).catch(() => false);
  const inUse = Promise.race([upToDate, new Promise((resolve) => setTimeout(resolve, ANSWER_WAIT_MS, false))]);

  /** The file's path on the site when the host may be asked for it, else null. */
  function heavyName(input, init) {
    const { origin, pathname } = new URL(input.url ?? input, page);
    const name = pathname.startsWith(folder) ? pathname.slice(folder.length) : '';
    const plainGet = (init.method ?? input.method ?? 'GET') === 'GET' && origin === new URL(page).origin;
    return plainGet && HEAVY.test(name) && !failed.has(name) && failed.size < MOST_FAILURES ? name : null;
  }

  return async function hostFetch(input, init = {}) {
    const name = heavyName(input, init);
    if (!name || !(await inUse)) return native(input, init);
    const signal = init.signal ?? input.signal;
    const note = (error) => {
      if (givenUp(signal)) return;
      failed.add(name);
      console.warn(`${name} did not come from ${host}, so the site is asked for it`, error);
    };
    let body;
    try {
      const response = await native(`${host}${name}${ZIPPED.test(name) ? '.gz' : ''}`, { signal, credentials: 'omit' });
      if (!response.ok) throw new Error(`it answered ${response.status}`);
      body = ZIPPED.test(name) ? response.body.pipeThrough(new DecompressionStream('gzip')) : response.body;
    } catch (error) {
      note(error);
      if (signal?.aborted) throw error;
      return native(input, init);
    }
    const reader = body.getReader();
    const watched = new ReadableStream({
      async pull(out) {
        try {
          const { done, value } = await reader.read();
          if (done) out.close();
          else out.enqueue(value);
        } catch (error) {
          note(error);
          throw error;
        }
      },
      cancel: (reason) => reader.cancel(reason),
    });
    return new Response(watched, { status: 200 });
  };
}
