/* FashionZone 04 – Customer Storefront Application */
(() => {
  const WISHLIST_KEY = 'fz04_wishlist';

  const state = {
    store: {},
    categories: [],
    banners: [],
    offers: [],
    integrations: { razorpay: { configured: false }, shiprocket: { configured: false } },
    products: [],
    allProducts: [],
    cart: { items: [], item_count: 0, subtotal: 0, shipping_fee: 0, free_shipping_threshold: 1499, total: 0 },
    wishlist: JSON.parse(localStorage.getItem(WISHLIST_KEY) || '[]'),
    filters: { category: 'all', q: '', size: '', sort: 'featured' },
    appliedCoupon: null,
    activePdp: null,
    pdpColor: '',
    pdpSize: '',
    pdpQty: 1,
    runwayIdx: 0,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));
  const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function toast(msg, type = 'info') {
    const stack = $('#toastStack');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 220); }, 3200);
  }

  /* ---------------- Curtain Intro ---------------- */
  function runIntro() {
    const top = $('#curtainTop'), bot = $('#curtainBot');
    if (!top || !bot) return;
    setTimeout(() => { top.classList.add('open-top'); bot.classList.add('open-bot'); }, 220);
    setTimeout(() => { top.classList.add('gone'); bot.classList.add('gone'); }, 950);
  }

  /* ---------------- Views & Routing ---------------- */
  function showView(viewId) {
    $$('.view').forEach((v) => v.classList.toggle('active', v.id === viewId));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function navigate(route) {
    $('#mobileNav').classList.remove('open');
    if (route === 'home') {
      showView('viewHome');
    } else if (route === 'shop') {
      showView('viewHome');
      setTimeout(() => $('#shopSection')?.scrollIntoView({ behavior: 'smooth' }), 60);
    } else if (route === 'runway') {
      showView('viewHome');
      setTimeout(() => $('#runwaySection')?.scrollIntoView({ behavior: 'smooth' }), 60);
    } else if (route === 'about') {
      showView('viewHome');
      setTimeout(() => $('#aboutSection')?.scrollIntoView({ behavior: 'smooth' }), 60);
    } else if (route === 'track') {
      showView('viewTrack');
    } else if (route === 'checkout') {
      renderCheckout();
      showView('viewCheckout');
    }
  }

  /* ---------------- Store Branding & Banners ---------------- */
  function applyStoreData() {
    const s = state.store;
    if (s.announcement_text) $('#announcementText').textContent = s.announcement_text;
    if (s.address) {
      $('#storeAddressText').textContent = s.address;
      $('#footerAddress').textContent = s.address;
    }
    if (s.phone) {
      const displayPhone = s.phone.replace(/^\+91\s*/, '');
      $('#storePhoneText').textContent = displayPhone;
      $('#footerPhone').textContent = displayPhone;
      $('#footerPhone').href = `tel:${s.phone.replace(/\s/g, '')}`;
      $('#callStoreBtn').href = `tel:${s.phone.replace(/\s/g, '')}`;
      $('#callStoreBtn span').textContent = `Call ${displayPhone}`;
    }
    if (s.instagram) {
      $('#storeInstaLink').href = s.instagram;
      $('#footerInsta').href = s.instagram;
    }
    if (s.whatsapp) {
      $('#waStoreBtn').href = `https://wa.me/${s.whatsapp}`;
    }

    const hero = state.banners.find((b) => b.placement === 'hero');
    if (hero) {
      if (hero.eyebrow) $('#heroEyebrow').textContent = hero.eyebrow;
      if (hero.subtitle) $('#heroSubtitle').textContent = hero.subtitle;
      if (hero.image_url) $('#heroImage').src = hero.image_url;
    }
    const camp = state.banners.find((b) => b.placement === 'campaign');
    if (camp) {
      if (camp.eyebrow) $('#campaignEyebrow').textContent = camp.eyebrow;
      if (camp.subtitle) $('#campaignSubtitle').textContent = camp.subtitle;
      if (camp.image_url) $('#campaignImage').src = camp.image_url;
    }
  }

  /* ---------------- Categories & Offers ---------------- */
  function renderCategories() {
    const grid = $('#categoryGrid');
    const tabs = $('#shopCategoryTabs');
    grid.innerHTML = state.categories.map((c) => `
      <div class="cat-card" data-pick-cat="${esc(c.slug)}">
        <img src="${esc(c.image_url || '/assets/images/prod_oversized_tee.jpg')}" alt="${esc(c.name)}" loading="lazy" />
        <div class="cat-overlay">
          <h3>${esc(c.name)}</h3>
          <span>${c.product_count || 0} Styles</span>
        </div>
      </div>
    `).join('');

    tabs.innerHTML = `<button class="cat-tab ${state.filters.category === 'all' ? 'active' : ''}" data-cat="all">All</button>` +
      state.categories.map((c) => `
        <button class="cat-tab ${state.filters.category === c.slug ? 'active' : ''}" data-cat="${esc(c.slug)}">${esc(c.name)}</button>
      `).join('');

    grid.querySelectorAll('[data-pick-cat]').forEach((el) => {
      el.addEventListener('click', () => {
        state.filters.category = el.dataset.pickCat;
        syncCategoryTabs();
        loadProducts();
        $('#shopSection').scrollIntoView({ behavior: 'smooth' });
      });
    });

    tabs.querySelectorAll('.cat-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.filters.category = btn.dataset.cat;
        syncCategoryTabs();
        loadProducts();
      });
    });
  }

  function syncCategoryTabs() {
    $$('#shopCategoryTabs .cat-tab').forEach((b) => b.classList.toggle('active', b.dataset.cat === state.filters.category));
  }

  function renderOffers() {
    const strip = $('#offersStrip');
    if (!state.offers.length) { strip.innerHTML = ''; return; }
    strip.innerHTML = state.offers.map((o) => `
      <div class="offer-chip" data-copy-coupon="${esc(o.code)}" title="Click to copy coupon code">
        <strong>${esc(o.code)}</strong>
        <span>${esc(o.description)}</span>
      </div>
    `).join('');
    strip.querySelectorAll('[data-copy-coupon]').forEach((el) => {
      el.addEventListener('click', () => {
        const code = el.dataset.copyCoupon;
        navigator.clipboard?.writeText(code).catch(() => {});
        toast(`Coupon ${code} copied! Apply it at checkout.`, 'ok');
      });
    });
  }

  /* ---------------- Product Cards ---------------- */
  function productCardHtml(p) {
    const saved = state.wishlist.includes(p.id);
    const colors = p.colors || [];
    const swatches = colors.slice(0, 6).map((c, idx) => `
      <button
        type="button"
        class="swatch-mini ${idx === 0 ? 'active' : ''}"
        style="background:${esc(c.hex)}"
        title="${esc(c.name)}"
        aria-label="Show ${esc(c.name)} colour"
        data-card-color="${esc(c.name)}"
        data-card-img="${esc(c.image_url || p.image_url)}"
      ></button>
    `).join('');
    const sizesTxt = (p.sizes || []).slice(0, 5).join(' · ');
    return `
      <article class="p-card" data-card-slug="${esc(p.slug)}">
        <div class="p-img-wrap" data-open-pdp="${esc(p.slug)}">
          <img src="${esc(p.image_url)}" alt="${esc(p.name)}" />
          <div class="p-badges">
            ${!p.in_stock ? '<span class="p-badge oos">Out of Stock</span>' : ''}
            ${p.discount_percent > 0 ? `<span class="p-badge disc">${p.discount_percent}% OFF</span>` : ''}
            ${p.is_new_arrival ? '<span class="p-badge">New</span>' : ''}
          </div>
          <button class="wish-float ${saved ? 'saved' : ''}" data-wish="${p.id}" aria-label="Save to wishlist">
            <svg viewBox="0 0 24 24"><path d="M12 20.5s-7.5-4.5-9.5-9C.9 7.8 3.2 4 7 4c2.1 0 3.7 1.1 5 2.9C13.3 5.1 14.9 4 17 4c3.8 0 6.1 3.8 4.5 7.5-2 4.5-9.5 9-9.5 9z"/></svg>
          </button>
        </div>
        <div class="p-body">
          <div class="p-cat">${esc(p.category_name || 'Mens Wear')}</div>
          <h3 class="p-title" data-open-pdp="${esc(p.slug)}">${esc(p.name)}</h3>
          <div class="p-price-row">
            <span class="p-price">${inr(p.base_price)}</span>
            ${p.mrp > p.base_price ? `<span class="p-mrp">${inr(p.mrp)}</span><span class="p-off">${p.discount_percent}% off</span>` : ''}
          </div>
          <div class="p-swatches">
            ${swatches}
            <span class="p-sizes-mini">${esc(sizesTxt)}</span>
          </div>
          <div class="p-actions">
            <button class="p-btn" data-open-pdp="${esc(p.slug)}">Select Size &amp; Buy</button>
          </div>
        </div>
      </article>
    `;
  }

  function bindProductGridEvents(container) {
    container.querySelectorAll('[data-card-color]').forEach((sw) => {
      sw.addEventListener('click', (e) => {
        e.stopPropagation();
        const card = sw.closest('.p-card');
        if (!card) return;
        card.querySelectorAll('[data-card-color]').forEach((x) => x.classList.remove('active'));
        sw.classList.add('active');
        card.dataset.selectedColor = sw.dataset.cardColor || '';
        const img = card.querySelector('.p-img-wrap img');
        if (img && sw.dataset.cardImg) img.src = sw.dataset.cardImg;
      });
    });
    container.querySelectorAll('[data-open-pdp]').forEach((el) => {
      el.addEventListener('click', (e) => {
        if (e.target.closest('[data-wish]') || e.target.closest('[data-card-color]')) return;
        const card = el.closest('.p-card');
        const preColor = card?.dataset.selectedColor || '';
        openProductDetail(el.dataset.openPdp, preColor);
      });
    });
    container.querySelectorAll('[data-wish]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleWishlist(Number(btn.dataset.wish));
      });
    });
  }

  async function loadProducts() {
    const data = await FZ_API.products(state.filters);
    state.products = data.products || [];
    if (state.filters.category === 'all' && !state.filters.q && !state.filters.size) {
      state.allProducts = state.products;
      renderRunway();
    }
    const grid = $('#productGrid');
    const empty = $('#shopEmpty');
    $('#shopCountLabel').textContent = `${state.products.length} Product${state.products.length === 1 ? '' : 's'}`;
    if (!state.products.length) {
      grid.innerHTML = '';
      empty.classList.remove('hidden');
      return;
    }
    empty.classList.add('hidden');
    grid.innerHTML = state.products.map(productCardHtml).join('');
    bindProductGridEvents(grid);
  }

  /* ---------------- Runway Lookbook Carousel ---------------- */
  const LOOKS = [
    {
      eyebrow: 'Look 1 / Drop 01',
      name: 'Archive Hoodie Edit',
      meta: 'Model: 182 cm · 72 kg · Wears Size L Hoodie & L Cargo',
      slugs: ['archive-heavy-zip-hoodie', 'tactical-parachute-cargo-pant'],
    },
    {
      eyebrow: 'Look 2 / Drop 01',
      name: 'Boxy Tee & Baggy Denim',
      meta: 'Model: 180 cm · 70 kg · Wears Size L Tee & M Denim',
      slugs: ['heavyweight-boxy-oversized-tee', 'vintage-wash-baggy-denim-jeans'],
    },
    {
      eyebrow: 'Look 3 / Drop 01',
      name: 'Stealth Matte Bomber',
      meta: 'Model: 184 cm · 75 kg · Wears Size L Jacket & L Tee',
      slugs: ['stealth-matte-bomber-jacket', 'monochrome-obsidian-coord-set'],
    },
  ];

  function renderRunway() {
    const idx = state.runwayIdx;
    const models = $$('#runwayModels .r-model');
    models.forEach((m, i) => {
      m.classList.remove('pos-left', 'pos-center', 'pos-right');
      if (i === idx) m.classList.add('pos-center');
      else if (i === (idx + 1) % 3) m.classList.add('pos-right');
      else m.classList.add('pos-left');
    });
    $$('#runwayPages .r-pg').forEach((b, i) => b.classList.toggle('on', i === idx));
    const look = LOOKS[idx];
    $('#lkEyebrow').textContent = look.eyebrow;
    $('#lkName').textContent = look.name;
    $('#lkMeta').textContent = look.meta;

    const matched = look.slugs.map((sl) => state.allProducts.find((p) => p.slug === sl)).filter(Boolean);
    const itemsBox = $('#lkItems');
    itemsBox.innerHTML = matched.map((p) => `
      <div class="lk-item" data-lk-slug="${esc(p.slug)}">
        <img src="${esc(p.image_url)}" alt="${esc(p.name)}" />
        <div>
          <strong>${esc(p.name)}</strong>
          <small>${inr(p.base_price)} · ${(p.sizes || []).join(', ')}</small>
        </div>
      </div>
    `).join('');
    itemsBox.querySelectorAll('[data-lk-slug]').forEach((el) => {
      el.addEventListener('click', () => openProductDetail(el.dataset.lkSlug));
    });
    $('#lkShopBtn').onclick = () => {
      const target = matched[0]?.slug || state.allProducts[0]?.slug;
      if (target) openProductDetail(target);
    };
  }

  /* ---------------- Flipkart-Style Product Details ---------------- */
  async function openProductDetail(slugOrId, preselectColor = '') {
    try {
      const { product, related } = await FZ_API.product(slugOrId);
      state.activePdp = product;
      const colorMatch = preselectColor
        ? product.variants.find((v) => v.is_active && v.color_name === preselectColor && v.stock > 0)
          || product.variants.find((v) => v.is_active && v.color_name === preselectColor)
        : null;
      const firstAvail = colorMatch || product.variants.find((v) => v.is_active && v.stock > 0) || product.variants[0];
      state.pdpColor = firstAvail ? firstAvail.color_name : '';
      state.pdpSize = firstAvail ? firstAvail.size : '';
      state.pdpActiveImg = '';
      state.pdpQty = 1;
      renderPdp();

      const relGrid = $('#relatedGrid');
      relGrid.innerHTML = (related || []).map(productCardHtml).join('');
      bindProductGridEvents(relGrid);
      showView('viewPdp');
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  function currentVariant() {
    const p = state.activePdp;
    if (!p) return null;
    return p.variants.find((v) => v.color_name === state.pdpColor && v.size === state.pdpSize && v.is_active) || null;
  }

  function renderPdp() {
    const p = state.activePdp;
    if (!p) return;
    const v = currentVariant();
    const effPrice = v ? v.effective_price : p.base_price;
    const stock = v ? Number(v.stock) : 0;
    const discPct = p.mrp > effPrice ? Math.round(((p.mrp - effPrice) / p.mrp) * 100) : 0;
    const saved = state.wishlist.includes(p.id);
    const maxQty = Math.max(1, Math.min(stock, 10));
    if (state.pdpQty > maxQty) state.pdpQty = maxQty;

    const sizesForColor = p.variants
      .filter((x) => x.color_name === state.pdpColor && x.is_active)
      .sort((a, b) => {
        const order = { XS: 1, S: 2, M: 3, L: 4, XL: 5, XXL: 6, XXXL: 7 };
        return (order[a.size] || 99) - (order[b.size] || 99);
      });

    let stockHtml = `<span class="stock-badge ok">In Stock · ${stock} available</span>`;
    if (stock === 0) stockHtml = `<span class="stock-badge out">Out of Stock for this selection</span>`;
    else if (stock <= 5) stockHtml = `<span class="stock-badge low">Only ${stock} left — Hurry!</span>`;

    const colorObj = (p.colors || []).find((c) => c.name === state.pdpColor);
    const activeColorImg = (v && v.image_url) || (colorObj && colorObj.image_url) || '';
    const gallerySet = [];
    const pushImg = (u) => {
      if (u && !gallerySet.includes(u)) gallerySet.push(u);
    };
    if (activeColorImg) pushImg(activeColorImg);
    (p.gallery || []).forEach(pushImg);
    (p.colors || []).forEach((c) => pushImg(c.image_url));
    if (!gallerySet.length && p.image_url) pushImg(p.image_url);
    const gallery = gallerySet;
    const mainImg = (state.pdpActiveImg && gallery.includes(state.pdpActiveImg))
      ? state.pdpActiveImg
      : (activeColorImg || gallery[0] || p.image_url);

    $('#pdpContent').innerHTML = `
      <div class="pdp-grid">
        <div class="pdp-gallery">
          <div class="pdp-thumbs">
            ${gallery.map((url, i) => `<div class="pdp-thumb ${url === mainImg ? 'active' : ''}" data-thumb="${esc(url)}"><img src="${esc(url)}" alt="View ${i + 1}" /></div>`).join('')}
          </div>
          <div class="pdp-main-img">
            <img id="pdpMainPhoto" src="${esc(mainImg)}" alt="${esc(p.name)}" />
          </div>
        </div>

        <div class="pdp-info">
          <div class="pdp-brand">FashionZone 04 · ${esc(p.category_name || 'Mens Wear')}</div>
          <h1 class="pdp-title bk">${esc(p.name)}</h1>
          <div class="pdp-rating-row">
            <span class="rating-pill">${Number(p.rating || 4.7).toFixed(1)} ★</span>
            <span>${p.rating_count || 0} ratings &amp; reviews</span>
            ${v ? `<span>SKU: <code>${esc(v.sku)}</code></span>` : ''}
          </div>

          <div class="pdp-price-box">
            <div class="pdp-price-line">
              <span class="pdp-price">${inr(effPrice)}</span>
              ${p.mrp > effPrice ? `<span class="pdp-mrp">${inr(p.mrp)}</span><span class="pdp-off">${discPct}% OFF</span>` : ''}
            </div>
            <div class="pdp-tax">Inclusive of all taxes · Free Pan-India delivery above ₹${Number(state.cart.free_shipping_threshold || 1499).toLocaleString('en-IN')}</div>
          </div>

          <!-- COLOUR SELECTOR -->
          <div class="selector-block">
            <div class="selector-head">
              <label>Colour: <strong>${esc(state.pdpColor)}</strong></label>
            </div>
            <div class="color-swatches">
              ${(p.colors || []).map((c) => `
                <button type="button" class="color-btn ${c.name === state.pdpColor ? 'selected' : ''}" data-pdp-color="${esc(c.name)}">
                  <span class="color-dot" style="background:${esc(c.hex)}"></span>
                  <span>${esc(c.name)}</span>
                </button>
              `).join('')}
            </div>
          </div>

          <!-- SIZE SELECTOR -->
          <div class="selector-block">
            <div class="selector-head">
              <label>Select Size: <strong>${esc(state.pdpSize)}</strong></label>
              <button type="button" class="text-link" id="openSizeGuideBtn">Size Guide</button>
            </div>
            <div class="size-pills">
              ${sizesForColor.map((sv) => `
                <button type="button" class="size-btn ${sv.size === state.pdpSize ? 'selected' : ''}" data-pdp-size="${esc(sv.size)}" ${sv.stock <= 0 ? 'disabled title="Out of stock"' : ''}>
                  ${esc(sv.size)}
                </button>
              `).join('')}
            </div>
          </div>

          <!-- STOCK & QUANTITY -->
          <div class="stock-row">
            ${stockHtml}
            <div style="display:flex;align-items:center;gap:10px;">
              <span style="font-size:12px;font-weight:800;text-transform:uppercase;color:var(--muted)">Qty</span>
              <div class="qty-stepper">
                <button type="button" id="pdpQtyMinus">−</button>
                <span id="pdpQtyVal">${stock > 0 ? state.pdpQty : 0}</span>
                <button type="button" id="pdpQtyPlus">+</button>
              </div>
            </div>
          </div>

          <!-- ACTION BUTTONS -->
          <div class="pdp-cta-row">
            <button type="button" class="btn-cut btn-outline" id="pdpAddCartBtn" ${stock <= 0 ? 'disabled style="opacity:.45;cursor:not-allowed"' : ''}>
              <span>Add to Bag</span>
            </button>
            <button type="button" class="btn-cut btn-primary" id="pdpBuyNowBtn" ${stock <= 0 ? 'disabled style="opacity:.45;cursor:not-allowed"' : ''}>
              <span>Buy Now</span>
              <svg viewBox="0 0 24 20"><path d="M1 10h20M13 2l8 8-8 8"/></svg>
            </button>
            <button type="button" class="pdp-wish-btn ${saved ? 'saved' : ''}" id="pdpWishBtn" aria-label="Toggle wishlist">
              <svg viewBox="0 0 24 24"><path d="M12 20.5s-7.5-4.5-9.5-9C.9 7.8 3.2 4 7 4c2.1 0 3.7 1.1 5 2.9C13.3 5.1 14.9 4 17 4c3.8 0 6.1 3.8 4.5 7.5-2 4.5-9.5 9-9.5 9z"/></svg>
            </button>
          </div>

          <!-- PIN CODE DELIVERY CHECK -->
          <div class="pincode-box">
            <label for="pdpPinInput">Check Delivery &amp; COD Availability (India)</label>
            <div class="pin-row">
              <input id="pdpPinInput" type="text" maxlength="6" placeholder="Enter 6-digit PIN code (e.g. 500029)" />
              <button type="button" id="pdpPinCheckBtn">Check</button>
            </div>
            <div class="pin-msg" id="pdpPinMsg"></div>
          </div>

          <!-- PRODUCT DETAILS -->
          <div class="pdp-details">
            <div><strong>Description</strong>${esc(p.description || p.short_description)}</div>
            ${p.fabric_care ? `<div><strong>Fabric &amp; Care</strong>${esc(p.fabric_care)}</div>` : ''}
            ${p.fit_note ? `<div><strong>Fit Note</strong>${esc(p.fit_note)}</div>` : ''}
            <div><strong>Dispatch</strong>Ships from Hyderguda, Hyderabad · Cash on Delivery available across India.</div>
          </div>
        </div>
      </div>
    `;

    // Bind PDP events
    $$('[data-thumb]').forEach((t) => {
      t.addEventListener('click', () => {
        $$('[data-thumb]').forEach((x) => x.classList.remove('active'));
        t.classList.add('active');
        state.pdpActiveImg = t.dataset.thumb;
        $('#pdpMainPhoto').src = t.dataset.thumb;
      });
    });
    $$('[data-pdp-color]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.pdpColor = btn.dataset.pdpColor;
        const avail = p.variants.find((x) => x.color_name === state.pdpColor && x.size === state.pdpSize && x.stock > 0)
          || p.variants.find((x) => x.color_name === state.pdpColor && x.stock > 0)
          || p.variants.find((x) => x.color_name === state.pdpColor);
        if (avail) state.pdpSize = avail.size;
        const cObj = (p.colors || []).find((c) => c.name === state.pdpColor);
        state.pdpActiveImg = (avail && avail.image_url) || (cObj && cObj.image_url) || '';
        state.pdpQty = 1;
        renderPdp();
      });
    });
    $$('[data-pdp-size]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.pdpSize = btn.dataset.pdpSize;
        state.pdpQty = 1;
        // Preserve currently viewed photo (or selected colour's photo) when switching sizes
        renderPdp();
      });
    });
    $('#pdpQtyMinus')?.addEventListener('click', () => {
      if (state.pdpQty > 1) { state.pdpQty -= 1; $('#pdpQtyVal').textContent = state.pdpQty; }
    });
    $('#pdpQtyPlus')?.addEventListener('click', () => {
      if (state.pdpQty < maxQty) { state.pdpQty += 1; $('#pdpQtyVal').textContent = state.pdpQty; }
      else toast(`Maximum ${maxQty} available for this variant.`, 'err');
    });
    $('#openSizeGuideBtn')?.addEventListener('click', () => $('#sizeGuideModal').classList.remove('hidden'));
    $('#pdpWishBtn')?.addEventListener('click', () => { toggleWishlist(p.id); renderPdp(); });

    $('#pdpAddCartBtn')?.addEventListener('click', async () => {
      const sel = currentVariant();
      if (!sel || sel.stock <= 0) return toast('Please choose an in-stock size & colour.', 'err');
      try {
        const res = await FZ_API.addToCart(sel.id, state.pdpQty);
        state.cart = res.cart;
        renderCartUI();
        toast(`Added ${p.name} (${sel.color_name} / ${sel.size}) to bag!`, 'ok');
        openDrawer('cartDrawer');
      } catch (err) { toast(err.message, 'err'); }
    });

    $('#pdpBuyNowBtn')?.addEventListener('click', async () => {
      const sel = currentVariant();
      if (!sel || sel.stock <= 0) return toast('Please choose an in-stock size & colour.', 'err');
      try {
        const res = await FZ_API.addToCart(sel.id, state.pdpQty);
        state.cart = res.cart;
        renderCartUI();
        navigate('checkout');
      } catch (err) { toast(err.message, 'err'); }
    });

    $('#pdpPinCheckBtn')?.addEventListener('click', async () => {
      const pin = $('#pdpPinInput').value.trim();
      const msgEl = $('#pdpPinMsg');
      try {
        const res = await FZ_API.checkPincode(pin);
        msgEl.style.color = 'var(--success)';
        msgEl.textContent = `✓ Deliverable to ${res.pincode} · ${res.estimated_delivery} · COD Available`;
      } catch (err) {
        msgEl.style.color = 'var(--danger)';
        msgEl.textContent = err.message;
      }
    });
  }

  /* ---------------- Cart & Wishlist Drawers ---------------- */
  function openDrawer(id) {
    $('#drawerBackdrop').classList.remove('hidden');
    const el = $(`#${id}`);
    el.classList.add('open');
    el.setAttribute('aria-hidden', 'false');
  }
  function closeDrawers() {
    $('#drawerBackdrop').classList.add('hidden');
    $$('.drawer').forEach((d) => {
      d.classList.remove('open');
      d.setAttribute('aria-hidden', 'true');
    });
  }

  function renderCartUI() {
    const c = state.cart;
    $('#cartCount').textContent = c.item_count || 0;
    $('#drawerSubtotal').textContent = inr(c.subtotal || 0);
    const thresh = Number(c.free_shipping_threshold || 1499);
    const pct = Math.min(100, Math.round(((c.subtotal || 0) / thresh) * 100));
    $('#freeShipFill').style.width = `${pct}%`;
    $('#cartFreeShipMsg').textContent = c.subtotal >= thresh
      ? '🎉 You unlocked FREE Pan-India shipping!'
      : `Add ${inr(c.amount_to_free_shipping || thresh)} more for FREE shipping`;

    const box = $('#cartDrawerItems');
    if (!c.items?.length) {
      box.innerHTML = `<div class="empty-state"><p>Your shopping bag is empty.</p><button class="btn-cut btn-primary" id="browseDropBtn">Browse Drops</button></div>`;
      $('#browseDropBtn')?.addEventListener('click', () => { closeDrawers(); navigate('shop'); });
      return;
    }

    box.innerHTML = c.items.map((it) => `
      <div class="cart-row">
        <img src="${esc(it.image_url)}" alt="${esc(it.product_name)}" />
        <div class="cart-row-info">
          <strong>${esc(it.product_name)}</strong>
          <small>${esc(it.color_name)} · Size ${esc(it.size)}</small>
          <small style="color:var(--ink);font-weight:700">${inr(it.unit_price)} × ${it.quantity} = ${inr(it.line_total)}</small>
          <div class="cart-row-ctrl">
            <div class="mini-qty">
              <button data-cdec="${it.item_id}" data-cur="${it.quantity}">−</button>
              <span>${it.quantity}</span>
              <button data-cinc="${it.item_id}" data-cur="${it.quantity}">+</button>
            </div>
            <button class="remove-link" data-crem="${it.item_id}">Remove</button>
          </div>
        </div>
      </div>
    `).join('');

    box.querySelectorAll('[data-cdec]').forEach((b) => b.addEventListener('click', () => updateCartQty(Number(b.dataset.cdec), Number(b.dataset.cur) - 1)));
    box.querySelectorAll('[data-cinc]').forEach((b) => b.addEventListener('click', () => updateCartQty(Number(b.dataset.cinc), Number(b.dataset.cur) + 1)));
    box.querySelectorAll('[data-crem]').forEach((b) => b.addEventListener('click', () => removeCartItem(Number(b.dataset.crem))));
  }

  async function updateCartQty(itemId, qty) {
    try {
      const res = await FZ_API.updateCartItem(itemId, qty);
      state.cart = res.cart;
      renderCartUI();
      if ($('#viewCheckout').classList.contains('active')) renderCheckout();
    } catch (err) { toast(err.message, 'err'); }
  }

  async function removeCartItem(itemId) {
    try {
      const res = await FZ_API.removeCartItem(itemId);
      state.cart = res.cart;
      renderCartUI();
      if ($('#viewCheckout').classList.contains('active')) renderCheckout();
      toast('Removed from bag.');
    } catch (err) { toast(err.message, 'err'); }
  }

  function toggleWishlist(productId) {
    if (state.wishlist.includes(productId)) {
      state.wishlist = state.wishlist.filter((id) => id !== productId);
      toast('Removed from wishlist.');
    } else {
      state.wishlist.push(productId);
      toast('Saved to wishlist!', 'ok');
    }
    localStorage.setItem(WISHLIST_KEY, JSON.stringify(state.wishlist));
    $('#wishlistCount').textContent = state.wishlist.length;
    renderWishlistDrawer();
    const grid = $('#productGrid');
    if (grid && state.products.length) {
      grid.innerHTML = state.products.map(productCardHtml).join('');
      bindProductGridEvents(grid);
    }
  }

  function renderWishlistDrawer() {
    $('#wishlistCount').textContent = state.wishlist.length;
    const saved = state.allProducts.filter((p) => state.wishlist.includes(p.id));
    const box = $('#wishlistDrawerItems');
    if (!saved.length) {
      box.innerHTML = `<div class="empty-state"><p>No saved items yet. Tap the heart on any product!</p></div>`;
      return;
    }
    box.innerHTML = saved.map((p) => `
      <div class="cart-row">
        <img src="${esc(p.image_url)}" alt="${esc(p.name)}" />
        <div class="cart-row-info">
          <strong>${esc(p.name)}</strong>
          <small>${inr(p.base_price)}</small>
          <div class="cart-row-ctrl">
            <button class="text-link" data-wl-open="${esc(p.slug)}">Select Size →</button>
            <button class="remove-link" data-wl-rem="${p.id}">Remove</button>
          </div>
        </div>
      </div>
    `).join('');
    box.querySelectorAll('[data-wl-open]').forEach((b) => b.addEventListener('click', () => { closeDrawers(); openProductDetail(b.dataset.wlOpen); }));
    box.querySelectorAll('[data-wl-rem]').forEach((b) => b.addEventListener('click', () => toggleWishlist(Number(b.dataset.wlRem))));
  }

  /* ---------------- Checkout ---------------- */
  function renderCheckout() {
    $('#checkoutLayout').classList.remove('hidden');
    $('#orderConfirmBox').classList.add('hidden');
    const c = state.cart;
    const rzpCfg = state.integrations?.razorpay?.configured;
    const rzpBadge = $('#razorpayBadge');
    const rzpHelp = $('#razorpayHelpText');
    if (rzpCfg) {
      rzpBadge.className = 'status-pill live';
      rzpBadge.textContent = 'READY';
      rzpHelp.textContent = 'Instant secure UPI, Cards & Netbanking via Razorpay.';
      $('#radioRazorpay').disabled = false;
    } else {
      rzpBadge.className = 'status-pill warn';
      rzpBadge.textContent = 'NEEDS KEYS';
      rzpHelp.textContent = 'Live Razorpay API credentials are not configured in .env yet. Please use Cash on Delivery.';
      $('#radioRazorpay').disabled = false; // Allowed to click so user sees honest notice if chosen
    }

    const coItems = $('#coItems');
    if (!c.items?.length) {
      coItems.innerHTML = `<p style="color:var(--muted)">Your bag is empty. Add products before placing an order.</p>`;
    } else {
      coItems.innerHTML = c.items.map((it) => `
        <div class="co-item">
          <img src="${esc(it.image_url)}" alt="${esc(it.product_name)}" />
          <div>
            <strong>${esc(it.product_name)}</strong>
            <small>${esc(it.color_name)} / ${esc(it.size)} · Qty ${it.quantity}</small>
          </div>
          <span class="line-p">${inr(it.line_total)}</span>
        </div>
      `).join('');
    }
    updateCheckoutTotals();
  }

  function updateCheckoutTotals() {
    const subtotal = Number(state.cart.subtotal || 0);
    const discount = state.appliedCoupon ? Number(state.appliedCoupon.discount_amount || 0) : 0;
    const afterDisc = Math.max(0, subtotal - discount);
    const thresh = Number(state.cart.free_shipping_threshold || 1499);
    const shipFee = afterDisc === 0 || afterDisc >= thresh ? 0 : Number(state.store.shipping_fee || 99);
    const total = afterDisc + shipFee;

    $('#coSubtotal').textContent = inr(subtotal);
    if (discount > 0) {
      $('#coDiscRow').classList.remove('hidden');
      $('#coDiscount').textContent = `-${inr(discount)}`;
    } else {
      $('#coDiscRow').classList.add('hidden');
    }
    $('#coShipping').textContent = shipFee === 0 ? 'FREE' : inr(shipFee);
    $('#coTotal').textContent = inr(total);
  }

  function loadRazorpaySdk() {
    return new Promise((resolve, reject) => {
      if (window.Razorpay) return resolve(window.Razorpay);
      const script = document.createElement('script');
      script.src = 'https://checkout.razorpay.com/v1/checkout.js';
      script.onload = () => resolve(window.Razorpay);
      script.onerror = () => reject(new Error('Could not load Razorpay Checkout SDK. Check your internet connection.'));
      document.head.appendChild(script);
    });
  }

  async function showOrderConfirmation(order) {
    state.appliedCoupon = null;
    $('#coCouponInput').value = '';
    $('#couponMsg').textContent = '';

    const freshCart = await FZ_API.getCart();
    state.cart = freshCart.cart;
    renderCartUI();

    $('#checkoutLayout').classList.add('hidden');
    const box = $('#orderConfirmBox');
    box.classList.remove('hidden');
    box.innerHTML = `
      <div class="confirm-check">✓</div>
      <div class="eyebrow sm"><span class="sq-dot"></span><span>Order Confirmed</span></div>
      <h2 class="bk" style="margin:10px 0">Thank You, ${esc(order.customer_name)}!</h2>
      <p style="color:var(--muted)">Your order has been saved securely in our system.</p>
      <div class="confirm-meta">
        <div><strong>Order Number:</strong> <code>${esc(order.order_number)}</code></div>
        <div><strong>Payment Method:</strong> ${order.payment_method === 'cod' ? 'Cash on Delivery (COD)' : 'Razorpay Online'}</div>
        <div><strong>Payment Status:</strong> ${esc(order.payment_status.toUpperCase())}</div>
        <div><strong>Total Amount:</strong> ${inr(order.total_amount)}</div>
        <div><strong>Shipping To:</strong> ${esc(order.shipping_address)}, ${esc(order.city)}, ${esc(order.state)} - ${esc(order.pincode)}</div>
        <div><strong>Contact:</strong> ${esc(order.customer_phone)}</div>
      </div>
      <div style="display:flex;gap:12px;justify-content:center;flex-wrap:wrap">
        <button class="btn-cut btn-primary" id="confTrackBtn"><span>Track This Order</span></button>
        <button class="btn-cut btn-outline" id="confShopBtn"><span>Continue Shopping</span></button>
      </div>
    `;
    $('#confTrackBtn').onclick = () => {
      $('#trackOrderInput').value = order.order_number;
      $('#trackOrderPhoneInput').value = order.customer_phone;
      navigate('track');
      lookupOrder(order.order_number, order.customer_phone);
    };
    $('#confShopBtn').onclick = () => navigate('shop');
    toast(`Order ${order.order_number} placed successfully!`, 'ok');
  }

  async function submitCheckout(e) {
    e.preventDefault();
    const errBox = $('#checkoutError');
    errBox.classList.add('hidden');
    if (!state.cart.items?.length) {
      errBox.textContent = 'Your bag is empty. Add items before checking out.';
      errBox.classList.remove('hidden');
      return;
    }

    const fd = new FormData(e.target);
    const payload = {
      customer_name: fd.get('customer_name'),
      customer_phone: fd.get('customer_phone'),
      customer_email: fd.get('customer_email'),
      shipping_address: fd.get('shipping_address'),
      landmark: fd.get('landmark'),
      city: fd.get('city'),
      state: fd.get('state'),
      pincode: fd.get('pincode'),
      payment_method: fd.get('payment_method'),
      notes: fd.get('notes'),
      coupon_code: state.appliedCoupon?.code || '',
    };

    const btn = $('#placeOrderBtn');
    btn.disabled = true;
    btn.querySelector('span').textContent = 'Placing Order...';

    try {
      const res = await FZ_API.checkout(payload);
      const order = res.order;

      // If Razorpay is configured and returned order details, launch Razorpay Checkout SDK
      if (res.razorpay && payload.payment_method === 'razorpay') {
        const RazorpayCtor = await loadRazorpaySdk();
        const rzp = new RazorpayCtor({
          key: res.razorpay.key_id,
          amount: res.razorpay.amount,
          currency: res.razorpay.currency || 'INR',
          name: state.store.store_name || 'FashionZone 04',
          description: `Order ${order.order_number}`,
          order_id: res.razorpay.order_id,
          prefill: {
            name: order.customer_name,
            email: order.customer_email || '',
            contact: order.customer_phone,
          },
          theme: { color: '#4f7fae' },
          handler: async (payResp) => {
            try {
              const verified = await FZ_API.verifyRazorpay({
                order_number: order.order_number,
                razorpay_order_id: payResp.razorpay_order_id,
                razorpay_payment_id: payResp.razorpay_payment_id,
                razorpay_signature: payResp.razorpay_signature,
              });
              await showOrderConfirmation(verified.order);
            } catch (vErr) {
              errBox.textContent = vErr.message || 'Payment verification failed. Contact store with your order number.';
              errBox.classList.remove('hidden');
            }
          },
          modal: {
            ondismiss: () => {
              errBox.textContent = `Payment window closed for ${order.order_number}. You can retry or place a Cash on Delivery order.`;
              errBox.classList.remove('hidden');
            },
          },
        });
        rzp.open();
        return;
      }

      await showOrderConfirmation(order);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove('hidden');
    } finally {
      btn.disabled = false;
      btn.querySelector('span').textContent = 'Place Order Now';
    }
  }

  /* ---------------- Order Tracking ---------------- */
  function renderOrderCard(order) {
    const steps = ['placed', 'confirmed', 'processing', 'shipped', 'delivered'];
    const curIdx = steps.indexOf(order.order_status);
    const tlHtml = order.order_status === 'cancelled'
      ? `<div class="tl-step cancelled">Order Cancelled</div>`
      : steps.map((st, i) => `<div class="tl-step ${i <= curIdx ? 'done' : ''}">${st}</div>`).join('');

    return `
      <div class="order-result-card">
        <div class="order-result-head">
          <div>
            <small style="color:var(--muted)">ORDER NUMBER</small>
            <h3 class="bk">${esc(order.order_number)}</h3>
          </div>
          <div>
            <span class="status-pill live">${esc(order.order_status.toUpperCase())}</span>
            <strong style="margin-left:10px">${inr(order.total_amount)}</strong>
          </div>
        </div>
        <div class="timeline">${tlHtml}</div>
        <p style="font-size:13px;color:var(--muted)">
          Payment: <strong style="color:var(--ink)">${esc(order.payment_method.toUpperCase())} (${esc(order.payment_status)})</strong>
          ${order.courier_name ? ` · Courier: <strong style="color:var(--ink)">${esc(order.courier_name)}</strong>` : ''}
          ${order.awb_code ? ` · AWB: <code>${esc(order.awb_code)}</code>` : ''}
          ${order.tracking_url ? ` · <a class="text-link" href="${esc(order.tracking_url)}" target="_blank" rel="noopener">Live Tracking Link ↗</a>` : ''}
        </p>
        <div style="margin-top:14px;display:grid;gap:8px">
          ${(order.items || []).map((it) => `
            <div style="display:flex;justify-content:space-between;font-size:13px;border-top:1px solid var(--line);padding-top:8px">
              <span>${esc(it.product_name)} (${esc(it.color_name)} / ${esc(it.size)}) × ${it.quantity}</span>
              <strong>${inr(it.line_total)}</strong>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  async function lookupOrder(orderNo, phone = '') {
    const out = $('#trackResultArea');
    out.innerHTML = `<p style="color:var(--muted)">Looking up order...</p>`;
    try {
      const res = await FZ_API.trackOrder(orderNo, phone);
      out.innerHTML = renderOrderCard(res.order);
    } catch (err) {
      out.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
    }
  }

  async function lookupHistory(phone) {
    const out = $('#trackResultArea');
    out.innerHTML = `<p style="color:var(--muted)">Fetching your orders...</p>`;
    try {
      const res = await FZ_API.ordersByPhone(phone);
      if (!res.orders?.length) {
        out.innerHTML = `<div class="empty-state"><p>No orders found for mobile number ${esc(phone)}.</p></div>`;
        return;
      }
      out.innerHTML = res.orders.map(renderOrderCard).join('');
    } catch (err) {
      out.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
    }
  }

  /* ---------------- Global Search ---------------- */
  let searchTimer = null;
  function bindEvents() {
    window.addEventListener('scroll', () => {
      $('#siteHeader').classList.toggle('scrolled', window.scrollY > 10);
    }, { passive: true });

    $$('[data-route]').forEach((a) => a.addEventListener('click', (e) => {
      e.preventDefault();
      navigate(a.dataset.route);
    }));
    $$('[data-scroll]').forEach((b) => b.addEventListener('click', () => {
      showView('viewHome');
      setTimeout(() => document.getElementById(b.dataset.scroll)?.scrollIntoView({ behavior: 'smooth' }), 40);
    }));

    $('#mobileMenuBtn').addEventListener('click', () => $('#mobileNav').classList.toggle('open'));
    $('#openCartBtn').addEventListener('click', () => openDrawer('cartDrawer'));
    $('#closeCartBtn').addEventListener('click', closeDrawers);
    $('#openWishlistBtn').addEventListener('click', () => { renderWishlistDrawer(); openDrawer('wishlistDrawer'); });
    $('#closeWishlistBtn').addEventListener('click', closeDrawers);
    $('#drawerBackdrop').addEventListener('click', closeDrawers);
    $('#goCheckoutBtn').addEventListener('click', () => { closeDrawers(); navigate('checkout'); });
    $('#pdpBackBtn').addEventListener('click', () => navigate('shop'));
    $('#checkoutBackBtn').addEventListener('click', () => navigate('shop'));
    $('#closeSizeGuideBtn').addEventListener('click', () => $('#sizeGuideModal').classList.add('hidden'));
    $('#sizeGuideModal').addEventListener('click', (e) => { if (e.target.id === 'sizeGuideModal') $('#sizeGuideModal').classList.add('hidden'); });

    // Runway
    $('#runwayPrev').addEventListener('click', () => { state.runwayIdx = (state.runwayIdx + 2) % 3; renderRunway(); });
    $('#runwayNext').addEventListener('click', () => { state.runwayIdx = (state.runwayIdx + 1) % 3; renderRunway(); });
    $$('#runwayPages .r-pg').forEach((b) => b.addEventListener('click', () => { state.runwayIdx = Number(b.dataset.look); renderRunway(); }));
    $$('#runwayModels .r-model').forEach((m) => m.addEventListener('click', () => { state.runwayIdx = Number(m.dataset.idx); renderRunway(); }));

    // Shop filters
    $('#shopSearchInput').addEventListener('input', (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { state.filters.q = e.target.value.trim(); loadProducts(); }, 200);
    });
    $('#shopSizeSelect').addEventListener('change', (e) => { state.filters.size = e.target.value; loadProducts(); });
    $('#shopSortSelect').addEventListener('change', (e) => { state.filters.sort = e.target.value; loadProducts(); });
    $('#resetFiltersBtn').addEventListener('click', () => {
      state.filters = { category: 'all', q: '', size: '', sort: 'featured' };
      $('#shopSearchInput').value = '';
      $('#shopSizeSelect').value = '';
      $('#shopSortSelect').value = 'featured';
      syncCategoryTabs();
      loadProducts();
    });

    // Global Search overlay
    $('#openSearchBtn').addEventListener('click', () => {
      $('#searchOverlay').classList.add('open');
      setTimeout(() => $('#globalSearchInput').focus(), 80);
    });
    $('#closeSearchBtn').addEventListener('click', () => $('#searchOverlay').classList.remove('open'));
    $('#searchOverlay').addEventListener('click', (e) => { if (e.target.id === 'searchOverlay') $('#searchOverlay').classList.remove('open'); });
    $('#globalSearchInput').addEventListener('input', async (e) => {
      const q = e.target.value.trim();
      const box = $('#searchResults');
      if (!q) { box.innerHTML = ''; return; }
      const res = await FZ_API.products({ q });
      if (!res.products?.length) { box.innerHTML = `<div style="padding:18px;color:var(--muted)">No matches for "${esc(q)}"</div>`; return; }
      box.innerHTML = res.products.slice(0, 6).map((p) => `
        <div class="search-item" data-s-slug="${esc(p.slug)}">
          <img src="${esc(p.image_url)}" alt="${esc(p.name)}" />
          <div><strong>${esc(p.name)}</strong><br/><small style="color:var(--muted)">${esc(p.category_name)} · ${inr(p.base_price)}</small></div>
        </div>
      `).join('');
      box.querySelectorAll('[data-s-slug]').forEach((el) => el.addEventListener('click', () => {
        $('#searchOverlay').classList.remove('open');
        openProductDetail(el.dataset.sSlug);
      }));
    });

    // Checkout Payment Radio highlight
    $$('input[name="payment_method"]').forEach((r) => r.addEventListener('change', () => {
      $('#payOptCod').classList.toggle('selected', r.value === 'cod' && r.checked);
      $('#payOptRazorpay').classList.toggle('selected', r.value === 'razorpay' && r.checked);
    }));

    // Coupon apply
    $('#applyCouponBtn').addEventListener('click', async () => {
      const code = $('#coCouponInput').value.trim();
      const msgEl = $('#couponMsg');
      if (!code) return;
      try {
        const res = await FZ_API.validateCoupon(code, state.cart.subtotal || 0);
        state.appliedCoupon = res;
        msgEl.style.color = 'var(--success)';
        msgEl.textContent = `✓ Coupon ${res.code} applied! You save ${inr(res.discount_amount)}.`;
        updateCheckoutTotals();
      } catch (err) {
        state.appliedCoupon = null;
        msgEl.style.color = 'var(--danger)';
        msgEl.textContent = err.message;
        updateCheckoutTotals();
      }
    });

    $('#checkoutForm').addEventListener('submit', submitCheckout);

    $('#trackByOrderForm').addEventListener('submit', (e) => {
      e.preventDefault();
      lookupOrder($('#trackOrderInput').value.trim(), $('#trackOrderPhoneInput').value.trim());
    });
    $('#trackByPhoneForm').addEventListener('submit', (e) => {
      e.preventDefault();
      lookupHistory($('#historyPhoneInput').value.trim());
    });
  }

  /* ---------------- Init ---------------- */
  async function init() {
    runIntro();
    bindEvents();
    try {
      const [boot, cartRes] = await Promise.all([FZ_API.bootstrap(), FZ_API.getCart()]);
      state.store = boot.store || {};
      state.categories = boot.categories || [];
      state.banners = boot.banners || [];
      state.offers = boot.offers || [];
      state.integrations = boot.integrations || state.integrations;
      state.cart = cartRes.cart || state.cart;

      applyStoreData();
      renderCategories();
      renderOffers();
      renderCartUI();
      $('#wishlistCount').textContent = state.wishlist.length;
      await loadProducts();
    } catch (err) {
      toast('Could not load store data. Is the backend server running?', 'err');
      console.error(err);
    }
  }

  init();
})();
