/* Chapter & Quill — motion phase two
   4. The shelf responds: covers as loose proofs on a surface, drifting with the scroll.
   5. Paper transition: pure CSS, see phase-two.css.
   6. Arabic type choreography (word masks that cannot clip joined script) and prices
      that count up inside the exact string money_cur() rendered.
   Everything is skipped under prefers-reduced-motion. */
(() => {
  'use strict';

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const gsapReady = () => !reduced && window.gsap && window.ScrollTrigger;

  /* ---- 4. the shelf ------------------------------------------------------- */
  // A stable pseudo-random angle per title, so a card keeps its place between visits.
  const hash = str => {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  };

  const rows = $$('.row').filter(row => row.querySelectorAll('.book-card').length >= 2);
  rows.forEach((row, rowIndex) => {
    row.classList.add('shelf');
    const columns = Array.from(row.children).filter(col => $('.book-card', col));
    if (columns.length > 6) row.style.setProperty('--tilt-scale', '.72');   // a dense catalogue shelf stays calmer

    columns.forEach((col, i) => {
      const card = $('.book-card', col);
      const cover = $('.cover', card);
      if (!cover) return;

      const seed = hash(($('.bc-title', card)?.textContent || '') + i);
      const tilt = ((seed % 1000) / 1000 - 0.5) * 2.7;          // -1.35deg .. 1.35deg
      const drop = -(2 + ((seed >>> 10) % 8));                   // 2 .. 9 px of lift
      card.style.setProperty('--tilt', tilt.toFixed(2) + 'deg');
      card.style.setProperty('--drop', drop + 'px');

      // the proof sheet is trimmed to the print: its width follows the cover's own
      // ratio, so a portrait jacket is never cropped and never floats in a wide box
      const img = $('img', cover);
      const measure = () => {
        const h = cover.offsetHeight;
        if (!h) return;
        card.style.setProperty('--cover-h', h + 'px');
        if (!img || !img.naturalWidth) return;
        const inner = cover.clientHeight - 20;              // 10px of paper each side
        const w = Math.round(inner * (img.naturalWidth / img.naturalHeight)) + 20;
        if (w > 0) card.style.setProperty('--sheet-w', w + 'px');
      };
      measure();
      if (img) { img.addEventListener('load', measure); if (img.complete) measure(); }
      if (window.ResizeObserver) new ResizeObserver(measure).observe(cover);

      if (!gsapReady()) return;

      // the surface shifts: each card drifts and relaxes at its own rate
      const drift = ((seed >>> 5) % 7) - 3;                      // -3 .. 3 px of settle
      gsap.to(cover, {
        '--drop': (drop + drift) + 'px',
        '--tilt': (tilt * 0.45).toFixed(2) + 'deg',
        ease: 'none',
        scrollTrigger: { trigger: card, start: 'top bottom', end: 'bottom top', scrub: 0.8 }
      });
    });
  });

  /* ---- 6. headings: words rise out of the line ---------------------------- */
  // Splitting on whitespace only. Arabic letters join inside a word, never across a
  // space, so each word still shapes correctly and no letter is ever separated.
  const HEADINGS = [
    '.section-head h2', '.catalog-head .page-title', '.reviews-head h2',
    '.chart-panel h2', 'main .page-title', '.reviews-head h3'
  ].join(',');

  const splitWords = el => {
    if (el.dataset.rvDone) return [];
    if (el.children.length) return [];                 // never rewrite markup that is not plain text
    const parts = el.textContent.split(/(\s+)/).filter(s => s.length);
    if (parts.filter(s => s.trim()).length < 2) return [];
    const words = [];
    el.textContent = '';
    parts.forEach(part => {
      if (!part.trim()) { el.appendChild(document.createTextNode(part)); return; }
      const outer = document.createElement('span');
      outer.className = 'rv-w';
      const inner = document.createElement('span');
      inner.className = 'rv-i';
      inner.textContent = part;
      outer.appendChild(inner);
      el.appendChild(outer);
      words.push(inner);
    });
    el.dataset.rvDone = '1';
    return words;
  };

  $$(HEADINGS).forEach(heading => {
    if (heading.closest('.hero')) return;
    const words = splitWords(heading);
    if (!words.length) return;
    if (!gsapReady()) return;
    gsap.set(words, { yPercent: 118 });
    ScrollTrigger.create({
      trigger: heading, start: 'top 88%', once: true,
      onEnter: () => gsap.to(words, {
        yPercent: 0, duration: .9, ease: 'power3.out', stagger: .045, delay: .1, overwrite: true
      })
    });
  });

  /* ---- 6. prices ---------------------------------------------------------- */
  // The server string is the source of truth: the counter rebuilds it with the same
  // prefix and suffix, so Arabic keeps its currency order (1,450.00 ج.م) and the last
  // frame is the exact text money_cur() produced.
  const fmt = n => n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  $$('[data-price]').forEach(el => {
    const value = parseFloat(el.dataset.price);
    const original = el.textContent.trim();
    const match = original.match(/[\d,]+\.\d{2}/);
    if (!isFinite(value) || !match) return;
    if (!gsapReady()) return;

    const prefix = original.slice(0, match.index);
    const suffix = original.slice(match.index + match[0].length);
    const state = { v: 0 };

    ScrollTrigger.create({
      trigger: el, start: 'top 94%', once: true,
      onEnter: () => gsap.to(state, {
        v: value, duration: 1.05, ease: 'power2.out',
        onUpdate: () => { el.textContent = prefix + fmt(state.v) + suffix; },
        onComplete: () => { el.textContent = original; }
      })
    });
  });

  window.addEventListener('load', () => {
    if (gsapReady()) ScrollTrigger.refresh();
  });

  /* ---- 5. a sheet of paper on every route change -------------------------- */
  // The sheet is a real element, so it is exactly the viewport: it rises over the page
  // being left, hides the swap, and carries on up over the page being arrived at.
  const sheet = document.querySelector('.cq-sweep');
  const sweepOff = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  if (sheet && !sweepOff) {
    if (document.documentElement.hasAttribute('data-sweep')) {
      requestAnimationFrame(() => {
        sheet.classList.add('is-going');
        setTimeout(() => {
          sheet.classList.remove('is-going');
          document.documentElement.removeAttribute('data-sweep');
        }, 320);
      });
    }

    document.addEventListener('click', event => {
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = event.target.closest('a[href]');
      if (!link) return;
      if (link.target && link.target !== '_self') return;
      if (link.hasAttribute('download') || link.dataset.noSweep !== undefined) return;
      const href = link.getAttribute('href') || '';
      if (!href || href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return;
      const url = new URL(link.href, location.href);
      if (url.origin !== location.origin) return;
      if (url.pathname === location.pathname && url.search === location.search) return;
      // a cover that carries into its own book page keeps that gesture instead
      if (link.matches('a[href*="/book/"]') && link.querySelector('img')) return;
      if (link.closest('[data-hero-book]')) return;

      event.preventDefault();
      sheet.classList.remove('is-going');
      sheet.classList.add('is-covering');
      try { sessionStorage.setItem('cqSweep', '1'); } catch (e) {}
      setTimeout(() => { window.location.href = url.href; }, 175);
    }, false);
  }

})();
