/**
 * A drawing held still while the window is resized (D-496). Redrawing a large SVG at every
 * step of a resize takes longer than a frame, and the browser meanwhile shows the last
 * frame pinned to the window's left edge, so whatever sits right of the drawing (the right
 * column) jitters. While the window resizes, the drawing is held at the screen's size on
 * its own compositor layer and only moved, so its middle stays on the canvas's middle (as
 * a resize keeps it, D-164); once the resize stops it fills the canvas again, at the same
 * zoom and middle, so nothing moves on screen.
 */

/** How long after the last resize step the drawing fills its canvas again (ms). */
export const SETTLE_MS = 200;

/**
 * Where a held drawing goes: its size (the screen's, never smaller than now) and the move
 * that puts its middle on the canvas's middle. Pure.
 * @param {{width: number, height: number}} canvas the canvas's size now
 * @param {{width: number, height: number}} held the size it's held at
 * @returns {{x: number, y: number}}
 */
export function heldOffset(canvas, held) {
  return { x: (canvas.width - held.width) / 2, y: (canvas.height - held.height) / 2 };
}

/**
 * Hold `svg` (laid out filling `canvas`, its positioned parent) at a fixed size while the window resizes.
 * @param {SVGSVGElement} svg @param {HTMLElement} canvas
 */
export function holdDuringResize(svg, canvas) {
  /** @type {{width: number, height: number} | null} */
  let held = null;
  let timer = 0;
  const place = () => {
    if (!held) return;
    const { x, y } = heldOffset({ width: canvas.clientWidth, height: canvas.clientHeight }, held);
    svg.style.transform = `translate(${x}px, ${y}px)`;
  };
  const release = () => {
    held = null;
    for (const p of ["position", "left", "top", "width", "height", "transform", "will-change", "flex"]) svg.style.removeProperty(p);
    canvas.style.removeProperty("overflow");
  };
  // each step moves the held drawing in the same frame, before it's painted
  new ResizeObserver(place).observe(canvas);
  window.addEventListener("resize", () => {
    clearTimeout(timer);
    timer = window.setTimeout(release, SETTLE_MS);
    if (held) return;
    const now = svg.getBoundingClientRect();
    if (!now.width) return; // hidden: nothing to hold
    held = { width: Math.max(now.width, window.screen.availWidth), height: Math.max(now.height, window.screen.availHeight) };
    Object.assign(svg.style, {
      position: "absolute", left: "0", top: "0", flex: "none", willChange: "transform",
      width: `${held.width}px`, height: `${held.height}px`,
    });
    canvas.style.overflow = "clip"; // the held drawing, larger than the canvas, cut at its edges
    place();
  });
}
