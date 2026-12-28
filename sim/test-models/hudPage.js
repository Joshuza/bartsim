// Enough of a page for the HUD (src/hud.js) to run in node: every element is there, takes every call and has no layout.
const nothing = () => {};
const drawing = new Proxy({}, { get: (_, name) => () => (name === 'measureText' ? { width: 0 } : drawing), set: () => true });

class Element {
  style = { setProperty: nothing, removeProperty: nothing };
  dataset = {};
  classList = { add: nothing, remove: nothing, toggle: nothing, contains: () => false };
  children = [];
  found = {};
  hidden = false;
  textContent = '';
  offsetWidth = 200;
  offsetHeight = 40;
  clientWidth = 1440;
  clientHeight = 900;
  append(...nodes) { this.children.push(...nodes); }
  prepend(...nodes) { this.children.unshift(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  querySelector(name) { return (this.found[name] ??= new Element()); }
  querySelectorAll() { return []; }
  getAnimations() { return []; }
  get firstElementChild() { return this.children[0] ?? this.querySelector('first'); }
  get lastElementChild() { return this.children.at(-1) ?? this.querySelector('last'); }
  closest() { return null; }
  matches() { return false; }
  getAttribute() { return null; }
  getBoundingClientRect() { return { left: 0, top: 0, right: 200, bottom: 40, width: 200, height: 40 }; }
  getTotalLength() { return 1000; }
  getPointAtLength(x) { return { x, y: 0 }; }
  getContext() { return drawing; }
}
for (const call of ['addEventListener', 'removeEventListener', 'setAttribute', 'removeAttribute', 'toggleAttribute', 'remove', 'before', 'after']) {
  Element.prototype[call] = nothing;
}

const byId = {};
const root = new Element();
root.classList.contains = (name) => name === 'still-ui'; // nothing slides: there is no layout to slide in
globalThis.document = {
  documentElement: root,
  body: new Element(),
  createElement: () => new Element(),
  createElementNS: () => new Element(),
  createTextNode: (text) => ({ textContent: text }),
  getElementById: (id) => (byId[id] ??= new Element()),
  querySelector: (name) => root.querySelector(name),
  querySelectorAll: () => [],
  addEventListener: nothing,
};
Object.assign(globalThis, {
  window: globalThis,
  innerWidth: 1440,
  innerHeight: 900,
  matchMedia: () => ({ matches: false, addEventListener: nothing }),
  getComputedStyle: () => ({ getPropertyValue: () => '', fontSize: '16px' }),
  addEventListener: nothing,
  ResizeObserver: class { observe() {} disconnect() {} },
});
