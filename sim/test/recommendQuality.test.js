// The recommended graphics quality on real machines (src/recommendQuality.js). The chip names are as Chrome, Safari
// and Firefox write them.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { LEVELS } from '../src/qualityLevels.js';
import { recommendQuality } from '../src/recommendQuality.js';

const angle = (maker, chip) => `ANGLE (${maker}, ${chip} Direct3D11 vs_5_0 ps_5_0, D3D11)`;
const apple = (chip) => `ANGLE (Apple, ANGLE Metal Renderer: Apple ${chip}, Unspecified Version)`;
const MACBOOK = { width: 1512, height: 982, ratio: 2, memoryGB: 8, cores: 10 };
const FULL_HD = { width: 1920, height: 1080, ratio: 1, memoryGB: 8, cores: 12 };
const FOUR_K = { width: 2560, height: 1440, ratio: 1.5, memoryGB: 8, cores: 16 };

const MACHINES = [
  ['MacBook Air M1', { ...MACBOOK, width: 1440, height: 900, cores: 8, chip: apple('M1') }, 'balanced'],
  ['MacBook Air M2', { ...MACBOOK, chip: apple('M2') }, 'balanced'],
  ['MacBook Pro M5', { ...MACBOOK, chip: apple('M5') }, 'high'],
  ['MacBook Pro M1 Pro', { ...MACBOOK, chip: apple('M1 Pro') }, 'high'],
  ['MacBook Pro M4 Max', { ...MACBOOK, cores: 16, chip: apple('M4 Max') }, 'best'],
  ['iMac M4 at 4.5K', { ...MACBOOK, width: 2240, height: 1260, chip: apple('M4') }, 'balanced'],
  ['Safari on any Mac', { ...MACBOOK, memoryGB: undefined, chip: 'Apple GPU' }, 'balanced'],
  ['Firefox on any Apple chip', { ...MACBOOK, memoryGB: undefined, chip: 'Apple M1, or similar' }, 'performance'],
  ['Firefox on an NVIDIA card', { ...FULL_HD, memoryGB: undefined, chip: 'ANGLE (NVIDIA, NVIDIA GeForce GTX 980 Direct3D11 vs_5_0 ps_5_0), or similar' }, 'performance'],
  ['MacBook Pro 2019 with Radeon Pro', { ...MACBOOK, chip: 'ANGLE (ATI Technologies Inc., AMD Radeon Pro 5300M OpenGL Engine, OpenGL 4.1)' }, 'balanced'],
  ['MacBook Pro 2017, Intel', { ...MACBOOK, cores: 4, chip: 'ANGLE (Intel Inc., Intel(R) Iris(TM) Plus Graphics 640, OpenGL 4.1)' }, 'performance'],
  ['office laptop, UHD 620', { ...FULL_HD, cores: 8, chip: angle('Intel', 'Intel(R) UHD Graphics 620 (0x00005917)') }, 'performance'],
  ['4 GB Chromebook, UHD 600', { width: 1366, height: 768, ratio: 1, memoryGB: 4, cores: 2, chip: 'ANGLE (Intel, Mesa Intel(R) UHD Graphics 600 (GLK 2), OpenGL ES 3.2)' }, 'performance'], // the low end players have
  ['thin laptop, Iris Xe', { ...FULL_HD, cores: 8, chip: angle('Intel', 'Intel(R) Iris(R) Xe Graphics (0x000046A6)') }, 'balanced'],
  ['Core Ultra laptop, Arc', { ...FULL_HD, chip: angle('Intel', 'Intel(R) Arc(TM) Graphics (0x00007D55)') }, 'balanced'],
  ['desktop, Arc B580', { ...FULL_HD, chip: angle('Intel', 'Intel(R) Arc(TM) B580 Graphics (0x0000E20B)') }, 'high'],
  ['laptop, Ryzen graphics', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon(TM) Graphics (0x0000164C)') }, 'performance'],
  ['laptop, Radeon 780M', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon 780M Graphics (0x000015BF)') }, 'balanced'],
  ['desktop, RX 580', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 580 2048SP (0x00006FDF)') }, 'balanced'],
  ['desktop, RX 6600', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 6600 (0x000073FF)') }, 'high'],
  ['laptop, RX 6800M', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 6800M (0x000073DF)') }, 'high'],
  ['laptop, RX 6850M XT', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 6850M XT (0x000073DF)') }, 'high'],
  ['laptop, RX 7900M', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 7900M (0x0000744C)') }, 'high'],
  ['laptop, RX 7700S', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 7700S (0x00007480)') }, 'high'],
  ['desktop, RX 5500 XT', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 5500 XT (0x00007340)') }, 'balanced'],
  ['desktop, RX 6500 XT', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 6500 XT (0x0000743F)') }, 'balanced'],
  ['desktop, RX 6400', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 6400 (0x0000743F)') }, 'balanced'],
  ['desktop, RX Vega 56', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX Vega 56 (0x0000687F)') }, 'balanced'],
  ['laptop, Ryzen with RX Vega 11', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon(TM) RX Vega 11 Graphics (0x000015DD)') }, 'performance'],
  ['laptop, RTX 3070 Ti', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 3070 Ti Laptop GPU (0x00002420)') }, 'high'],
  ['laptop, RTX 3080 Ti', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 3080 Ti Laptop GPU (0x00002420)') }, 'high'],
  ['laptop, RTX 5070 Ti', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 5070 Ti Laptop GPU (0x00002420)') }, 'high'],
  ['desktop, RX 7800 XT', { ...FULL_HD, chip: angle('AMD', 'AMD Radeon RX 7800 XT (0x0000747E)') }, 'best'],
  ['desktop, GTX 1050 Ti', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce GTX 1050 Ti (0x00001C82)') }, 'balanced'],
  ['desktop, GTX 1660 Super', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce GTX 1660 SUPER (0x000021C4)') }, 'high'],
  ['desktop, RTX 2060', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 2060 (0x00001F08)') }, 'high'],
  ['desktop, RTX 2060 at 4K', { ...FOUR_K, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 2060 (0x00001F08)') }, 'balanced'],
  ['desktop, RTX 3060', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 3060 (0x00002503)') }, 'high'],
  ['desktop, RTX 4070 at 4K', { ...FOUR_K, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 4070 (0x00002786)') }, 'best'],
  ['desktop, RTX 3080', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 3080 (0x00002206)') }, 'best'],
  ['laptop, RTX 4060', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 4060 Laptop GPU (0x000028E0)') }, 'high'],
  ['laptop, MX450', { ...FULL_HD, chip: angle('NVIDIA', 'NVIDIA GeForce MX450 (0x00001F97)') }, 'performance'],
  ['Snapdragon laptop', { ...FULL_HD, chip: angle('Qualcomm', 'Snapdragon(R) X Elite - X1E80100 - Qualcomm(R) Adreno(TM) GPU') }, 'balanced'],
  ['no graphics driver', { ...FULL_HD, chip: 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)' }, 'performance'],
  ['Windows without a driver', { ...FULL_HD, chip: angle('Microsoft', 'Microsoft Basic Render Driver') }, 'performance'],
  ['a strong card with 4 GB of memory', { ...FULL_HD, memoryGB: 4, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 3080 (0x00002206)') }, 'performance'],
  ['a strong card with an old processor', { ...FULL_HD, cores: 4, chip: angle('NVIDIA', 'NVIDIA GeForce RTX 3080 (0x00002206)') }, 'balanced'],
];

for (const [name, machine, level] of MACHINES) {
  test(`${name}: ${LEVELS[level].name}`, () => assert.equal(recommendQuality(machine), level));
}

test('a machine that tells nothing gets the middle level', () => {
  assert.equal(recommendQuality({}), 'balanced');
  assert.equal(recommendQuality({ chip: 'Some GPU 9000', memoryGB: undefined, cores: undefined }), 'balanced');
});

test('the chip is asked of the context the game will draw with, so a laptop with two is judged by the one it uses', async () => {
  const { thisMachine } = await import('../src/recommendQuality.js');
  const asked = [];
  const gl = { RENDERER: 1, getExtension: () => null, getParameter: () => 'the fast one' };
  Object.assign(globalThis, { document: { createElement: () => ({ getContext: (...args) => (asked.push(args), args[0] === 'webgl2' ? gl : null) }) }, window: { screen: {} } });
  try {
    assert.equal(thisMachine().chip, 'the fast one');
    assert.deepEqual(asked[0], ['webgl2', { powerPreference: 'high-performance' }]);
  } finally {
    delete globalThis.document;
    delete globalThis.window;
  }
});

test('a browser that names the chip in RENDERER is not asked for the debug extension, which Firefox warns is going', async () => {
  const { thisMachine } = await import('../src/recommendQuality.js');
  const extensions = [];
  const named = { RENDERER: 1, getExtension: (n) => (extensions.push(n), null), getParameter: () => 'Apple M2, or similar' };
  const masked = { RENDERER: 1, getExtension: (n) => (extensions.push(n), n === 'WEBGL_debug_renderer_info' ? { UNMASKED_RENDERER_WEBGL: 2 } : null), getParameter: (p) => (p === 2 ? 'ANGLE (Apple, Apple M2)' : 'WebKit WebGL') };
  const machineWith = (gl) => {
    Object.assign(globalThis, { document: { createElement: () => ({ getContext: () => gl }) }, window: { screen: {} } });
    try { return thisMachine().chip; } finally { delete globalThis.document; delete globalThis.window; }
  };
  assert.equal(machineWith(named), 'Apple M2, or similar');
  assert.ok(!extensions.includes('WEBGL_debug_renderer_info'));
  assert.equal(machineWith(masked), 'ANGLE (Apple, Apple M2)');
  assert.ok(extensions.includes('WEBGL_debug_renderer_info'));
});
