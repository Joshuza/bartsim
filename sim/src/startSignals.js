// The signal past the north end of Daly City's platform: red while the train stands there, green once its doors
// begin to close. The film shows it so for the whole stop (15:13 to 16:03). No other
// wayside signal is known to change with our train, so the rest keep the light they are modelled with.
//
// blender/build_wayside_signals.py models the four-lamp head with its bottom lens green and its top lens dark,
// each in a material of its own (signal_green, signal_top_lens). The change only sets those two materials' colours,
// so nothing is compiled or drawn twice.
import { Color, Vector3 } from 'three';

const SIGNAL = 'track_signal_daly_city_north';
const REACH_M = 60; // the train's front stands about 26 m short of it, and 200 m or more from it on the way south
const RED = { color: new Color(0.8, 0.08, 0.06), emissive: new Color(1.0, 0.08, 0.05) }; // signal_red's, as the builder has it

const lookOf = ({ color, emissive, emissiveIntensity }) => ({ color: color.clone(), emissive: emissive.clone(), emissiveIntensity });
const paint = (material, { color, emissive, emissiveIntensity }) => {
  material.color.copy(color);
  material.emissive.copy(emissive);
  material.emissiveIntensity = emissiveIntensity;
};

export function createStartSignals() {
  let signal = null;
  return {
    /** Takes the signal out of a model that has just loaded. A copy loaded again later replaces the first. */
    adopt(root) {
      const head = root.getObjectByName(SIGNAL);
      if (!head) return;
      const lenses = {};
      head.traverse((o) => o.isMesh && [o.material].flat().forEach((m) => (lenses[m.name] = m)));
      const { signal_top_lens: upper, signal_green: lower } = lenses;
      if (!upper || !lower) throw new Error(`${SIGNAL} has no top lens or no green one`);
      const [dark, green] = [upper, lower].map(lookOf);
      signal = { at: head.getWorldPosition(new Vector3()), upper, lower, dark, green, red: { ...RED, emissiveIntensity: green.emissiveIntensity }, isRed: false };
    },
    /** @param {{phase: string}} run @param {number[]} front x, y, z of the front of our train */
    update(run, front) {
      if (!signal) return;
      const isRed = run.phase === 'dwell' && Math.hypot(front[0] - signal.at.x, front[1] - signal.at.y, front[2] - signal.at.z) < REACH_M;
      if (isRed === signal.isRed) return;
      signal.isRed = isRed;
      paint(signal.upper, isRed ? signal.red : signal.dark);
      paint(signal.lower, isRed ? signal.dark : signal.green);
    },
  };
}
