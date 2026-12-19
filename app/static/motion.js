/* Chapter & Quill — motion layer
 * GSAP + ScrollTrigger drive every animation, Lenis provides the smooth scroll, and Lenis is
 * slaved to GSAP's ticker so both share a single requestAnimationFrame loop.
 * React Bits components (see js/reactbits.js): BlurText, LightRays, CountUp, StarBorder.
 * With prefers-reduced-motion: reduce nothing here animates and the page uses native scrolling. */
(() => {
  'use strict';

  const reducedQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  const reduced = reducedQuery.matches;
  // If the user flips the OS setting while the page is open, re-initialise cleanly.
  reducedQuery.addEventListener('change', () => window.location.reload());

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  /* ---- things that never depend on animation ---------------------------------------------- */
  const nav = $('.bookstore-nav');
  let navTick = false;
  const updateNav = () => { if (nav) nav.classList.toggle('is-scrolled', window.scrollY > 8); navTick = false; };
  window.addEventListener('scroll', () => { if (!navTick) { navTick = true; requestAnimationFrame(updateNav); } }, { passive: true });
  updateNav();

  // Add-to-bag buttons handled by store.js (fetch + drawer) keep their own label.
  $$('form[action*="/cart/add/"]:not([data-ajax-add]) button').forEach(button => {
    button.addEventListener('click', () => { button.classList.add('is-adding'); button.textContent = 'Adding…'; });
  });

  const hero = $('.hero');
  const rb = window.ReactBits;
  const finishHero = () => hero && hero.classList.add('is-ready');

  /* ---- reduced motion, or libraries missing: static page ----------------------------------- */
  if (reduced || !window.gsap || !window.ScrollTrigger || !rb) {
    finishHero();
    $$('[data-light-rays]').forEach(el => rb && rb.LightRays(el, lightRaysOptions(el)));   // one still frame
    $$('[data-star-border]').forEach(el => rb && rb.StarBorder(el, starBorderOptions(el)));
    $$('[data-countup], .stat-card strong').forEach(el => rb && rb.CountUp(el));            // final value, no counting
    $$('a[href^="#"]').forEach(link => link.addEventListener('click', event => {
      const target = $(link.getAttribute('href') || '#_');
      if (!target) return;
      event.preventDefault();
      target.scrollIntoView({ behavior: 'auto', block: 'start' });
    }));
    return;
  }

  gsap.registerPlugin(ScrollTrigger);

  /* ---- Lenis ↔ GSAP ticker ------------------------------------------------------------------ */
  let lenis = null;
  if (window.Lenis) {
    lenis = new Lenis({
      duration: 1.15,
      easing: t => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
      touchMultiplier: 1.2
    });
    window.__lenis = lenis;                                 // the reader stops the page while it is open
    lenis.on('scroll', ScrollTrigger.update);             // ScrollTrigger reads Lenis' position
    gsap.ticker.add(time => lenis.raf(time * 1000));      // Lenis runs on GSAP's ticker (seconds → ms)
    gsap.ticker.lagSmoothing(0);                          // no catch-up jumps that would desync Lenis

    $$('a[href^="#"]').forEach(link => link.addEventListener('click', event => {
      const target = $(link.getAttribute('href') || '#_');
      if (!target) return;
      event.preventDefault();
      lenis.scrollTo(target, { offset: -(nav ? nav.offsetHeight : 0) - 12 });
    }));
  }

  /* ---- helpers ------------------------------------------------------------------------------ */
  // Elements in this theme carry CSS transitions on transform; those would fight GSAP's inline
  // transform, so they are suspended while GSAP owns the element and handed back afterwards.
  const take = els => gsap.utils.toArray(els).filter(Boolean).forEach(el => { el.style.transition = 'none'; });
  const release = els => gsap.utils.toArray(els).filter(Boolean).forEach(el => {
    gsap.set(el, { clearProps: 'opacity,transform,visibility' });
    el.style.removeProperty('transition');
  });

  /* ---- hero: entrance sequence -------------------------------------------------------------- */
  if (hero) {
    const eyebrow = $('.eyebrow', hero), lead = $('.lead-copy', hero), cta = $('.btn-wine', hero);
    const note = $('.hero-note', hero), title = $('h1', hero);
    const art = ($('.hero-art', hero)?.closest('[class*="col-"]')) || $('.hero > .col-lg-5', hero);
    const seq = [eyebrow, lead, cta, note].filter(Boolean);

    take([...seq, art]);
    gsap.set(seq, { opacity: 0, y: 14 });
    if (art) gsap.set(art, { opacity: 0, y: 26 });
    const blur = title ? rb.BlurText(title, { delay: 0.11, stepDuration: 0.4, blur: 9, distance: 24, direction: 'top' }) : null;
    finishHero();                                         // CSS pre-hide is replaced by the GSAP state above
    if (title) title.classList.add('rb-ready');

    const tl = gsap.timeline({ defaults: { ease: 'power3.out' }, delay: 0.1, onComplete: () => release([...seq, art]) });
    if (eyebrow) tl.to(eyebrow, { opacity: 1, y: 0, duration: 0.7 }, 0);
    if (blur) tl.add(blur.play(), 0.15);
    if (art) tl.to(art, { opacity: 1, y: 0, duration: 1.1 }, 0.3);
    if (lead) tl.to(lead, { opacity: 1, y: 0, duration: 0.8 }, 0.85);
    if (cta) tl.to(cta, { opacity: 1, y: 0, duration: 0.8 }, 1.05);
    if (note) tl.to(note, { opacity: 1, y: 0, duration: 0.8 }, 1.2);

    // Gentle parallax on the hero art as the page scrolls.
    const artBox = $('.hero-art', hero);
    if (artBox) gsap.to(artBox, { y: 32, ease: 'none', scrollTrigger: { trigger: hero, start: 'top top', end: 'bottom top', scrub: true } });
  }

  /* ---- hero background + primary button + counters ------------------------------------------ */
  $$('[data-light-rays]').forEach(el => rb.LightRays(el, lightRaysOptions(el)));
  $$('[data-star-border]').forEach(el => rb.StarBorder(el, starBorderOptions(el)));
  $$('[data-countup], .stat-card strong').forEach(el => rb.CountUp(el));

  /* ---- scroll reveals ----------------------------------------------------------------------- */
  const REVEAL = [
    '.page-title', '.eyebrow', '.section-head', '.search-bar', '.filter-title', '.category-tile', '.book-card',
    '.detail-cover', '.book-facts', '.stat-card', '.chart-panel', '.order-summary', '.success-panel',
    '.auth-panel', '.tracking-panel', '.tracking-result', '.order-card', '.checkout-choice', '.checkout-form',
    '.policy-copy', '.table-responsive', '.kpi', '.review-card', '.review-summary', '.reviews-head',
    '.admin-hero', '.admin-section', '.ship-meter', '.qv-actions'
  ].join(',');

  // Cards live inside grid columns; animating the column keeps the card's own hover transform intact.
  const targetOf = el => (el.matches('.book-card, .category-tile, .kpi') ? el.closest('[class*="col-"]') || el : el);
  let targets = [...new Set($$(REVEAL).filter(el => !el.closest('.hero')).map(targetOf))];
  targets = targets.filter(el => !targets.some(other => other !== el && other.contains(el)));   // no nested double-reveals

  if (targets.length) {
    take(targets);
    gsap.set(targets, { opacity: 0, y: 28 });
    ScrollTrigger.batch(targets, {
      start: 'top 90%',
      once: true,
      interval: 0.12,
      batchMax: 6,
      onEnter: batch => gsap.to(batch, {
        opacity: 1, y: 0, duration: 0.9, ease: 'power3.out', stagger: 0.09, overwrite: true,
        onComplete: function () { release(this.targets()); }
      })
    });
  }

  window.addEventListener('load', () => ScrollTrigger.refresh());
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => ScrollTrigger.refresh());

  /* ---- option builders (colours come from the site's own CSS variables) --------------------- */
  function cssVar(name, fallback) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
  }
  function lightRaysOptions() {
    return {
      raysOrigin: 'top-center', raysColor: cssVar('--wine', '#6b2938'), lightMode: true,
      raysSpeed: 0.5, lightSpread: 0.7, rayLength: 2.4, rayDensity: 0.9, raySharpness: 0.3,
      glow: 0.35, haze: 0.35, atmosphere: 0, saturation: 1, intensity: 1, opacity: 0.34,
      followMouse: true, mouseInfluence: 0.06, intro: true
    };
  }
  function starBorderOptions() {
    return { color: '#c6a979', glow: 0.5, duration: 5, thickness: 1, radius: 2, trailLength: 0.28, hover: 'lap' };
  }
})();
