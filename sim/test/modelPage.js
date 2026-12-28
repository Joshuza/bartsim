// A page for tests that load the real model files in node: the game's own loader (scene.js) reads them from assets/, and
// three.js's own renderer draws them on a graphics card that only counts what it is sent. Import it before the game's code.
import { readFile, stat } from 'node:fs/promises';

const ASSETS = new URL('../../assets', import.meta.url).pathname;
const SITE = 'http://site.invalid';

globalThis.window ??= globalThis;
globalThis.self ??= globalThis;
globalThis.location ??= { search: '', href: `${SITE}/` };
globalThis.ProgressEvent ??= class {};
globalThis.Worker ??= class { postMessage() {} terminate() {} };
globalThis.ImageBitmap ??= class { constructor(width, height) { Object.assign(this, { width, height }); } close() {} };
globalThis.createImageBitmap ??= async () => new ImageBitmap(4, 4); // no picture is decoded
globalThis.requestAnimationFrame ??= (frame) => setImmediate(() => frame(performance.now()));
const element = () => ({ addEventListener() {}, removeEventListener() {}, getContext: () => null, style: {} });
globalThis.document ??= { hidden: false, addEventListener() {}, createElement: element, createElementNS: element };
globalThis.Request = class { constructor(url) { this.url = url; } }; // node's own takes no address without a site
globalThis.fetch = async (asked, options) => {
  const file = ASSETS + decodeURI((asked.url ?? String(asked)).replace(SITE, ''));
  const about = await stat(file).catch(() => null);
  if (!about) return new Response('', { status: 404 });
  const headers = { 'content-length': String(about.size), 'last-modified': about.mtime.toUTCString() };
  return new Response(options?.method === 'HEAD' ? null : await readFile(file), { headers });
};

/** The list of the line's model files. */
export const readModelList = async () => JSON.parse(await readFile(`${ASSETS}/sf/models.json`)).models;

const ANSWERS = {
  getContextAttributes: () => ({}),
  getExtension: () => null,
  getSupportedExtensions: () => [],
  getShaderPrecisionFormat: () => ({ precision: 23, rangeMin: 127, rangeMax: 127 }),
  getParameter: (what) => ({ VERSION: 'WebGL 2.0', SHADING_LANGUAGE_VERSION: 'WebGL GLSL ES 3.00', SCISSOR_BOX: [0, 0, 8, 8], VIEWPORT: [0, 0, 8, 8] })[what] ?? 16,
  getProgramParameter: (_, what) => (/^ACTIVE/.test(what) ? 0 : true),
  getShaderParameter: () => true,
  getProgramInfoLog: () => '',
  getShaderInfoLog: () => '',
  getAttribLocation: () => 0,
  checkFramebufferStatus: () => 'FRAMEBUFFER_COMPLETE',
  isContextLost: () => false,
};

/** A canvas whose graphics card only notes the bytes of each list it is sent. `lose()` takes everything on it away and gives it back empty, as a browser does. */
export function countingCanvas() {
  const sent = []; // bytes of each list, in the order they came
  const listeners = [];
  const context = new Proxy(ANSWERS, {
    get(answers, name) {
      if (answers[name]) return answers[name];
      if (name === 'bufferData') return (_, list) => sent.push(list.byteLength ?? list);
      if (/^create/.test(name)) return () => ({});
      return /^[A-Z][A-Z_\d]*$/.test(name) ? name : () => null;
    },
  });
  const canvas = {
    width: 8, height: 8, style: {},
    getContext: () => context,
    addEventListener: (type, call) => listeners.push({ type, call }),
    removeEventListener() {},
  };
  const tell = (type) => listeners.filter((l) => l.type === type).forEach(({ call }) => call({ type, preventDefault() {} }));
  return { canvas, sent, lose() { tell('webglcontextlost'); tell('webglcontextrestored'); } };
}
