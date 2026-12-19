/* Chapter & Quill — motion phase one
   1. Hero: the cover opens once, after the type has settled.
   2. Route: the clicked cover carries into the book page (view transitions).
   3. Book page: Look inside, a turning spread, mirrored for Arabic.
   Everything is skipped or immediate under prefers-reduced-motion. */
(() => {
  'use strict';
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---- 1. the cover opens ------------------------------------------------- */
  const heroBook = document.querySelector('[data-hero-book]');
  if (heroBook) {
    const open = () => heroBook.classList.add('is-open');
    if (reduced) {
      open();
    } else {
      const go = () => setTimeout(open, 680);
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(go);
      else window.addEventListener('load', go, { once: true });
    }
  }

  /* ---- 2. the cover carries into the book page ---------------------------- */
  const vtSupported = typeof document.startViewTransition === 'function'
    || (window.CSS && CSS.supports && CSS.supports('view-transition-name: none'));

  const clearNames = () => {
    document.querySelectorAll('[style*="view-transition-name"]').forEach(el => {
      el.style.viewTransitionName = '';
    });
  };
  window.addEventListener('pageshow', clearNames);

  if (vtSupported) {
    document.addEventListener('click', event => {
      const link = event.target.closest('a[href*="/book/"]');
      if (!link || event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (link.closest('[data-hero-book]')) return;      // the hero cover is already in 3D motion
      const img = link.querySelector('img');
      if (!img) return;
      clearNames();
      img.style.viewTransitionName = 'cq-cover';
    }, true);
  }

  /* ---- covers keep their own proportions ---------------------------------- */
  document.querySelectorAll('.look-book, [data-reader-book]').forEach(box => {
    const img = box.querySelector('img');
    if (!img) return;
    const apply = () => {
      if (!img.naturalWidth || !img.naturalHeight) return;
      const r = Math.min(0.88, Math.max(0.58, img.naturalWidth / img.naturalHeight));
      box.style.setProperty('--cover-ratio', String(r));
    };
    if (img.complete) apply(); else img.addEventListener('load', apply, { once: true });
  });

  /* ---- 3. Look inside ----------------------------------------------------- */
  const reader = document.querySelector('[data-reader]');
  if (!reader) return;

  const bookEl = reader.querySelector('[data-reader-book]');
  const leaves = Array.from(bookEl.querySelectorAll('[data-leaf]'));
  const total = leaves.length;
  const rtl = document.documentElement.getAttribute('dir') === 'rtl';
  const countEl = reader.querySelector('[data-reader-count]');
  const prevBtn = reader.querySelector('[data-reader-prev]');
  const nextBtn = reader.querySelector('[data-reader-next]');
  const hintEl = reader.querySelector('[data-reader-hint]');
  const closeBtn = reader.querySelector('.reader-x');
  const openBtn = document.querySelector('[data-look-open]');
  const buyBtn = reader.querySelector('[data-reader-buy]');

  let index = 0;              // leaves already turned
  let isOpen = false;
  let lastFocus = null;

  bookEl.style.setProperty('--sign', rtl ? '1' : '-1');

  /* on a phone the spread becomes one page at a time */
  const single = window.matchMedia('(max-width: 700px)').matches;
  const pages = [];
  leaves.forEach((leaf, i) => {
    const front = leaf.querySelector('.rd-face');
    const back = leaf.querySelector('.rd-face--back');
    if (front) pages.push({ leaf, face: front });
    if (back && i < leaves.length - 1) pages.push({ leaf, face: back });   // the end pastedown is not a page
  });
  let page = 0;

  const showPage = dir => {
    const current = pages[page] ? pages[page].leaf : null;
    leaves.forEach(leaf => leaf.classList.toggle('is-current', leaf === current));
    pages.forEach((entry, i) => {
      const on = i === page;
      entry.face.classList.toggle('is-current', on);
      entry.face.classList.remove('is-swap-fwd', 'is-swap-back');
      if (on && dir) {
        void entry.face.offsetWidth;
        entry.face.classList.add(dir > 0 ? 'is-swap-fwd' : 'is-swap-back');
      }
    });
  };

  const paint = (leaf, deg) => {
    leaf.style.setProperty('--a', deg);
    const shade = Math.sin(Math.min(Math.max(deg, 0), 180) * Math.PI / 180);
    leaf.style.setProperty('--shade', (shade * 0.55).toFixed(3));
  };

  const depth = () => {
    leaves.forEach((leaf, i) => {
      const turned = i < index;
      leaf.style.zIndex = String(turned ? i + 1 : total - i + 1);
    });
  };

  const foot = () => {
    if (single) {
      if (countEl) countEl.textContent = `${page + 1} / ${pages.length}`;
      if (prevBtn) prevBtn.disabled = page === 0;
      if (nextBtn) nextBtn.disabled = page === pages.length - 1;
      return;
    }
    if (countEl) countEl.textContent = `${index + 1} / ${total + 1}`;
    if (prevBtn) prevBtn.disabled = index === 0;
    if (nextBtn) nextBtn.disabled = index === total;
    bookEl.classList.toggle('is-closed', index === 0);
  };

  const settle = (leaf, deg) => {
    leaf.classList.add('is-animating');
    requestAnimationFrame(() => paint(leaf, deg));
    setTimeout(() => leaf.classList.remove('is-animating'), 780);
  };

  const commitBook = forward => {
    const leaf = forward ? leaves[index] : leaves[index - 1];
    if (!leaf) return;
    settle(leaf, forward ? 180 : 0);
    index += forward ? 1 : -1;
    depth();
    foot();
    if (hintEl) hintEl.classList.add('is-gone');
  };

  const commitSingle = forward => {
    const next = page + (forward ? 1 : -1);
    if (next < 0 || next >= pages.length) return;
    page = next;
    showPage(forward ? 1 : -1);
    foot();
    if (hintEl) hintEl.classList.add('is-gone');
  };

  const commit = forward => (single ? commitSingle(forward) : commitBook(forward));

  const reset = () => {
    if (single) {
      page = 0;
      showPage(0);
      foot();
      if (hintEl) hintEl.classList.remove('is-gone');
      return;
    }
    index = 0;
    leaves.forEach(leaf => { leaf.classList.remove('is-animating'); paint(leaf, 0); });
    depth();
    foot();
    if (hintEl) hintEl.classList.remove('is-gone');
  };

  const openReader = () => {
    if (isOpen) return;
    reset();
    lastFocus = document.activeElement;
    reader.hidden = false;
    requestAnimationFrame(() => reader.classList.add('is-open'));
    document.documentElement.classList.add('reader-open');
    if (window.__lenis) window.__lenis.stop();
    isOpen = true;
    if (closeBtn) closeBtn.focus({ preventScroll: true });
  };

  const closeReader = () => {
    if (!isOpen) return;
    isOpen = false;
    reader.classList.remove('is-open');
    document.documentElement.classList.remove('reader-open');
    if (window.__lenis) window.__lenis.start();
    const done = () => { reader.hidden = true; };
    if (reduced) done(); else setTimeout(done, 340);
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  };

  if (openBtn) openBtn.addEventListener('click', openReader);
  reader.querySelectorAll('[data-reader-close]').forEach(el => el.addEventListener('click', closeReader));
  if (prevBtn) prevBtn.addEventListener('click', () => commit(false));
  if (nextBtn) nextBtn.addEventListener('click', () => commit(true));

  if (buyBtn) {
    buyBtn.addEventListener('click', () => {
      const real = document.querySelector('.buy-row [data-ajax-add] button, .buy-row form button');
      if (real) real.click();
      setTimeout(closeReader, 720);
    });
  }

  /* drag, click and keys */
  let drag = null;
  let swipe = null;

  bookEl.addEventListener('pointerdown', event => {
    if (!isOpen) return;
    if (single) { swipe = { x: event.clientX, y: event.clientY }; return; }
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    const rect = bookEl.getBoundingClientRect();
    const onRecto = rtl ? event.clientX < rect.left + rect.width / 2 : event.clientX > rect.left + rect.width / 2;
    const forward = onRecto;
    const leaf = forward ? leaves[index] : leaves[index - 1];
    if (!leaf) return;
    drag = { leaf, forward, startX: event.clientX, half: rect.width / 2, moved: 0, p: 0 };
    leaf.classList.remove('is-animating');
    bookEl.classList.add('is-dragging');
    try { bookEl.setPointerCapture(event.pointerId); } catch (_) { /* pointer already gone */ }
  });

  bookEl.addEventListener('pointermove', event => {
    if (!drag) return;
    const dx = event.clientX - drag.startX;
    drag.moved = Math.max(drag.moved, Math.abs(dx));
    const raw = rtl ? dx / drag.half : -dx / drag.half;
    const p = Math.min(Math.max(drag.forward ? raw : -raw, 0), 1);
    drag.p = p;
    paint(drag.leaf, drag.forward ? p * 180 : 180 - p * 180);
  });

  const release = () => {
    if (!drag) return;
    const { leaf, forward, p, moved } = drag;
    drag = null;
    bookEl.classList.remove('is-dragging');
    if (moved < 7 || p > 0.34) commit(forward);
    else settle(leaf, forward ? 0 : 180);
  };
  bookEl.addEventListener('pointerup', event => {
    if (single) {
      if (!swipe) return;
      const dx = event.clientX - swipe.x;
      const dy = event.clientY - swipe.y;
      swipe = null;
      if (Math.abs(dx) > 34 && Math.abs(dx) > Math.abs(dy)) commit(rtl ? dx > 0 : dx < 0);
      return;
    }
    release();
  });
  bookEl.addEventListener('pointercancel', () => { swipe = null; release(); });

  reader.addEventListener('keydown', event => {
    if (!isOpen) return;
    if (event.key === 'Escape') { event.preventDefault(); closeReader(); return; }
    if (event.key === 'ArrowRight') { event.preventDefault(); commit(rtl ? false : true); }
    if (event.key === 'ArrowLeft') { event.preventDefault(); commit(rtl ? true : false); }
  });

  foot();
})();
