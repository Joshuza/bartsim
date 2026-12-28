// Downloads that can stop without an error. A browser waits for ever on a connection that is open and silent, and
// so did the loading screen. main.js puts makeSteady() in the place of fetch, which three.js's loaders use too, so that:
// - a file is given up once nothing has arrived for a while, never for taking long: a slow line that moves is left alone;
// - it is asked for again after a pause that grows, and what the game has already read of it is not handed over twice;
// - the second answer must begin with the bytes already read, or the file was replaced meanwhile and the read fails: two
//   versions are never joined. The bytes are compared, as GitHub's servers do not agree on a file's ETag;
// - after the last try it fails with an error that names it, for the game to go on without it or to say so.
// Only the game's own files: other sites, and the pictures inside a model (blob:), go straight to the browser.

/** Nothing has arrived on any download for this long: the one that waits is given up and asked for again. */
export const STALL_S = 15;
/** The same for one file while others still arrive. It may only be waiting its turn, so each try has twice as long as the last. */
const OWN_STALLS_S = [120, 240, 480];
/** What the game can do without is waited for no longer than this once nothing arrives (unlessStalled). */
export const OPTIONAL_STALL_S = 8;
const PAUSES_S = [1, 3]; // before the second and the third try, the last

// The seconds are counted a tick at a time: a computer busy for ten seconds, or asleep, then counts one, not a stall.
const waits = new Set(); // {quietS, controller, ownStallS}: every wait for bytes, and for the next try
let quietS = 0; // since anything arrived on any download
let ticker = null;

function tick() {
  quietS += 1;
  for (const wait of waits) {
    wait.quietS += 1;
    const lineStill = Math.min(quietS, wait.quietS) >= STALL_S;
    if (!lineStill && wait.quietS < wait.ownStallS) continue;
    wait.controller?.abort(Object.assign(new Error('nothing arrived'), { othersMoved: !lineStill }));
  }
}

/** Wait for bytes, or a pause without a controller, with the clock above running. */
async function watched(work, controller = null, ownStallS = Infinity) {
  const wait = { quietS: 0, controller, ownStallS };
  waits.add(wait);
  if (!ticker) {
    quietS = 0;
    ticker = setInterval(tick, 1000);
  }
  try {
    const result = await work;
    if (controller) quietS = 0;
    return result;
  } finally {
    waits.delete(wait);
    if (!waits.size) {
      clearInterval(ticker);
      ticker = null;
    }
  }
}

/** For how many seconds a download has been waited for with nothing arriving on any; 0 when none is under way. */
export const stalledS = () => (waits.size ? quietS : 0);

/**
 * Something the game can do without: its result, or null once the line has stood still for OPTIONAL_STALL_S. Work on what
 * has arrived is waited for, however slow the computer.
 * @template T
 * @param {Promise<T>} work
 * @returns {Promise<T | null>}
 */
export function unlessStalled(work) {
  return new Promise((resolve, reject) => {
    let waitedS = 0;
    const timer = setInterval(() => {
      waitedS += 1;
      if (Math.min(waitedS, stalledS()) >= OPTIONAL_STALL_S) resolve(null);
    }, 1000);
    const over = (settle) => (value) => {
      clearInterval(timer);
      settle(value);
    };
    work.then(over(resolve), over(reject));
  });
}

/** The bytes handed over so far, to hold a second answer against. Known limit: a second copy in memory until the file is in; a hash would do if that matters. */
function createRead() {
  const chunks = [];
  let chunk = 0; // where the second answer has come to: this chunk, this byte of it
  let at = 0;
  return {
    /** New bytes, handed over now. */
    add(value) {
      chunks.push(value);
      [chunk, at] = [chunks.length, 0];
    },
    rewind: () => void (chunk = at = 0),
    clear: () => void (chunks.length = 0),
    /** Whether the bytes already read have all come again. */
    get caughtUp() {
      return chunk === chunks.length;
    },
    /** Pass over what was read before: the new bytes in `value`, or null if the two answers differ. */
    fresh(value) {
      let i = 0;
      while (i < value.length && chunk < chunks.length) {
        if (value[i] !== chunks[chunk][at]) return null;
        i += 1;
        at += 1;
        if (at >= chunks[chunk].length) [chunk, at] = [chunk + 1, 0];
      }
      return value.subarray(i);
    },
  };
}

/** Whether a request reads one of the game's own files. */
function isOwnFile(url, method) {
  const here = globalThis.location?.href ?? 'http://localhost/';
  const { protocol, origin } = new URL(url, here);
  return (method === 'GET' || method === 'HEAD') && protocol.startsWith('http') && origin === new URL(here).origin;
}

/**
 * fetch() that gives up a silent connection and asks again.
 * @param {typeof fetch} native the browser's own
 * @returns {typeof fetch}
 */
export function makeSteady(native) {
  return async function steadyFetch(input, init = {}) {
    const request = typeof input === 'object' && 'url' in input ? input : null; // three.js passes a Request
    const url = request?.url ?? String(input);
    const method = init.method ?? request?.method ?? 'GET';
    if (!isOwnFile(url, method)) return native(input, init);
    const asker = init.signal ?? request?.signal;
    let failures = 0;
    let ownStalls = 0; // silent while others moved
    let controller;
    const next = (work) => watched(work, controller, OWN_STALLS_S[ownStalls]);
    const stop = () => controller?.abort(asker.reason);
    asker?.addEventListener('abort', stop);
    const letGo = () => asker?.removeEventListener('abort', stop);

    /** After a failed try: wait before the next, or give up. */
    async function rest(error) {
      if (error.othersMoved) ownStalls += 1;
      if (!asker?.aborted && error.othersMoved && ownStalls < OWN_STALLS_S.length) return;
      if (asker?.aborted || error.othersMoved || failures === PAUSES_S.length) {
        letGo();
        throw asker?.aborted ? asker.reason : new Error(`${url} did not load: ${error.message}`, { cause: error });
      }
      await watched(new Promise((resolve) => setTimeout(resolve, PAUSES_S[failures] * 1000)));
      failures += 1;
    }
    async function connect() {
      for (;;) {
        asker?.throwIfAborted?.();
        controller = new AbortController();
        const { signal } = controller;
        try {
          const response = await next(native(input, { ...init, signal }));
          if (response.status < 500 || failures === PAUSES_S.length) return response;
          throw new Error(`the server answered ${response.status}`);
        } catch (error) {
          await rest(signal.aborted ? signal.reason : error);
        }
      }
    }

    const first = await connect();
    if (!first.ok || !first.body || method === 'HEAD') {
      letGo();
      return first;
    }
    let reader = first.body.getReader();
    const read = createRead();
    /** The same file from its start again. Known limit: a Range request would save the bytes read before, if drops on large files matter. */
    async function reopen() {
      const again = await connect();
      if (!again.ok || !again.body) throw changed();
      reader = again.body.getReader();
      read.rewind();
    }
    function changed() {
      letGo();
      controller.abort();
      return new Error(`${url} did not load: it changed on the way`);
    }
    const body = new ReadableStream({
      async pull(out) {
        for (;;) {
          const { signal } = controller;
          let part;
          try {
            part = await next(reader.read());
          } catch (error) {
            await rest(signal.aborted ? signal.reason : error);
            await reopen();
            continue;
          }
          if (part.done) {
            if (!read.caughtUp) throw changed();
            letGo();
            read.clear();
            return out.close();
          }
          const fresh = read.caughtUp ? part.value : read.fresh(part.value);
          if (!fresh) throw changed();
          if (!fresh.length) continue;
          read.add(fresh);
          return out.enqueue(fresh);
        }
      },
      cancel(reason) {
        letGo();
        controller.abort(reason);
      },
    });
    return new Response(body, { status: first.status, statusText: first.statusText, headers: first.headers });
  };
}
