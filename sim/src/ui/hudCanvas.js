// Small helpers shared by the HUD's two 2D canvases, the route map (ui/minimap.js) and the
// track-ahead view (ui/trackAhead.js): the design tokens as canvas colours, a polyline
// stroke, and keeping a canvas sharp at the screen's pixel density inside the zoomed HUD.

/** The colours and typeface from the design tokens in base.css, so the canvases match the HUD. */
export function tokens() {
  const css = getComputedStyle(document.documentElement);
  const read = (name) => css.getPropertyValue(name).trim();
  return {
    ink: read('--ink'),
    ink2: read('--ink-2'),
    ink3: read('--ink-3'),
    rule: read('--rule'),
    panel: read('--panel-solid'),
    platform: read('--platform'),
    you: read('--you'),
    alarm: read('--alarm'),
    font: read('--font-condensed'), // the maps are set in the condensed cut, like BART's (DESIGN.md)
    lines: {
      red: read('--line-red'),
      orange: read('--line-orange'),
      yellow: read('--line-yellow'),
      blue: read('--line-blue'),
      green: read('--line-green'),
    },
  };
}

/** Stroke a polyline of [x, y] points. */
export function stroke(ctx, points, width, colour, cap = 'round') {
  if (points.length < 2) return;
  ctx.beginPath();
  ctx.moveTo(points[0][0], points[0][1]);
  for (let i = 1; i < points.length; i++) ctx.lineTo(points[i][0], points[i][1]);
  ctx.lineWidth = width;
  ctx.strokeStyle = colour;
  ctx.lineCap = cap;
  ctx.lineJoin = 'round';
  ctx.stroke();
}

/**
 * A canvas that keeps its backing store matched to its box on screen. fit() resizes it when
 * the window or the HUD size changes and returns { width, height } in the box's own CSS
 * pixels, with the context scaled so drawing is in those pixels.
 */
export function sharpCanvas(canvas) {
  const ctx = canvas.getContext('2d');
  let size = { width: 0, height: 0, ratio: 0 };
  // The box is read off the page only after it changed. Read at each drawing it made the browser lay the page out again in
  // the middle of a frame, 38 to 66 ms at times. The observer also tells when the canvas is not drawn at all.
  let changed = true;
  let shown = true;
  const observer = new ResizeObserver(([entry]) => {
    changed = true;
    shown = entry.contentRect.width > 0 && entry.contentRect.height > 0;
  });
  try {
    observer.observe(canvas, { box: 'device-pixel-content-box' }); // that box changes with the HUD's zoom and the screen's pixels too
  } catch {
    // Safari has no such box and throws (bugs.webkit.org/219005): the plain one misses the zoom, so the box is read once a second as well.
    observer.observe(canvas);
    setInterval(() => (changed = true), 1000);
  }
  return {
    ctx,
    /** Whether the canvas has a box on screen: false while it or the HUD is hidden (display: none). */
    shown: () => shown,
    fit() {
      if (!changed) {
        ctx.setTransform(size.ratio, 0, 0, size.ratio, 0, 0);
        ctx.clearRect(0, 0, size.width, size.height);
        return size;
      }
      changed = false;
      const box = canvas.getBoundingClientRect(); // on screen, after the HUD's zoom
      const width = canvas.clientWidth; // in the panel's own CSS pixels, before it
      const height = canvas.clientHeight;
      shown = width > 0 && height > 0; // an observer says nothing of a canvas hidden from the start: its first box is 0 x 0
      const ratio = (box.width / (width || 1)) * window.devicePixelRatio;
      if (width !== size.width || height !== size.height || ratio !== size.ratio) {
        size = { width, height, ratio };
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
      }
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, width, height);
      return size;
    },
  };
}
