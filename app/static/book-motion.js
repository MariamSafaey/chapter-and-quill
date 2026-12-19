/* Chapter & Quill: book motion
 * 1. Hero covers fan out once, then follow the pointer in 3D.
 * 2. Adding a book sends its cover flying into the bag.
 * Both are skipped under prefers-reduced-motion. */
(() => {
  'use strict';
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ready = () => window.gsap && !reduced;

  const stage = document.querySelector('[data-book-stage]');
  if (stage && ready()) {
    const tilt = stage.querySelector('.book-tilt');
    gsap.fromTo(stage, { '--spread': 0 }, { '--spread': 1, duration: 1.5, delay: 0.5, ease: 'expo.out' });
    const rotY = gsap.quickTo(tilt, 'rotationY', { duration: 0.8, ease: 'power3.out' });
    const rotX = gsap.quickTo(tilt, 'rotationX', { duration: 0.8, ease: 'power3.out' });
    const hero = stage.closest('.hero') || stage;
    hero.addEventListener('pointermove', e => {
      const r = hero.getBoundingClientRect();
      rotY(((e.clientX - r.left) / r.width - 0.5) * 22);
      rotX(-((e.clientY - r.top) / r.height - 0.5) * 12);
    }, { passive: true });
    hero.addEventListener('pointerleave', () => { rotY(0); rotX(0); });
  }

  document.addEventListener('click', e => {
    const btn = e.target.closest('[data-add-to-bag]');
    if (!btn || !ready()) return;
    const img = btn.closest('.book-card, .qv-modal, .detail-layout, main')?.querySelector('img');
    const bag = document.querySelector('.bag-button');
    if (!img || !bag) return;
    const a = img.getBoundingClientRect(), b = bag.getBoundingClientRect();
    const ghost = img.cloneNode();
    ghost.removeAttribute('loading');
    Object.assign(ghost.style, {
      position: 'fixed', left: a.left + 'px', top: a.top + 'px', width: a.width + 'px', height: a.height + 'px',
      objectFit: 'cover', zIndex: 3000, pointerEvents: 'none', borderRadius: '3px',
      boxShadow: '0 22px 44px rgba(35,25,18,.28)'
    });
    document.body.appendChild(ghost);
    gsap.to(ghost, {
      left: b.left + b.width / 2 - 13, top: b.top + b.height / 2 - 19, width: 26, height: 38,
      rotation: 14, opacity: 0.55, duration: 0.8, ease: 'power3.inOut',
      onComplete: () => {
        ghost.remove();
        gsap.fromTo(bag, { scale: 1.14 }, { scale: 1, duration: 0.6, ease: 'elastic.out(1, .45)' });
      }
    });
  }, true);
})();

/* Product page: drag, swipe or use the arrow keys to turn the book; it eases back to its resting angle. */
(() => {
  'use strict';
  const viewer = document.querySelector('[data-book-viewer]');
  if (viewer) {
    const book = viewer.querySelector('.viewer-book');
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const REST = -22;
    let ry = REST, rx = -4, vel = 0, dragging = false, lastX = 0, raf = 0;
    const paint = () => { book.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg)`; };
    const settle = () => {
      cancelAnimationFrame(raf);
      if (reduced) { ry = REST; rx = -4; paint(); return; }
      const step = () => {
        if (dragging) return;
        vel *= 0.94; ry += vel;
        const target = REST + Math.round((ry - REST) / 360) * 360;   // nearest resting face
        ry += (target - ry) * (Math.abs(vel) < 0.4 ? 0.09 : 0.012);
        rx += (-4 - rx) * 0.1;
        paint();
        if (Math.abs(target - ry) > 0.05 || Math.abs(vel) > 0.05) raf = requestAnimationFrame(step);
      };
      raf = requestAnimationFrame(step);
    };
    const moved = () => viewer.classList.add('has-moved');
    viewer.addEventListener('pointerdown', e => { dragging = true; lastX = e.clientX; vel = 0; viewer.setPointerCapture(e.pointerId); viewer.classList.add('is-dragging'); cancelAnimationFrame(raf); });
    viewer.addEventListener('pointermove', e => {
      if (!dragging) return;
      const dx = e.clientX - lastX; lastX = e.clientX;
      vel = dx * 0.6; ry += dx * 0.6; moved(); paint();
    });
    const release = () => { if (!dragging) return; dragging = false; viewer.classList.remove('is-dragging'); settle(); };
    viewer.addEventListener('pointerup', release);
    viewer.addEventListener('pointercancel', release);
    viewer.addEventListener('keydown', e => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault(); vel = e.key === 'ArrowLeft' ? -9 : 9; moved(); settle();
    });
    paint();
  }

  /* Sticky buy bar: appears on small screens once the real Add button has scrolled out of view. */
  const bar = document.querySelector('[data-buy-bar]');
  const mainBtn = document.querySelector('.buy-row [data-ajax-add] button, .buy-row form button');
  if (bar && mainBtn && 'IntersectionObserver' in window) {
    const addBtn = bar.querySelector('[data-buy-bar-add]');
    new IntersectionObserver(([entry]) => {
      const show = !entry.isIntersecting && entry.boundingClientRect.top < 0;
      bar.classList.toggle('is-visible', show);
      bar.setAttribute('aria-hidden', show ? 'false' : 'true');
      addBtn.tabIndex = show ? 0 : -1;
    }, { threshold: 0 }).observe(mainBtn);
    addBtn.addEventListener('click', () => mainBtn.click());   // reuses the page's own add-to-bag handling
  }
})();

/* Reading list: add every book in one request, send each cover to the bag in turn. */
(() => {
  'use strict';
  const btn = document.querySelector('[data-list-add]');
  if (!btn) return;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fly = (img, delay) => {
    const bag = document.querySelector('.bag-button');
    if (!bag || !window.gsap) return;
    const a = img.getBoundingClientRect(), b = bag.getBoundingClientRect();
    if (a.bottom < 0 || a.top > innerHeight) return;
    const g = img.cloneNode();
    Object.assign(g.style, { position: 'fixed', left: a.left + 'px', top: a.top + 'px', width: a.width + 'px', height: a.height + 'px', objectFit: 'cover', zIndex: 3000, pointerEvents: 'none', boxShadow: '0 18px 36px rgba(35,25,18,.25)' });
    document.body.appendChild(g);
    gsap.to(g, { left: b.left + b.width / 2 - 13, top: b.top + b.height / 2 - 19, width: 26, height: 38, opacity: .5, rotation: 12, delay, duration: .75, ease: 'power3.inOut', onComplete: () => g.remove() });
  };
  btn.addEventListener('click', async () => {
    const S = window.CQStore;
    if (!S) return;
    btn.disabled = true;
    const payload = await S.api(`/api/lists/${btn.dataset.listAdd}/add`, { method: 'POST', body: JSON.stringify({}) });
    S.renderCart(payload);
    S.toast(payload.message || 'Added to your bag.');
    if (!reduced) document.querySelectorAll('.list-books .book-card img').forEach((img, i) => fly(img, i * 0.09));
    setTimeout(S.openDrawer, reduced ? 0 : 900);
    btn.disabled = false;
  });
})();
