// Are a run's announcements all there and in BART's order?
// Used by test/redLine.test.js and scripts/red-line-check.mjs.

const ON_THE_WAY = ['train_next_station', 'train_arriving', 'platform_approaching'];
const AT_THE_STOP = ['train_now_boarding', 'platform_now_boarding', 'train_doors_closing', 'door_chime'];
const AT_THE_END = ['train_last_stop'];
const COUNTED = new Set([...ON_THE_WAY, ...AT_THE_STOP, ...AT_THE_END, 'train_welcome']);

/**
 * @param {{type: string, station: string | null}[]} sounds every sound event of the run, in order (audio/cues.js)
 * @param {string[]} stations the trip's stations in order
 * @param {{closingSaid?: boolean}} [options] closingSaid: false on a train that says nothing before its doors close (trains.js)
 * @returns {string[]} what is wrong, one line for each place it goes wrong
 */
export function orderFaults(sounds, stations, { closingSaid = true } = {}) {
  const said = sounds.filter((e) => COUNTED.has(e.type));
  const faults = [];
  let from = said.findIndex((e) => e.type === 'train_next_station');
  if (!said.slice(0, from).some((e) => e.type === 'train_welcome')) faults.push('no welcome before the first station');
  stations.slice(1).forEach((station, i) => {
    const last = i === stations.length - 2;
    const next = said.findIndex((e, k) => k > from && e.type === 'train_next_station');
    const leg = said.slice(from, next < 0 ? said.length : next);
    from = next < 0 ? said.length : next;
    const types = leg.map((e) => e.type);
    const wanted = [...ON_THE_WAY, ...(last ? AT_THE_END : AT_THE_STOP.filter((type) => closingSaid || type !== 'train_doors_closing'))];
    const named = leg.filter((e) => e.station).every((e) => e.station === station);
    // "Arriving at" and the platform's "now approaching" come from two speakers, in either order.
    const inOrder = types.length === wanted.length && types[0] === wanted[0] && types.slice(3).join() === wanted.slice(3).join() && types.slice(1, 3).sort().join() === wanted.slice(1, 3).sort().join();
    if (!inOrder || !named) faults.push(`${station}: ${leg.map((e) => (e.station && e.station !== station ? `${e.type} (${e.station})` : e.type)).join(', ') || 'nothing'}`);
  });
  return faults;
}
