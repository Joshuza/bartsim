// The two directions of the line picked on the Play screen (tripPicker.js), each with its centerline. The one wanted is
// fetched first, so a trip is ready soon; the other follows, and does not wait long for it. Each is offered as it comes
// in. One that hangs is given up, and one that failed can be tried again; neither is swapped for the other.
// No DOM here, so node tests it (test/lineDirections.test.js).
import { assetUrl } from '../assetUrl.js';
import { loadChained } from '../track.js';

const HEAD_START_MS = 3000;

/** Fetch a JSON file. One that goes silent is given up by the fetch itself (steadyFetch.js), and a slow one is left alone. */
export async function fetchJson(url) {
  const response = await fetch(assetUrl(url));
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response.json();
}

/**
 * @param {{id: string, centerlineUrl: string}[]} directions the line's (ui/routes.js)
 * @param {string} wantedId the one to fetch first
 */
export function createDirections(directions, wantedId, fetchFile = fetchJson, headStartMs = HEAD_START_MS) {
  const loaded = new Map(); // id -> the direction with its centerline as `data`
  const loading = new Map(); // id -> its promise
  const failed = new Set();

  function fetchOne(direction, changed) {
    const { id, centerlineUrl } = direction;
    if (loaded.has(id)) return Promise.resolve(loaded.get(id));
    if (loading.has(id)) return loading.get(id);
    failed.delete(id);
    const coming = loadChained(centerlineUrl, fetchFile).then( // a line that turns round on the way (at SFO) chains on the line it carries on along
      (data) => {
        loading.delete(id);
        loaded.set(id, { ...direction, data });
        changed();
        return loaded.get(id);
      },
      (error) => {
        loading.delete(id);
        failed.add(id);
        console.error(`The direction ${id} did not load`, error);
        changed();
        throw error;
      },
    );
    loading.set(id, coming);
    return coming;
  }

  return {
    /** Those that are in, in the line's order. */
    loaded: () => directions.flatMap(({ id }) => loaded.get(id) ?? []),
    failed: (id) => failed.has(id),
    /**
     * Fetch those that are not in yet.
     * @param {() => void} changed called as each comes in or fails
     * @returns {Promise<object>} the wanted direction, or the first to come on a line that does not have it
     */
    load(changed) {
      const wanted = directions.find(({ id }) => id === wantedId);
      const others = directions.filter((direction) => direction !== wanted);
      const fetchOthers = () => others.map((direction) => {
        const coming = fetchOne(direction, changed);
        coming.catch(() => {}); // told by failed()
        return coming;
      });
      if (!wanted) return Promise.any(fetchOthers());
      const first = fetchOne(wanted, changed);
      if (loaded.has(wantedId)) fetchOthers();
      else Promise.race([first.catch(() => {}), new Promise((resolve) => setTimeout(resolve, headStartMs))]).then(fetchOthers);
      return first;
    },
  };
}
