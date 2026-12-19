/* Chapter & Quill — storefront behaviour
 * Live search, quick view, the bag drawer and review votes. Everything here is
 * progressive: without JavaScript the same pages still work as plain forms. */
(() => {
  'use strict';

  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const money = (value) => Number(value).toLocaleString('en-EG', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  /* Arabic is rendered server-side; these strings keep the browser-built parts in step. */
  const AR = window.__AR || {};
  const T = (text) => AR[text] || text;
  const TP = (text, ...values) => values.reduce((acc, value, index) => acc.replace(`{${index}}`, value), T(text));
  const CUR = window.__CUR || 'EGP';

  const api = (url, options = {}) => fetch(url, {
    credentials: 'same-origin',
    headers: {
      'X-CSRFToken': csrf,
      'X-Requested-With': 'fetch',
      'Accept': 'application/json',
      ...(options.body && !(options.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {}),
    },
    ...options,
  }).then(async (response) => {
    const data = await response.json().catch(() => ({}));
    if (!response.ok && !data.message) data.message = 'Something went wrong. Try again.';
    return data;
  });

  /* ---- toasts ------------------------------------------------------------ */
  const toastStack = $('#toast-stack');
  function toast(message) {
    if (!toastStack || !message) return;
    const el = document.createElement('div');
    el.className = 'toast';
    el.textContent = message;
    toastStack.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .3s ease'; }, 2600);
    setTimeout(() => el.remove(), 3000);
  }

  /* ---- bag drawer -------------------------------------------------------- */
  const drawer = $('#bag-drawer');
  const scrim = $('.drawer-scrim');
  const itemsHost = $('#drawer-items');
  const shipMeter = $('#ship-meter');
  const shipCopy = $('#ship-copy');
  const shipFill = $('#ship-fill');

  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function drawerItem(item) {
    const thumb = item.cover_url
      ? `<img src="${escapeHtml(item.cover_url)}" alt="${escapeHtml(item.title)}">`
      : '<div class="di-thumb"></div>';
    return `
      <div class="drawer-item" data-line="${item.book_id}">
        <a href="${escapeHtml(item.url)}">${thumb}</a>
        <div>
          <a class="di-title" href="${escapeHtml(item.url)}">${escapeHtml(item.title)}</a>
          <span class="di-author">${escapeHtml(item.author)}</span>
          <div class="qty-control">
            <button type="button" data-qty="dec" data-book="${item.book_id}" aria-label="${T('One fewer copy')}">−</button>
            <span data-qty-value>${item.quantity}</span>
            <button type="button" data-qty="inc" data-book="${item.book_id}" aria-label="${T('One more copy')}">+</button>
          </div>
        </div>
        <div style="text-align:right">
          <div class="di-price">${CUR} ${money(item.line_total)}</div>
          <button class="di-remove" type="button" data-remove="${item.book_id}">${T('Remove')}</button>
        </div>
      </div>`;
  }

  function renderCart(payload) {
    if (!payload) return;
    const count = payload.count ?? 0;
    $$('[data-bag-count]').forEach((el) => {
      el.textContent = count;
      el.classList.toggle('is-empty', count === 0);
    });
    if (itemsHost) {
      itemsHost.innerHTML = payload.items.length
        ? payload.items.map(drawerItem).join('')
        : `<div class="drawer-empty">${T('Your book bag is empty.')}<div class="mt-3"><a class="btn btn-outline-wine btn-sm" href="/books">${T('Browse the collection')}</a></div></div>`;
    }
    $$('[data-drawer-subtotal]').forEach((el) => { el.textContent = `${CUR} ${money(payload.subtotal)}`; });
    $$('[data-drawer-total]').forEach((el) => { el.textContent = `${CUR} ${money(payload.subtotal)}`; });
    if (shipFill) shipFill.style.width = `${payload.progress}%`;
    if (shipMeter) shipMeter.classList.toggle('is-free', !!payload.free_delivery);
    if (shipCopy) {
      shipCopy.innerHTML = payload.free_delivery
        ? T('Free delivery unlocked on this order.')
        : payload.count
          ? TP('Add {0} more for free delivery.', `<b>${CUR} ${money(payload.remaining)}</b>`)
          : TP('Free delivery on orders over {0}.', `<b>${CUR} ${money(payload.threshold)}</b>`);
    }
  }

  function openDrawer() {
    if (!drawer) return;
    drawer.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    if (scrim) { scrim.hidden = false; requestAnimationFrame(() => scrim.classList.add('open')); }
    document.body.style.overflow = 'hidden';
  }

  function closeDrawer() {
    if (!drawer) return;
    drawer.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    if (scrim) { scrim.classList.remove('open'); setTimeout(() => { scrim.hidden = true; }, 300); }
    document.body.style.overflow = '';
  }

  $$('[data-drawer-open]').forEach((btn) => btn.addEventListener('click', openDrawer));
  $$('[data-drawer-close]').forEach((btn) => btn.addEventListener('click', closeDrawer));

  if (itemsHost) {
    itemsHost.addEventListener('click', async (event) => {
      const qtyBtn = event.target.closest('[data-qty]');
      const removeBtn = event.target.closest('[data-remove]');
      const bookId = qtyBtn?.dataset.book || removeBtn?.dataset.remove;
      if (!bookId) return;
      const action = qtyBtn ? qtyBtn.dataset.qty : 'remove';
      qtyBtn?.closest('.qty-control')?.classList.add('is-busy');
      const payload = await api(`/api/cart/line/${bookId}`, { method: 'POST', body: JSON.stringify({ action }) });
      renderCart(payload);
      if (payload.message) toast(payload.message);
    });
  }

  /* ---- add to bag -------------------------------------------------------- */
  async function addToBag(bookId, button) {
    if (button) { button.disabled = true; button.dataset.label = button.textContent; button.textContent = T('Adding…'); }
    const payload = await api(`/api/cart/add/${bookId}`, { method: 'POST', body: JSON.stringify({}) });
    renderCart(payload);
    if (payload.ok === false) toast(payload.message);
    else { toast(payload.message || T('Added to your bag.')); openDrawer(); }
    if (button) { button.disabled = false; button.textContent = button.dataset.label || T('Add to bag'); }
  }

  document.addEventListener('click', (event) => {
    const addBtn = event.target.closest('[data-add-to-bag]');
    if (addBtn) { event.preventDefault(); addToBag(addBtn.dataset.addToBag, addBtn); return; }
    if (event.target.closest('[data-qv-close]')) closeQuickView();
  });

  $$('form[data-ajax-add]').forEach((form) => {
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      const id = form.getAttribute('action').split('/').filter(Boolean).pop();
      addToBag(id, form.querySelector('button'));
    });
  });

  /* ---- live search ------------------------------------------------------- */
  const searchInput = $('#live-search');
  const searchPop = $('#search-pop');
  const searchWrap = $('#nav-search');
  let searchTimer = null;
  let searchHits = [];
  let searchIndex = -1;

  function closeSearch() {
    if (!searchPop) return;
    searchPop.classList.remove('open');
    searchInput?.setAttribute('aria-expanded', 'false');
    searchIndex = -1;
  }

  function renderSearch(data) {
    if (!searchPop) return;
    searchHits = data.results || [];
    if (!searchHits.length) {
      searchPop.innerHTML = `<div class="search-empty">${TP('No titles match “{0}”. Try an author or an ISBN.', escapeHtml(data.query))}</div>`;
    } else {
      searchPop.innerHTML = `<div class="sp-head">${TP(data.count === 1 ? '{0} title found' : '{0} titles found', data.count)}</div>` +
        searchHits.map((book, i) => `
          <a class="search-hit" href="${escapeHtml(book.url)}" data-index="${i}">
            ${book.cover_url ? `<img src="${escapeHtml(book.cover_url)}" alt="">` : '<span class="sp-thumb"></span>'}
            <span class="sp-body">
              <span class="sp-title">${escapeHtml(book.title)}</span>
              <span class="sp-meta">${escapeHtml(book.author)}</span>
            </span>
            <span class="sp-price">EGP ${money(book.price)}</span>
          </a>`).join('') +
        `<div class="search-foot"><span>Enter for all results</span><span>Esc to close</span></div>`;
    }
    searchPop.classList.add('open');
    searchInput?.setAttribute('aria-expanded', 'true');
  }

  if (searchInput && searchPop) {
    searchInput.addEventListener('input', () => {
      const value = searchInput.value.trim();
      searchWrap?.classList.toggle('has-value', !!value);
      clearTimeout(searchTimer);
      if (value.length < 2) { closeSearch(); return; }
      searchTimer = setTimeout(async () => {
        const data = await api(`/api/search?q=${encodeURIComponent(value)}`);
        if (searchInput.value.trim() === value) renderSearch(data);
      }, 170);
    });

    searchInput.addEventListener('keydown', (event) => {
      const hits = $$('.search-hit', searchPop);
      if (event.key === 'Escape') { closeSearch(); searchInput.blur(); return; }
      if (!searchPop.classList.contains('open')) {
        if (event.key === 'Enter' && searchInput.value.trim()) {
          window.location.href = `/books?q=${encodeURIComponent(searchInput.value.trim())}`;
        }
        return;
      }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (!hits.length) return;
        searchIndex = (searchIndex + (event.key === 'ArrowDown' ? 1 : -1) + hits.length) % hits.length;
        hits.forEach((h, i) => h.classList.toggle('is-active', i === searchIndex));
      } else if (event.key === 'Enter') {
        const active = $('.search-hit.is-active', searchPop) || hits[0];
        if (active) { event.preventDefault(); window.location.href = active.href; }
      }
    });

    $('.nav-search-clear')?.addEventListener('click', () => {
      searchInput.value = '';
      searchWrap?.classList.remove('has-value');
      closeSearch();
      searchInput.focus();
    });

    document.addEventListener('click', (event) => {
      if (!searchWrap?.contains(event.target)) closeSearch();
    });
  }

  /* ---- quick view -------------------------------------------------------- */
  const qvModal = $('#qv-modal');
  const qvScrim = $('.qv-scrim');
  let lastFocused = null;

  function closeQuickView() {
    if (!qvModal) return;
    qvModal.classList.remove('open');
    qvModal.setAttribute('aria-hidden', 'true');
    if (qvScrim) { qvScrim.classList.remove('open'); setTimeout(() => { qvScrim.hidden = true; }, 220); }
    document.body.style.overflow = '';
    if (lastFocused) lastFocused.focus();
  }

  const starsMarkup = (avg) => {
    const filled = Math.round(Number(avg) || 0);
    return `<span class="stars">${[1, 2, 3, 4, 5].map((i) => `<span class="${i > filled ? 'off' : ''}">★</span>`).join('')}</span>`;
  };

  async function openQuickView(bookId, trigger) {
    if (!qvModal) return;
    lastFocused = trigger || document.activeElement;
    qvModal.innerHTML = `<div class="qv-loading">${T('Opening the book…')}</div>`;
    qvModal.classList.add('open');
    qvModal.setAttribute('aria-hidden', 'false');
    if (qvScrim) { qvScrim.hidden = false; requestAnimationFrame(() => qvScrim.classList.add('open')); }
    document.body.style.overflow = 'hidden';

    const data = await api(`/api/quick-view/${bookId}`);
    if (!data.book) { qvModal.innerHTML = `<div class="qv-loading">${T('That title could not be opened.')}</div>`; return; }
    const b = data.book;
    const reviews = (data.reviews || []).map((r) => `
      <div class="qv-review"><b>${escapeHtml(r.name)}</b> ${starsMarkup(r.rating)} <span class="muted">· ${escapeHtml(r.created)}</span><br>${escapeHtml(r.body)}</div>
    `).join('') || `<div class="qv-review muted">${T('No reviews yet. Be the first.')}</div>`;

    qvModal.innerHTML = `
      <button class="qv-close" type="button" data-qv-close aria-label="${T('Close quick view')}">×</button>
      <div class="qv-grid">
        <div class="qv-cover">${b.cover_url ? `<img src="${escapeHtml(b.cover_url)}" alt="${escapeHtml(b.title)}">` : `<div class="cover-placeholder" style="height:100%"><small>${escapeHtml(b.category || T('ACADEMIC PRESS'))}</small><strong>${escapeHtml(b.title)}</strong><i>${escapeHtml(b.author)}</i></div>`}</div>
        <div class="qv-body">
          <p class="eyebrow">${escapeHtml(b.category || T('Academic book'))}</p>
          <h2>${escapeHtml(b.title)}</h2>
          <p class="qv-author">${TP('By {0}', escapeHtml(b.author))}</p>
          <div class="rating-line">${starsMarkup(b.rating)} <b>${b.rating_count ? Number(b.rating).toFixed(1) : '—'}</b> <span>${TP(b.rating_count === 1 ? '{0} review' : '{0} reviews', b.rating_count)}</span></div>
          <div class="price">${CUR} ${money(b.price)}</div>
          <p class="qv-desc">${escapeHtml(data.description || T('A useful addition to your academic bookshelf.'))}</p>
          <div class="qv-facts">
            ${data.publisher ? `<span>${T('Publisher')} <b>${escapeHtml(data.publisher)}</b></span>` : ''}
            ${data.edition ? `<span>${T('Edition')} <b>${escapeHtml(data.edition)}</b></span>` : ''}
            ${b.isbn ? `<span>${T('ISBN')} <b>${escapeHtml(b.isbn)}</b></span>` : ''}
            <span>${T('Availability')} <b>${b.stock > 0 ? TP('{0} in stock', b.stock) : T('Out of stock')}</b></span>
          </div>
          <div class="qv-actions">
            ${b.stock > 0
              ? `<button class="btn btn-wine" type="button" data-add-to-bag="${b.id}">${T('Add to book bag')}</button>`
              : `<span class="muted">${T('Out of stock')}</span>`}
            <a class="btn btn-outline-wine" href="${escapeHtml(b.url)}">${T('Full details & reviews')}</a>
          </div>
          <div class="qv-reviews"><h4>${T('Recent reviews')}</h4>${reviews}</div>
        </div>
      </div>`;
    qvModal.querySelector('[data-qv-close]')?.focus();
  }

  document.addEventListener('click', (event) => {
    const trigger = event.target.closest('[data-quick-view]');
    if (trigger) { event.preventDefault(); openQuickView(trigger.dataset.quickView, trigger); }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    if (qvModal?.classList.contains('open')) closeQuickView();
    else if (drawer?.classList.contains('open')) closeDrawer();
    else closeSearch();
  });

  /* ---- review votes ------------------------------------------------------ */
  document.addEventListener('click', async (event) => {
    const btn = event.target.closest('[data-helpful]');
    if (!btn) return;
    const data = await api(`/api/review/${btn.dataset.helpful}/helpful`, { method: 'POST', body: JSON.stringify({}) });
    if (data.ok === false) return;
    btn.classList.toggle('is-voted', data.voted);
    const count = btn.querySelector('[data-helpful-count]');
    if (count) count.textContent = data.helpful;
  });

  /* ---- star picker: colour the stars up to the chosen rating -------------- */
  $$('[data-star-picker]').forEach((picker) => {
    const paint = () => {
      const checked = picker.querySelector('input:checked');
      picker.dataset.value = checked ? checked.value : '';
    };
    picker.addEventListener('change', paint);
    paint();
  });
  window.CQStore = { api, renderCart, openDrawer, toast };
})();
