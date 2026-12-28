// Small helpers for the page. The writes do nothing when the value is already there: the HUD runs every frame
// over a 3D view, so it may only touch an element when what it shows has changed.

/** A new element with these properties and children. */
export const make = (tag, props, ...children) => {
  const element = Object.assign(document.createElement(tag), props);
  element.append(...children);
  return element;
};

/** Set an element's text. */
export function setText(element, value) {
  if (element.textContent !== value) element.textContent = value;
}

/** Set a data attribute. */
export function setData(element, key, value) {
  if (element.dataset[key] !== value) element.dataset[key] = value;
}

/** Show or hide an element. */
export function setHidden(element, hidden) {
  if (element.hidden !== hidden) element.hidden = hidden;
}

/** When one arrow of a pair has reached its end and switched off, the focus moves to the other, so the keys go on working. */
export function keepFocus(back, on) {
  if (document.activeElement === back && back.disabled) on.focus({ preventScroll: true });
  else if (document.activeElement === on && on.disabled) back.focus({ preventScroll: true });
}

const written = new WeakMap(); // element -> the values last written to its CSS variables

/** Set a CSS variable on an element. The last value is kept here, because reading it back costs a style lookup. */
export function setVar(element, name, value) {
  let values = written.get(element);
  if (!values) written.set(element, (values = {}));
  if (values[name] === value) return;
  values[name] = value;
  element.style.setProperty(name, value);
}

/** Resolves once the menu's own files (style, type, picture) are in, so nothing else competes with them. */
export const pageLoaded = () =>
  document.readyState === 'complete' ? Promise.resolve() : new Promise((resolve) => window.addEventListener('load', resolve, { once: true }));
