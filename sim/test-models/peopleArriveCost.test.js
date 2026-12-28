// An arrival used to try up to six spots and find a whole way for each in one frame: at Embarcadero at 17:30 that was
// 12 ms in the slowest tenth of the frames, about every 1.4 s, and again every frame while someone stood at the stair
// foot. Now one spot is tried a frame and the search is kept between frames. The ways found are counted here.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

const flow = new URL('../src/peopleFlow.js', import.meta.url).href;
globalThis.waysFound = 0;
const COUNTER = `import * as real from '${flow}'; export * from '${flow}';
export const entryRoute = (...a) => { globalThis.waysFound += 1; return real.entryRoute(...a); };`;
registerHooks({
  resolve: (name, context, next) => (name === './peopleFlow.js' && context.parentURL?.endsWith('/src/people.js')
    ? { url: `data:text/javascript,${encodeURIComponent(COUNTER)}`, shortCircuit: true } : next(name, context)),
});
const { peopleAt } = await import('./peopleStage.js');

test('an arrival finds at most one way a frame for each side of the platform', async () => {
  const { frame } = await peopleAt('Embarcadero', 'south', '17:30');
  const FPS = 30;
  let most = 0;
  let all = 0;
  for (let i = 0; i <= 60 * FPS; i++) {
    const before = globalThis.waysFound;
    frame(i / FPS);
    most = Math.max(most, globalThis.waysFound - before);
    all += globalThis.waysFound - before;
  }
  assert.ok(all > 0, 'riders arrived');
  assert.ok(most <= 2, `${most} ways found in one frame`);
});
