// What the run tests share: a trip starts at its first platform with the doors open. This closes them, as the
// operator's first move (in automatic the train closes them itself after the dwell), and steps on until the train has
// left the first station. In manual it then stands until the player takes power.
import { closeDoors } from '../src/operation.js';
import { stepRun } from '../src/run.js';

const LONGEST_S = 120;

export function leaveFirst(run, track, dt = 1 / 60) {
  closeDoors(run);
  for (let t = 0; t < LONGEST_S && run.phase !== 'running'; t += dt) stepRun(run, track, dt);
  if (run.phase !== 'running') throw new Error('The train did not leave the first station');
}
