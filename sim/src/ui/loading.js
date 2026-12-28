// The loading screen: one progress bar for everything that loads, a line saying what is
// loading now, and a fact about the line that changes every few seconds. Each part of the
// sim that loads (the track, the tunnels, a station, the train, the sounds) is a task;
// loaders report bytes as they arrive, and the bar weighs every part by its size, so the
// percentage is an honest share of the bytes. It never goes backwards, even when a part
// that starts late adds to the total. So it waits at 0% until open(): a part loaded in the menu (the
// game's code) would otherwise be 100% of all it knows before the trip is chosen.
//
//   const loading = createLoading();
//   loading.open();                          // the parts are known: the bar starts counting
//   const task = loading.task('the tunnels');  // shown as "Loading the tunnels"
//   task.progress(loadedBytes, totalBytes);  // from the loader's progress events
//   task.done();                             // or task.fail(error): loading goes on without it
//   await loading.idle();                    // every task so far has finished
//   loading.task('the people', { optional: true });  // not waited for once the line has gone silent (steadyFetch.js)
//   followImages(loading, THREE.DefaultLoadingManager);  // the models' shared textures too
//
// Reads and writes the #loading screen in index.html. loadingShare is plain arithmetic, so
// node tests it (test/ui.test.js).
import { OPTIONAL_STALL_S, stalledS } from '../steadyFetch.js';
import { LINE_FACTS } from './lineFacts.js';
import { chooseAnotherTrip } from './notice.js';

const MB = 1024 * 1024;
const UNKNOWN_SIZE = 0.5 * MB; // weight of a part that never says its size
const FACT_S = 8; // each fact stays this long
const SLOW_S = 30; // nothing on the bar has moved for this long: a reload or another trip is offered, and the loading goes on
const FACT_FADE_MS = 300; // loading.css .loading-fact: the fact fades out over this before the next

/**
 * The share of the bar done so far, 0 to 1. A part with a `share` (a step after the downloads, which has no bytes)
 * takes that much of the bar; the downloads fill the rest, each weighed by its bytes.
 * @param {{loaded: number, total: number, finished: boolean, share?: number}[]} tasks
 */
export function loadingShare(tasks) {
  let loaded = 0;
  let total = 0;
  let shares = 0;
  let sharesDone = 0;
  for (const t of tasks) {
    if (t.share) {
      shares += t.share;
      sharesDone += t.share * (t.finished ? 1 : t.total ? Math.min(t.loaded / t.total, 1) : 0);
      continue;
    }
    const size = t.total || UNKNOWN_SIZE;
    total += size;
    loaded += t.finished ? size : Math.min(t.loaded, size);
  }
  return (total ? (loaded / total) * (1 - shares) : 0) + sharesDone;
}

export function createLoading() {
  const overall = document.getElementById('loading-overall');
  const percent = document.getElementById('loading-percent');
  const now = document.getElementById('loading-now');
  const fact = document.getElementById('loading-fact');
  const status = document.getElementById('loading-said'); // read out: that it loads, what did not come, and Ready, not each part
  const tasks = [];
  let waiting = [];
  let shown = 0;

  // A fact about the line, changing every few seconds while loading goes on.
  let factIndex = Math.floor(Math.random() * LINE_FACTS.length);
  fact.textContent = LINE_FACTS[factIndex];
  const facts = setInterval(() => {
    fact.classList.add('changing');
    setTimeout(() => {
      factIndex = (factIndex + 1) % LINE_FACTS.length;
      fact.textContent = LINE_FACTS[factIndex];
      fact.classList.remove('changing');
    }, FACT_FADE_MS);
  }, FACT_S * 1000);

  const screen = document.getElementById('loading');
  const slow = document.getElementById('loading-slow');
  slow.hidden = true;
  slow.onclick = (event) => {
    if (event.target.closest('[data-reload]')) window.location.reload();
    else if (event.target.closest('[data-choose]')) chooseAnotherTrip(); // a direct link would load the same trip again
  };
  let stillS = 0; // since anything on the bar last moved, while its screen is up
  const moved = () => {
    stillS = 0;
    slow.hidden = true;
  };
  // Once a second, as a line that has gone silent reports nothing.
  const watch = setInterval(() => {
    if (screen.hidden) moved();
    else if ((stillS += 1) >= SLOW_S && slow.hidden) {
      slow.hidden = false;
      say('Loading is taking longer than usual.');
    }
    render();
    settle();
  }, 1000);
  const lineSilent = () => stalledS() >= OPTIONAL_STALL_S;

  let opened = false;
  let closed = false;
  let said = '';
  const missed = []; // the parts that did not load, still said once the loading is over
  function say(words) {
    if (words === said) return;
    said = words;
    status.textContent = words;
  }

  function render() {
    if (opened) shown = Math.max(shown, loadingShare(tasks));
    overall.style.setProperty('--share', String(shown));
    percent.textContent = `${Math.floor(shown * 100)}%`;
    // Name a part still downloading, not one whose bytes are in and only waits to finish (the sounds); the steps
    // after the downloads once they are all in.
    const downloads = tasks.filter((t) => !t.share);
    const busy = downloads.find((t) => !t.finished && !(t.total && t.loaded >= t.total)) ?? downloads.find((t) => !t.finished) ?? tasks.find((t) => !t.finished);
    if (busy && !busy.share && lineSilent() && slow.hidden) now.textContent = 'The connection has stopped. Trying again.';
    else now.textContent = busy ? `Loading ${busy.label}` : opened || closed ? 'Ready' : 'Loading';
    overall.ariaValueNow = String(Math.floor(shown * 100));
    overall.ariaValueText = `${percent.textContent}, ${now.textContent}`;
  }

  function settle() {
    // A trailing part (the textures) has nothing left to wait for once every other part is in:
    // the models it fetches for finish only after their images. Nor does what the drive can do without hold it up
    // on a line that has gone silent; it joins the drive when it comes.
    const open = tasks.filter((t) => !t.finished && !t.share);
    if (open.length && open.every((t) => t.trailing || (t.optional && lineSilent()))) {
      for (const t of open) t.finished = true;
      render();
    }
    if (tasks.some((t) => !t.finished && !t.share)) return;
    for (const resolve of waiting) resolve();
    waiting = [];
  }

  return {
    /**
     * A part that is loading. Returns its progress, done and fail callbacks.
     * A trailing part also finishes by itself once every other part has, an optional one if the line is silent too. A part with a share is a step after the
     * downloads (the first view, the opening move): that much of the bar, its progress counted in steps, and idle()
     * does not wait for it.
     */
    task(label, { trailing = false, optional = false, share = 0 } = {}) {
      if (closed) return NO_TASK; // the scenery further on loads behind the run, off the bar
      const t = { label, loaded: 0, total: 0, finished: false, trailing, optional, share };
      tasks.push(t);
      render();
      const finish = () => {
        if (t.finished) return;
        t.finished = true;
        moved();
        render();
        settle();
      };
      return {
        finished: () => t.finished,
        progress(loaded, total) {
          t.loaded = loaded;
          if (total) t.total = total;
          moved();
          render();
        },
        done: finish,
        fail(error) {
          console.error(`${label} did not load`, error);
          missed.push(`${label[0].toUpperCase()}${label.slice(1)} did not load.`);
          say(missed.at(-1));
          finish();
        },
      };
    },

    /** The parts the trip needs are known, so the bar can start counting. */
    open() {
      opened = true;
      say('Loading');
      render();
    },

    /** The loading is over: the bar stays at Ready and later parts are not shown on it. */
    close() {
      clearInterval(facts);
      clearInterval(watch);
      moved();
      closed = true;
      say(['Ready.', ...missed].join(' ').replace(/^Ready\.$/, 'Ready'));
    },

    /** Resolves once every task started so far has finished, but for the steps after the downloads. */
    idle() {
      return new Promise((resolve) => {
        waiting.push(resolve);
        settle();
      });
    },
  };
}

const NO_TASK = { finished: () => true, progress() {}, done() {}, fail: (error) => console.error(error) };

const IMAGE_URL = /\.(jpe?g|png|webp|avif|ktx2)(\?|$)/i;
// The size of an image the browser does not report, about the average of assets/textures
// (9.5 MB over 67 files). An estimate, used only when Resource Timing has no entry.
const IMAGE_BYTES = 140 * 1024;

/** The bytes an image took to download, from Resource Timing, or IMAGE_BYTES when unknown. */
function imageBytes(url) {
  const name = new URL(url, globalThis.location?.href ?? 'http://localhost/').href;
  const entries = globalThis.performance?.getEntriesByName?.(name) ?? [];
  return entries[entries.length - 1]?.encodedBodySize || IMAGE_BYTES; // the last one, without at(), which older browsers lack
}

/**
 * Count the images the models fetch after their own files (the textures stored once and shared
 * between models, scene.js) on the loading bar. A model's own file reports its bytes as they
 * arrive, but its textures report nothing, and on a slow connection the bar stood still for
 * most of a minute while they loaded. Each image adds its size as it finishes.
 *
 * The total: when the optimized index gives the images' sizes, scene.js names each image as
 * soon as its model is asked for (expect), so the total is known before the first image starts
 * and the part ends once the models are in. Without sizes, the total is estimated from the
 * images finished so far; that estimate grew while images kept starting, and on Slow 4G the
 * bar held at 75% for a minute and a half.
 * @param {ReturnType<typeof createLoading>} loading
 * @param {{itemStart: Function, itemEnd: Function}} manager three's DefaultLoadingManager
 * @param {(url: string) => number} [sizeOf] for the tests
 * @returns {{expect: (name: string, bytes: number) => void}}
 */
export function followImages(loading, manager, sizeOf = imageBytes) {
  globalThis.performance?.setResourceTimingBufferSize?.(2000); // the default 250 entries fill up with the models and sounds
  let task = null;
  let started = 0;
  let finished = 0;
  let bytes = 0;
  const expected = new Map(); // image name -> bytes, from the index
  let expectedBytes = 0;
  const estimate = () => (finished ? (bytes / finished) * started : 0);
  const report = () => task.progress(bytes, expectedBytes ? Math.max(expectedBytes, bytes) : estimate());
  function part() {
    if (task?.finished()) {
      task = null; // a later batch starts a new part
      started = finished = bytes = expectedBytes = 0;
      expected.clear();
    }
    task ??= loading.task('the textures', { trailing: true });
  }
  function start() {
    part();
    started += 1;
    report();
  }
  function end(url) {
    if (!task) return; // it started in the menu, before there was a bar to count it
    finished += 1;
    bytes += sizeOf(url);
    report();
    if (expectedBytes || finished < started) return; // more to come, or it trails the models
    task.done();
  }
  for (const [name, after] of [['itemStart', start], ['itemEnd', end]]) { // three.js ends an image that failed as well
    const original = manager[name].bind(manager);
    manager[name] = (url) => {
      original(url);
      if (IMAGE_URL.test(url)) after(url);
    };
  }
  return {
    expect(name, size) {
      part();
      if (expected.has(name)) return;
      expected.set(name, size);
      expectedBytes += size;
      report();
    },
  };
}
