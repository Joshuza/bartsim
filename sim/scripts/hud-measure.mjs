// What the HUD's browser checks hold every layout to (hud-layout-check.mjs, ui-screens.mjs): no two
// panels closer than GAP_PX, nothing off the window, and no text wider than the panel it is in.
const PANELS = ['#next', '#route-map', '#track-ahead', '#message', '#cluster', '#doors-panel', '#hud-bar', '#map-corner', '#touch-lever', '#touch-rotate'];
const GAP_PX = 4; // panels must keep at least this far apart
// The "turn your phone" hint is a toast that fades after 7 s (ui/touch.css). It may cross the
// route map or the track-ahead picture while it shows, but never a panel with controls or figures.
const TOAST_MAY_COVER = { 'touch-rotate': ['route-map', 'track-ahead'] };
// Wider than their box on purpose: the gauge's marks, the throttle lever, a long slow place's name under the
// limit, and a long station name in the timetable ends in dots.
const MAY_OVERFLOW = '#gauge-scale, #lever, #command, #timetable-rows .name';

/**
 * The visible panels of the HUD on a Playwright page and what is wrong with them.
 * @returns {Promise<{boxes: object[], problems: string[], scale: string}>}
 */
export function measureHud(page) {
  return page.evaluate(measure, [PANELS, GAP_PX, TOAST_MAY_COVER, MAY_OVERFLOW]);
}

// Runs in the page.
function measure([ids, gap, mayCover, mayOverflow]) {
  const shown = (el) => {
    if (!el || el.closest('[hidden]')) return false;
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') return false;
    return !(el.id === 'message' && !el.textContent.trim());
  };
  const boxes = ids.map((id) => document.querySelector(id)).filter(shown).map((el) => {
    const r = el.getBoundingClientRect();
    return { id: el.id, x0: Math.round(r.left), y0: Math.round(r.top), x1: Math.round(r.right), y1: Math.round(r.bottom) };
  });
  const problems = [];
  for (const [i, a] of boxes.entries()) {
    if (a.x0 < 0 || a.y0 < 0 || a.x1 > innerWidth || a.y1 > innerHeight) problems.push(`${a.id} runs off the window`);
    for (const b of boxes.slice(i + 1)) {
      if (mayCover[a.id]?.includes(b.id) || mayCover[b.id]?.includes(a.id)) continue;
      const apartX = Math.max(a.x0, b.x0) - Math.min(a.x1, b.x1);
      const apartY = Math.max(a.y0, b.y0) - Math.min(a.y1, b.y1);
      if (apartX < gap && apartY < gap) problems.push(`${a.id} and ${b.id} overlap (${-apartX} x ${-apartY} px)`);
    }
  }
  // A touch screen's invisible 44 px pad round each button (ui/hudButtons.css) reaches past a small button on
  // purpose and would count as overflow, so it is set aside while the text is measured.
  const noPads = document.head.appendChild(document.createElement('style'));
  noPads.textContent = ':is(#hud, #hud-bar) button::before { display: none !important; }';
  for (const el of document.querySelectorAll('#hud .hud-panel *, #hud-bar *')) {
    if (el.matches(mayOverflow) || !el.clientWidth || !shown(el)) continue;
    if (el.scrollWidth > el.clientWidth + 1) problems.push(`${el.id || el.className || el.tagName} is ${el.scrollWidth - el.clientWidth} px too wide for its box`);
  }
  noPads.remove();
  return { boxes, problems, scale: getComputedStyle(document.documentElement).getPropertyValue('--hud-scale').trim() };
}
