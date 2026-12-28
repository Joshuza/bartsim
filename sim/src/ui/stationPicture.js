// The picture of a station on the Play screen: one frame of the game for each stop, taken by
// scripts/station-pictures.mjs (assets/ui/stations/<code>.avif). Each is fetched when its station
// is first shown, then its neighbours', so stepping along the line shows the next at once.
import { assetUrl } from '../assetUrl.js';

const FADE_MS = 260; // as --fast in base.css
const PICTURES_VERSION = '1225g'; // raised whenever pictures are taken again, so no browser keeps an old one under its name

/** @param {HTMLElement} frame the element the pictures fill */
export function createStationPicture(frame) {
  const pictures = new Map(); // code -> its <img>, fetched once
  let wanted = null; // {code, neighbours}
  let drawn = null; // the code on its way into the frame, or there

  function load(code) {
    if (!pictures.has(code)) pictures.set(code, Object.assign(new Image(), { src: assetUrl(`/ui/stations/${code}.avif?v=${PICTURES_VERSION}`), alt: '', decoding: 'async' }));
    return pictures.get(code);
  }

  /** Bring the wanted picture in over the one before, once it has loaded. Nothing is fetched before the screen is open. */
  async function draw() {
    if (!wanted || wanted.code === drawn || frame.offsetParent === null) return;
    const { code, neighbours } = wanted;
    drawn = code;
    const picture = load(code);
    try {
      await picture.decode();
    } catch {
      pictures.delete(code); // tried again next time; the station's name is there to read
      if (drawn === code) {
        drawn = null;
        frame.replaceChildren();
      }
      return;
    }
    if (drawn !== code) return; // another station was pointed at meanwhile
    const isFirst = !frame.children.length;
    frame.append(picture);
    const fade = picture.animate([{ opacity: isFirst ? 1 : 0 }, { opacity: 1 }], FADE_MS);
    fade.onfinish = () => drawn === code && frame.replaceChildren(picture);
    neighbours.forEach(load);
  }
  new ResizeObserver(draw).observe(frame); // the screen has opened

  return {
    /** Show a station's picture as soon as it is in; the one before stays until then. */
    show(code, neighbours = []) {
      wanted = { code, neighbours };
      draw();
    },
  };
}
