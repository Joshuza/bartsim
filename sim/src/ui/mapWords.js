// The line map in the HUD's corner in words: the map is a drawing, and a screen reader reads this list, kept
// inside its canvas, in its place. The same stations in the same order (track.js), and nothing that changes as the
// train moves but where it is. No DOM in mapWords, so node tests it (test/mapWords.test.js).
import { shortName } from './mapGeometry.js';

const SIDES = { left: 'platform on the left', right: 'platform on the right', both: 'platforms on both sides' };

/**
 * @param {{name: string, platform_side?: string, reverse?: object}[]} stations the trip's, in order
 * @param {{phase: string, target: number}} run target is the next stop
 * @returns {{here: string, ahead: string[]}}
 */
export function mapWords(stations, { phase, target }) {
  const last = stations[target - 1];
  return {
    here: last ? `${phase === 'running' ? 'Left' : 'At'} ${shortName(last.name)}` : '',
    ahead: stations.slice(target).map((station) =>
      [shortName(station.name), SIDES[station.platform_side], station.reverse && 'the train changes ends here'].filter(Boolean).join(', ')),
  };
}

/** Keeps the list in the map's canvas. Call update every frame: it writes only when the train leaves or reaches a stop. */
export function createMapWords(canvas, stations) {
  const here = document.createElement('p');
  const list = document.createElement('ol');
  canvas.replaceChildren(here, list);
  let written = '';
  return {
    update(run) {
      const key = `${run.phase === 'running'} ${run.target}`;
      if (key === written) return;
      written = key;
      const words = mapWords(stations, run);
      here.textContent = words.here;
      list.replaceChildren(...words.ahead.map((textContent) => Object.assign(document.createElement('li'), { textContent })));
    },
  };
}
