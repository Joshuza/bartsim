// Which graphics quality to recommend for this computer, from what the browser tells: the graphics
// chip's name, the screen, the memory and the processor. Browsers hide or round some of it, so a chip that is
// not clearly known gets the middle level. test/recommendQuality.test.js has a table of real machines.
import { LEVELS } from './qualityLevels.js';

const ORDER = Object.keys(LEVELS).filter((id) => id !== 'phone'); // lightest first; Phone is for phones alone
const [LIGHT, MIDDLE, HIGH, BEST] = ORDER;

// What drawing at High takes: an M5 took about 8.3 ms a frame outdoors on a 14 inch MacBook Pro (renderQuality.js), so
// half of a 60 Hz frame. The chips below are placed against it by their makers' figures, and not measured here.
// The first match counts.
const CHIPS = [
  [/swiftshader|llvmpipe|softpipe|basic render|software/i, LIGHT], // no graphics chip at all
  // Firefox rounds the name to a class ("Apple M1, or similar"), so it says little. Its WebGL also takes about twice
  // Safari's time to hand over each frame's drawing on the same Mac, so it starts one level lower.
  [/or similar/i, LIGHT],
  [/apple m\d+ (max|ultra)/i, BEST],
  [/apple m\d+ pro/i, HIGH],
  [/apple m[12]\b/i, MIDDLE],
  [/apple m\d/i, HIGH],
  [/rtx (pro )?[2-9]0[0-9]0 ?(ti )?(ada|laptop|mobile|max-q)/i, HIGH], // a laptop's card runs well under its desktop namesake
  [/rtx (3[89]0|30[7-9]|40[6-9]|50[6-9])\d*/i, BEST],
  [/rtx/i, HIGH],
  [/gtx 1(0[78]0|6[56]0)/i, HIGH],
  [/gtx (1\d|9[6-9])\d*/i, MIDDLE],
  [/geforce (mx|gt |gtx [4-8])|quadro/i, LIGHT],
  [/radeon (rx )?(6[89]|7[789]|90)\d\d[ms]\b/i, HIGH], // a laptop's card, as above
  [/radeon (rx )?(6[89]|7[789]|90)\d\d\b/i, BEST],
  [/radeon (rx )?(5[67]|6[67]|76)\d\d/i, HIGH],
  [/radeon (rx )?(5[0-6]|6[0-5]|7[0-5])\d\d|radeon rx vega (56|64)/i, MIDDLE],
  [/radeon (rx )?[45]\d\d\b|radeon (6[68]|7[68]|8[0-9])0m|radeon pro/i, MIDDLE],
  [/radeon/i, LIGHT], // a processor's own, without a number
  [/arc.*\b[ab][57]\d\d\b/i, HIGH],
  [/iris.*xe|arc/i, MIDDLE],
  [/intel/i, LIGHT], // HD, UHD and Iris Plus Graphics
];

const LARGE_SCREEN_PX = 6.5e6; // more than a 14 inch MacBook Pro's 5.9 million: 4K and up
const LITTLE_MEMORY_GB = 4;
const FEW_CORES = 4;

/**
 * @param {{chip?: string, width?: number, height?: number, ratio?: number, memoryGB?: number, cores?: number}} machine
 *   chip: WebGL's name for the graphics chip; width, height: the screen in CSS pixels; ratio: its pixels for each of those;
 *   memoryGB and cores where the browser tells them. Anything may be missing.
 * @returns {string} a LEVELS id
 */
export function recommendQuality({ chip = '', width = 0, height = 0, ratio = 1, memoryGB = Infinity, cores = Infinity }) {
  const known = CHIPS.find(([name]) => name.test(chip.replace(/\((r|tm)\)/gi, '')))?.[1] ?? MIDDLE;
  let at = ORDER.indexOf(known);
  // Only Best and High draw all of a large screen. A chip at Best's level has the room for it.
  if (known === HIGH && width * height * ratio ** 2 > LARGE_SCREEN_PX) at -= 1;
  if (cores <= FEW_CORES) at = Math.min(at, ORDER.indexOf(MIDDLE));
  if (memoryGB <= LITTLE_MEMORY_GB) at = 0;
  return ORDER[at];
}

const MASKED_RENDERER = /^WebKit WebGL$/i; // what Chrome and Safari put in RENDERER instead of the chip

/** What the browser tells about this computer. */
export function thisMachine() {
  let chip = '';
  try {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl2', { powerPreference: 'high-performance' }) ?? canvas.getContext('webgl'); // asked as the game asks (scene.js): a laptop with two chips answers for the one it will use
    // Firefox names the chip in RENDERER and warns that the debug extension is going (Mozilla bug 1722782);
    // Chrome and Safari answer RENDERER with a generic 'WebKit WebGL', so only then is the extension asked.
    const named = gl ? String(gl.getParameter(gl.RENDERER) ?? '') : '';
    const info = named && !MASKED_RENDERER.test(named) ? null : gl?.getExtension('WEBGL_debug_renderer_info');
    chip = (info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : named) || '';
    gl?.getExtension('WEBGL_lose_context')?.loseContext(); // the game makes its own
  } catch (error) {
    console.warn('The graphics chip could not be read, so the middle quality is recommended', error);
  }
  const { deviceMemory, hardwareConcurrency } = navigator;
  return { chip, width: window.screen.width, height: window.screen.height, ratio: window.devicePixelRatio, memoryGB: deviceMemory, cores: hardwareConcurrency };
}
