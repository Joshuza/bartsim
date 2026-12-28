// Every name the code uses exists. JavaScript only notices a missing import when it reaches that
// line, in the browser: every other test can pass while the game does not start. This reads each file in src/ and scripts/ with the parser
// Vite brings along, without running any of it, and lists
//   - names that are used but neither declared in the file, imported, nor part of the browser or node;
//   - imports that ask another of our files for something it does not export.
// It does not follow scopes: a name declared anywhere in a file counts for the whole file.
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { parseAst } from 'vite';

// What the browser gives a page that node does not have under the same name.
const BROWSER = [
  'window', 'document', 'location', 'history', 'screen', 'localStorage', 'sessionStorage', 'matchMedia', 'self', 'Worker', 'Image', 'ImageData',
  'requestAnimationFrame', 'cancelAnimationFrame', 'requestIdleCallback', 'getComputedStyle', 'innerWidth', 'innerHeight', 'devicePixelRatio',
  'addEventListener', 'removeEventListener', 'createImageBitmap', 'ImageBitmap', 'OffscreenCanvas', 'Path2D', 'DOMMatrix', 'FontFace', 'Option', 'alert',
  'AudioContext', 'OfflineAudioContext', 'AudioWorkletNode', 'Node', 'Element', 'HTMLElement', 'HTMLInputElement', 'HTMLTextAreaElement', 'HTMLButtonElement', 'HTMLCanvasElement',
  'HTMLImageElement', 'MutationObserver', 'ResizeObserver', 'IntersectionObserver', 'KeyboardEvent', 'PointerEvent', 'MouseEvent', 'TouchEvent', 'MediaRecorder', 'DataTransfer', 'FileReader', 'CSS',
  'bartsim', // ours: window.bartsim, for the console and the checks in scripts/ (game.js)
];
const KNOWN = new Set([...Object.getOwnPropertyNames(globalThis), ...BROWSER, 'arguments', 'undefined']);

/** Visit every node of a parsed file, with the node it sits in and the name of its place there. */
function walk(node, visit, parent = null, key = '') {
  visit(node, parent, key);
  for (const [name, value] of Object.entries(node)) {
    for (const child of Array.isArray(value) ? value : [value]) {
      if (child && typeof child === 'object' && typeof child.type === 'string') walk(child, visit, node, name);
    }
  }
}

/** The names a declaration's left side brings in: `a`, `{ a, b: [c] }`, `a = 1`, `...rest`. */
function namesIn(pattern) {
  if (!pattern) return [];
  if (pattern.type === 'Identifier') return [pattern.name];
  if (pattern.type === 'ObjectPattern') return pattern.properties.flatMap((p) => namesIn(p.type === 'Property' ? p.value : p));
  if (pattern.type === 'ArrayPattern') return pattern.elements.flatMap(namesIn);
  return namesIn(pattern.left ?? pattern.argument);
}

const isLabel = (node, parent, key) =>
  (parent.type === 'MemberExpression' && key === 'property' && !parent.computed) ||
  (['Property', 'PropertyDefinition', 'MethodDefinition'].includes(parent.type) && key === 'key' && !parent.computed && !parent.shorthand) ||
  ['LabeledStatement', 'BreakStatement', 'ContinueStatement', 'MetaProperty'].includes(parent.type) ||
  /^(Import|Export)\w*Specifier$/.test(parent.type);

/** The names a file uses without having them. */
function missingNames(code) {
  const declared = new Set();
  const used = new Set();
  walk(parseAst(code), (node, parent, key) => {
    const own = [];
    if (node.type === 'VariableDeclarator') own.push(node.id);
    if (/Function/.test(node.type)) own.push(node.id, ...node.params);
    if (/^Class/.test(node.type)) own.push(node.id);
    if (node.type === 'CatchClause') own.push(node.param);
    if (/^Import\w*Specifier$/.test(node.type)) own.push(node.local);
    for (const name of own.flatMap(namesIn)) declared.add(name);
    if (node.type === 'Identifier' && parent && !isLabel(node, parent, key)) used.add(node.name);
  });
  return [...used].filter((name) => !declared.has(name) && !KNOWN.has(name));
}

/** The names a file exports, or null when it passes on everything another file has. */
function exportsOf(url) {
  const { body } = parseAst(readFileSync(url, 'utf8'));
  if (body.some((node) => node.type === 'ExportAllDeclaration')) return null;
  return body.flatMap((node) => {
    if (node.type === 'ExportDefaultDeclaration') return ['default'];
    if (node.type !== 'ExportNamedDeclaration') return [];
    const { declaration } = node;
    const names = declaration ? (declaration.declarations ?? [declaration]).flatMap(({ id }) => namesIn(id)) : [];
    return [...names, ...node.specifiers.map(({ exported }) => exported.name ?? exported.value)];
  });
}

/** What a file asks of our other files that is not there. */
function missingImports(code, url) {
  const ours = parseAst(code).body.filter(({ source }) => source && /^\.{1,2}\//.test(source.value) && /\.m?js$/.test(source.value));
  return ours.flatMap(({ source, specifiers = [] }) => {
    const target = new URL(source.value, url);
    if (!existsSync(target)) return [`${source.value}, which does not exist`];
    const has = exportsOf(target);
    const asked = specifiers.map((s) => (s.type === 'ImportDefaultSpecifier' ? 'default' : (s.imported ?? (s.type === 'ExportSpecifier' ? s.local : null))?.name)).filter(Boolean);
    return has ? asked.filter((name) => !has.includes(name)).map((name) => `${name} from ${source.value}`) : [];
  });
}

const ROOT = new URL('../', import.meta.url);
const files = ['src/', 'scripts/'].flatMap((folder) =>
  readdirSync(new URL(folder, ROOT), { recursive: true })
    .filter((name) => /\.m?js$/.test(name) && !/^[._]/.test(name)) // .x and _x are someone's scratch files
    .map((name) => new URL(folder + name, ROOT)));

test('the check sees a missing import, a missing export and nothing else', () => {
  assert.deepEqual(missingNames("import { a } from './a.js'; a(); fillControls(); const { b: c = 1 } = a; c.fill; ({ d: c }); x: for (;;) break x;"), ['fillControls']);
  assert.deepEqual(missingImports("import { createRun, nothing } from './run.js'; export { alsoNothing } from './run.js';", new URL('src/x.js', ROOT)), ['nothing from ./run.js', 'alsoNothing from ./run.js']);
});

test('every file uses only names that exist', () => {
  const faults = files.flatMap((file) => {
    const code = readFileSync(file, 'utf8');
    const path = fileURLToPath(file).slice(fileURLToPath(ROOT).length);
    return [...missingNames(code), ...missingImports(code, file)].map((name) => `${path}: ${name}`);
  });
  assert.ok(files.length > 100, 'the search finds the files');
  assert.deepEqual(faults, []);
});

test('no text the code draws holds an official address; the credits in index.html keep their links', () => {
  const faults = files.flatMap((file) => {
    const found = [];
    walk(parseAst(readFileSync(file, 'utf8')), (node) => {
      const text = node.type === 'Literal' ? node.value : node.type === 'TemplateElement' ? node.value.cooked : null;
      if (typeof text === 'string' && /bart\.gov/i.test(text)) found.push(`${fileURLToPath(file).slice(fileURLToPath(ROOT).length)}: ${text}`);
    });
    return found;
  }).filter((fault) => fault.startsWith('src/'));
  assert.deepEqual(faults, []);
});
