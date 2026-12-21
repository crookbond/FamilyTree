import { RefObject, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

/**
 * Zoom for a scrolling picture: the mouse wheel (or a trackpad pinch) zooms on the point under
 * the pointer, two fingers pinch-zoom on the point between them, and a mouse drag moves the
 * picture. One finger still scrolls the usual way. The caller multiplies the content's width by
 * `zoom`; the scroll position is corrected after each change so the point stays put.
 *
 *   box:     the scrolling element (overflow: auto), once it exists (keep it in state)
 *   content: the element that grows and shrinks inside it
 */
export function useZoomPan(box: HTMLElement | null, content: RefObject<Element>, min = 0.35, max = 3) {
  const [zoom, setZoom] = useState(1);
  const zoomRef = useRef(1);
  // where the zoom is centred: a screen point and the fraction of the content under it
  const anchor = useRef<{ x: number; y: number; fx: number; fy: number } | null>(null);
  const dragged = useRef(false); // true right after a drag, so it doesn't count as a click

  const zoomAt = useCallback(
    (next: number, x?: number, y?: number) => {
      const b = box;
      const c = content.current;
      const z = Math.min(max, Math.max(min, next));
      if (!b || !c || Math.abs(z - zoomRef.current) < 0.001) return;
      const r = c.getBoundingClientRect();
      const br = b.getBoundingClientRect();
      const px = x ?? br.left + br.width / 2;
      const py = y ?? br.top + br.height / 2;
      anchor.current = { x: px, y: py, fx: (px - r.left) / r.width, fy: (py - r.top) / r.height };
      zoomRef.current = z;
      setZoom(z);
    },
    [box, content, min, max],
  );

  // after the content has its new size, scroll so the anchored point is under the pointer again
  useLayoutEffect(() => {
    const a = anchor.current;
    const b = box;
    const c = content.current;
    if (!a || !b || !c) return;
    anchor.current = null;
    const r = c.getBoundingClientRect();
    b.scrollLeft += r.left + a.fx * r.width - a.x;
    b.scrollTop += r.top + a.fy * r.height - a.y;
  }, [zoom, box, content]);

  useEffect(() => {
    const b = box;
    if (!b) return;

    const onWheel = (e: WheelEvent) => {
      e.preventDefault(); // the wheel zooms here instead of scrolling the page
      const step = e.deltaMode === 1 ? e.deltaY * 33 : e.deltaY; // lines → pixels
      zoomAt(zoomRef.current * Math.exp(-step * (e.ctrlKey ? 0.01 : 0.0015)), e.clientX, e.clientY);
    };

    // two-finger pinch
    let pinch: { dist: number; zoom: number } | null = null;
    const spread = (t: TouchList) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
    const onTouchStart = (e: TouchEvent) => {
      if (e.touches.length === 2) pinch = { dist: spread(e.touches), zoom: zoomRef.current };
    };
    const onTouchMove = (e: TouchEvent) => {
      if (!pinch || e.touches.length !== 2) return;
      e.preventDefault();
      const mx = (e.touches[0].clientX + e.touches[1].clientX) / 2;
      const my = (e.touches[0].clientY + e.touches[1].clientY) / 2;
      zoomAt((pinch.zoom * spread(e.touches)) / pinch.dist, mx, my);
    };
    const onTouchEnd = (e: TouchEvent) => {
      if (e.touches.length < 2) pinch = null;
    };

    // mouse drag moves the picture (touch keeps the browser's own scrolling)
    let drag: { x: number; y: number; left: number; top: number; moved: boolean } | null = null;
    const onDown = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse' || e.button !== 0) return;
      drag = { x: e.clientX, y: e.clientY, left: b.scrollLeft, top: b.scrollTop, moved: false };
      dragged.current = false;
    };
    const onMove = (e: PointerEvent) => {
      if (!drag) return;
      const dx = e.clientX - drag.x;
      const dy = e.clientY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) < 5) return;
      drag.moved = true;
      b.classList.add('is-dragging');
      b.scrollLeft = drag.left - dx;
      b.scrollTop = drag.top - dy;
    };
    const onUp = () => {
      if (drag?.moved) {
        dragged.current = true;
        setTimeout(() => (dragged.current = false), 0); // after the click that ends the drag
      }
      drag = null;
      b.classList.remove('is-dragging');
    };
    // a drag that ends on a card must not open that card
    const onClickCapture = (e: MouseEvent) => {
      if (dragged.current) {
        e.stopPropagation();
        e.preventDefault();
      }
    };

    b.addEventListener('wheel', onWheel, { passive: false });
    b.addEventListener('touchstart', onTouchStart, { passive: true });
    b.addEventListener('touchmove', onTouchMove, { passive: false });
    b.addEventListener('touchend', onTouchEnd);
    b.addEventListener('touchcancel', onTouchEnd);
    b.addEventListener('pointerdown', onDown);
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    b.addEventListener('click', onClickCapture, true);
    return () => {
      b.removeEventListener('wheel', onWheel);
      b.removeEventListener('touchstart', onTouchStart);
      b.removeEventListener('touchmove', onTouchMove);
      b.removeEventListener('touchend', onTouchEnd);
      b.removeEventListener('touchcancel', onTouchEnd);
      b.removeEventListener('pointerdown', onDown);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      b.removeEventListener('click', onClickCapture, true);
    };
  }, [box, zoomAt]);

  return {
    zoom,
    zoomIn: () => zoomAt(zoomRef.current * 1.25),
    zoomOut: () => zoomAt(zoomRef.current / 1.25),
    reset: () => zoomAt(1),
  };
}
