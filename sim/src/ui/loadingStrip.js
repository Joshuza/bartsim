// The loading bar drawn as the trip: a strip map with a dot for every station from the start to the end of the
// line, as on the maps inside BART's cars. The line fills with its colour as the parts load and a white pill, the
// train, moves along it. The stations stand evenly spaced, so the bar still shows the honest share.
//
// The dots and names light up by themselves as the bar passes them (loading.css reads --share, which loading.js sets).
// namesThatFit is plain arithmetic, so node tests it (test/loadingStrip.test.js).
const NAME_GAP_PX = 20; // the least room between two names

/**
 * Which stations are named: the first and the last always, and between them every one, every second, every third and so
 * on, whichever is the first that leaves room between all the names. The first name starts at the line's start, the last
 * ends at its end, and the others are centred under their dots.
 * @param {number[]} widths each name's width
 * @param {number} room the line's length, in the same pixels
 * @returns {number[]} the places of the stations named
 */
export function namesThatFit(widths, room) {
  const last = widths.length - 1;
  const left = (i) => (i === 0 ? 0 : i === last ? room - widths[i] : (room * i) / last - widths[i] / 2);
  const clear = (a, b) => left(a) + widths[a] + NAME_GAP_PX <= left(b);
  for (let step = 1; step < last; step += 1) {
    const named = [0];
    for (let i = step; i < last && clear(i, last); i += step) named.push(i);
    if (named.length > 1 && named.every((at, k) => k === 0 || clear(named[k - 1], at))) return [...named, last];
  }
  return [0, last];
}

/** Draw the trip's stations on the bar. @param {string[]} names from the start to the end of the line */
export function drawStrip(names) {
  const strip = document.getElementById('loading-stations');
  const stations = names.map((name, i) => {
    const station = document.createElement('span');
    station.style.setProperty('--at', String(i / (names.length - 1)));
    station.append(Object.assign(document.createElement('b'), { textContent: name }));
    return station;
  });
  strip.replaceChildren(...stations);
  const labels = stations.map((station) => station.firstChild);
  new ResizeObserver(() => {
    if (!strip.clientWidth) return; // the screen is not up yet
    const named = new Set(namesThatFit(labels.map((label) => label.offsetWidth), strip.clientWidth));
    labels.forEach((label, i) => label.classList.toggle('unnamed', !named.has(i)));
  }).observe(strip);
}
