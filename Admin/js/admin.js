/* FashionZone 04 – 11-Module Admin Control Center */
(() => {
  const state = {
    admin: null,
    integrations: {},
    tab: 'dashboard',
    categories: [],
    products: [],
    reportDays: 30,
    variantProductFilter: '',
  };

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function toast(msg, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = msg;
    $('#toastStack').appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  function openModal(title, bodyHtml, opts = {}) {
    $('#modalTitle').textContent = title;
    $('#modalBody').innerHTML = bodyHtml;
    const box = $('#adminModalBox');
    if (box) box.classList.toggle('lg', Boolean(opts.large));
    $('#adminModalBg').classList.remove('hidden');
  }
  function closeModal() {
    $('#adminModalBg').classList.add('hidden');
    const box = $('#adminModalBox');
    if (box) box.classList.remove('lg');
    $('#modalBody').innerHTML = '';
  }

  function confirmDialog(title, text, opts = {}) {
    return new Promise((resolve) => {
      $('#confirmTitle').textContent = title;
      $('#confirmText').textContent = text;
      const extra = $('#confirmExtra');
      const cb = $('#confirmCheckbox');
      const cbLabel = $('#confirmCheckboxLabel');
      const okBtn = $('#confirmOkBtn');
      const hasCheckbox = Boolean(opts.checkboxLabel && extra && cb && cbLabel);
      if (extra) extra.classList.toggle('hidden', !hasCheckbox);
      if (hasCheckbox) {
        cb.checked = Boolean(opts.checkboxDefault);
        cbLabel.textContent = opts.checkboxLabel;
      }
      if (okBtn) okBtn.textContent = opts.okLabel || 'Confirm';
      const bg = $('#confirmModalBg');
      bg.classList.remove('hidden');
      const done = (val) => {
        bg.classList.add('hidden');
        $('#confirmOkBtn').onclick = null;
        $('#confirmCancelBtn').onclick = null;
        $('#confirmCancelX').onclick = null;
        if (okBtn) okBtn.textContent = 'Confirm';
        if (hasCheckbox) resolve({ confirmed: val, checked: cb.checked });
        else resolve(val);
      };
      $('#confirmOkBtn').onclick = () => done(true);
      $('#confirmCancelBtn').onclick = () => done(false);
      $('#confirmCancelX').onclick = () => done(false);
    });
  }

  function statusPill(status) {
    const s = String(status || '').toLowerCase();
    const map = { delivered: 'ok', paid: 'ok', confirmed: 'info', processing: 'info', shipped: 'warn', placed: 'warn', pending: 'warn', cancelled: 'err', failed: 'err' };
    return `<span class="pill ${map[s] || 'info'}">${esc(status)}</span>`;
  }

  function fileToDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  function bindImageUpload(fileInputId, targetUrlInputId) {
    const fi = document.getElementById(fileInputId);
    if (!fi) return;
    fi.addEventListener('change', async () => {
      const file = fi.files?.[0];
      if (!file) return;
      try {
        const dataUrl = await fileToDataUrl(file);
        const res = await ADMIN_API.uploadImage(file.name, dataUrl);
        document.getElementById(targetUrlInputId).value = res.url;
        toast('Image uploaded successfully!', 'ok');
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  /* ---------------- Auth Flow ---------------- */
  function showLogin() {
    $('#loginScreen').classList.remove('hidden');
    $('#adminShell').classList.add('hidden');
  }
  function showShell() {
    $('#loginScreen').classList.add('hidden');
    $('#adminShell').classList.remove('hidden');
    $('#adminName').textContent = state.admin?.name || 'Admin';
    $('#adminEmail').textContent = state.admin?.email || '';
    const rzp = state.integrations?.razorpay?.configured;
    const sr = state.integrations?.shiprocket?.configured;
    $('#topbarBadges').innerHTML = `
      <span class="pill ${rzp ? 'ok' : 'warn'}">Razorpay: ${rzp ? 'Configured' : 'Not Configured'}</span>
      <span class="pill ${sr ? 'ok' : 'warn'}">Shiprocket: ${sr ? 'Configured' : 'Not Configured'}</span>
    `;
  }

  async function tryRestoreSession() {
    try {
      const me = await ADMIN_API.me();
      state.admin = me.admin;
      state.integrations = me.integrations || {};
      showShell();
      loadTab('dashboard');
    } catch {
      showLogin();
    }
  }

  /* ---------------- Tab Router ---------------- */
  const TAB_META = {
    dashboard: ['Dashboard', 'Real-time store sales, orders & inventory overview'],
    products: ['Products Catalog', 'Add, edit, delete & publish menswear products'],
    categories: ['Categories', 'Organize collections shown on the storefront'],
    variants: ['Product Variants', 'Manage sizes, colours, SKUs & variant pricing'],
    inventory: ['Inventory & Stock', 'Quick stock adjustments and low-stock monitoring'],
    orders: ['Orders Management', 'Confirm, process, ship, deliver & cancel orders'],
    customers: ['Customers', 'Customer records & lifetime order history'],
    coupons: ['Coupons & Offers', 'Create percentage or flat discount codes'],
    banners: ['Homepage Banners', 'Manage hero, campaign & promo banners'],
    reports: ['Sales & Order Reports', 'Revenue analytics, city breakdown & CSV export'],
    settings: ['Store Settings & Backup', 'Brand info, shipping thresholds & database backup'],
  };

  async function loadTab(tab) {
    state.tab = tab;
    $('#sidebar').classList.remove('open');
    $$('#sideNav button').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
    const [title, sub] = TAB_META[tab] || ['Admin', ''];
    $('#pageTitle').textContent = title;
    $('#pageSubtitle').textContent = sub;
    const ws = $('#workspace');
    ws.innerHTML = `<p style="color:var(--muted)">Loading ${esc(title)}...</p>`;
    try {
      if (tab === 'dashboard') await renderDashboard(ws);
      else if (tab === 'products') await renderProducts(ws);
      else if (tab === 'categories') await renderCategories(ws);
      else if (tab === 'variants') await renderVariants(ws);
      else if (tab === 'inventory') await renderInventory(ws);
      else if (tab === 'orders') await renderOrders(ws);
      else if (tab === 'customers') await renderCustomers(ws);
      else if (tab === 'coupons') await renderCoupons(ws);
      else if (tab === 'banners') await renderBanners(ws);
      else if (tab === 'reports') await renderReports(ws);
      else if (tab === 'settings') await renderSettings(ws);
    } catch (err) {
      if (err.status === 401) { showLogin(); return; }
      ws.innerHTML = `<div class="alert-err">${esc(err.message)}</div>`;
    }
  }

  /* ---------------- SVG Line/Bar Chart Helper ---------------- */
  function salesChartSvg(daily) {
    if (!daily?.length) return `<p style="color:var(--muted);padding:32px 0;text-align:center">No orders recorded in this window yet.</p>`;
    const w = 640, h = 190, pad = 28;
    const maxVal = Math.max(...daily.map((d) => Number(d.revenue || 0)), 100);
    const step = daily.length > 1 ? (w - pad * 2) / (daily.length - 1) : 0;
    const pts = daily.map((d, i) => {
      const x = pad + (daily.length > 1 ? i * step : (w - pad * 2) / 2);
      const y = h - pad - ((Number(d.revenue || 0) / maxVal) * (h - pad * 2));
      return { x, y, d };
    });
    const linePath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const areaPath = pts.length > 1 ? `${linePath} L${pts[pts.length - 1].x},${h - pad} L${pts[0].x},${h - pad} Z` : '';
    return `
      <svg class="chart-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
        <defs>
          <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#4f7fae" stop-opacity="0.45"/>
            <stop offset="100%" stop-color="#4f7fae" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        <line x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}" stroke="#21304a"/>
        ${areaPath ? `<path d="${areaPath}" fill="url(#areaGrad)"/>` : ''}
        <path d="${linePath}" fill="none" stroke="#6ba0d6" stroke-width="2.5"/>
        ${pts.map((p) => `<circle cx="${p.x}" cy="${p.y}" r="4" fill="#eef2f8" stroke="#4f7fae" stroke-width="2"><title>${p.d.day}: ${inr(p.d.revenue)} (${p.d.orders} orders)</title></circle>`).join('')}
      </svg>
      <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--subtle);margin-top:4px;padding:0 12px">
        <span>${esc(daily[0].day)}</span><span>${esc(daily[daily.length - 1].day)}</span>
      </div>
    `;
  }

  /* ---------------- 1. DASHBOARD ---------------- */
  async function renderDashboard(ws) {
    const data = await ADMIN_API.dashboard();
    const k = data.kpis;
    ws.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card"><small>Total Revenue</small><strong>${inr(k.total_revenue)}</strong><span>Today: ${inr(k.today_revenue)}</span></div>
        <div class="kpi-card"><small>Total Orders</small><strong>${k.total_orders}</strong><span>${k.pending_orders} pending action</span></div>
        <div class="kpi-card"><small>Active Products</small><strong>${k.total_products}</strong><span>${k.total_variants} size/color SKUs</span></div>
        <div class="kpi-card"><small>Customers</small><strong>${k.total_customers}</strong><span style="color:${k.low_stock_count ? 'var(--warn)' : 'var(--ok)'}">${k.low_stock_count} low-stock SKUs</span></div>
      </div>

      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><h3>Revenue Trend (Last 14 Days)</h3><button class="btn-secondary btn-sm" id="dashGoReports">Full Reports →</button></div>
          ${salesChartSvg(data.daily_sales)}
        </div>
        <div class="panel">
          <div class="panel-head"><h3>Quick Operations</h3></div>
          <div style="display:grid;gap:10px">
            <button class="btn-primary" id="qaAddProd">+ Add New Product</button>
            <button class="btn-secondary" id="qaOrders">Manage Orders (${k.pending_orders})</button>
            <button class="btn-secondary" id="qaInv">Restock Low Inventory (${k.low_stock_count})</button>
            <button class="btn-secondary" id="qaBackup">Create Database Backup</button>
          </div>
          <div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted)">
            <div><strong>Razorpay:</strong> ${data.integrations.razorpay.configured ? 'Live/Test Ready' : 'Not Configured (COD Active)'}</div>
            <div><strong>Shiprocket:</strong> ${data.integrations.shiprocket.configured ? 'Connected' : 'Not Configured (Manual AWB Active)'}</div>
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><h3>Recent Orders</h3><button class="btn-secondary btn-sm" id="dashAllOrders">View All</button></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Order</th><th>Customer</th><th>City</th><th>Total</th><th>Status</th></tr></thead>
              <tbody>
                ${data.recent_orders.map((o) => `
                  <tr>
                    <td><code>${esc(o.order_number)}</code></td>
                    <td>${esc(o.customer_name)}<br/><small style="color:var(--subtle)">${esc(o.customer_phone)}</small></td>
                    <td>${esc(o.city)}</td>
                    <td><strong>${inr(o.total_amount)}</strong></td>
                    <td>${statusPill(o.order_status)}</td>
                  </tr>
                `).join('') || '<tr><td colspan="5" style="color:var(--muted)">No orders yet.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head"><h3>Low Stock Alerts (≤ 5)</h3></div>
          <div style="display:grid;gap:8px">
            ${data.low_stock_items.map((v) => `
              <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;background:var(--card-2);border-radius:6px;font-size:12.5px">
                <div><strong>${esc(v.product_name)}</strong><br/><small style="color:var(--muted)">${esc(v.color_name)} / ${esc(v.size)} · ${esc(v.sku)}</small></div>
                <span class="pill ${v.stock === 0 ? 'err' : 'warn'}">${v.stock} left</span>
              </div>
            `).join('') || '<p style="color:var(--ok);font-size:13px">All variants are well stocked!</p>'}
          </div>
        </div>
      </div>
    `;
    $('#dashGoReports').onclick = () => loadTab('reports');
    $('#dashAllOrders').onclick = () => loadTab('orders');
    $('#qaOrders').onclick = () => loadTab('orders');
    $('#qaInv').onclick = () => loadTab('inventory');
    $('#qaAddProd').onclick = async () => {
      await loadTab('products');
      openProductForm(null);
    };
    $('#qaBackup').onclick = async () => {
      try {
        const res = await ADMIN_API.createBackup();
        toast(`Backup saved: ${res.file}`, 'ok');
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- 2. PRODUCTS ---------------- */
  async function renderProducts(ws) {
    const [pRes, cRes] = await Promise.all([ADMIN_API.products(), ADMIN_API.categories()]);
    state.products = pRes.products || [];
    state.categories = cRes.categories || [];
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <h3>Store Catalog (${state.products.length} Products)</h3>
          <button class="btn-primary" id="addProdBtn">+ Add Product</button>
        </div>
        <div class="prod-grid">
          ${state.products.map((p) => `
            <div class="prod-card">
              <img src="${esc(p.image_url)}" alt="${esc(p.name)}" />
              <div class="prod-card-body">
                <div style="display:flex;justify-content:space-between;align-items:center">
                  <small>${esc(p.category_name || 'Uncategorized')}</small>
                  ${p.is_active ? '<span class="pill ok">Live</span>' : '<span class="pill err">Hidden</span>'}
                </div>
                <strong>${esc(p.name)}</strong>
                <div><strong>${inr(p.base_price)}</strong> <small style="text-decoration:line-through">${inr(p.mrp)}</small></div>
                <small>Stock: ${p.total_stock} · ${p.variants.length} variants</small>
                <div class="prod-card-actions">
                  <button class="btn-secondary btn-sm" data-ep="${p.id}">Edit</button>
                  <button class="btn-secondary btn-sm" data-vp="${p.id}">Variants</button>
                  <button class="btn-danger btn-sm" data-dp="${p.id}">Delete</button>
                </div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `;
    $('#addProdBtn').onclick = () => openProductForm(null);
    ws.querySelectorAll('[data-ep]').forEach((b) => b.onclick = () => openProductForm(state.products.find((x) => x.id === Number(b.dataset.ep))));
    ws.querySelectorAll('[data-vp]').forEach((b) => b.onclick = () => {
      state.variantProductFilter = String(b.dataset.vp);
      loadTab('variants');
    });
    ws.querySelectorAll('[data-dp]').forEach((b) => b.onclick = async () => {
      const ok = await confirmDialog('Delete Product?', 'This will permanently delete the product and all its size/colour variants.');
      if (!ok) return;
      await ADMIN_API.deleteProduct(Number(b.dataset.dp));
      toast('Product deleted.', 'ok');
      renderProducts(ws);
    });
  }

  function openProductForm(prod) {
    const isEdit = Boolean(prod);
    const catOptions = state.categories.map((c) => `<option value="${c.id}" ${prod?.category_id === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('');
    const STD_SIZES = ['S', 'M', 'L', 'XL', 'XXL'];

    // Build initial gallery list (no fake black tee placeholder when creating a new product)
    const gallery = [];
    const pushGallery = (u) => {
      const clean = String(u || '').trim();
      if (clean && !gallery.includes(clean)) gallery.push(clean);
    };
    if (isEdit && prod?.image_url) pushGallery(prod.image_url);
    if (isEdit) (prod?.gallery || []).forEach(pushGallery);
    let primaryImg = isEdit ? (prod?.image_url || gallery[0] || '') : '';

    // Build initial colour groups from existing variants (or 1 default group when creating new product)
    const colorGroups = [];
    if (isEdit && Array.isArray(prod?.variants) && prod.variants.length) {
      const byColor = new Map();
      prod.variants.forEach((v) => {
        const key = String(v.color_name || 'Black').trim();
        if (!byColor.has(key)) {
          byColor.set(key, {
            color_name: key,
            color_hex: v.color_hex || '#151919',
            image_url: v.image_url || '',
            sizes: [],
          });
        }
        byColor.get(key).sizes.push({
          id: v.id,
          size: v.size,
          stock: Number(v.stock ?? 0),
          price_override: v.price_override ?? '',
          sku: v.sku || '',
          is_active: v.is_active !== 0,
        });
      });
      byColor.forEach((g) => colorGroups.push(g));
    } else if (!isEdit) {
      colorGroups.push({
        color_name: 'Obsidian Black',
        color_hex: '#141619',
        image_url: '',
        sizes: ['S', 'M', 'L', 'XL'].map((s) => ({ id: null, size: s, stock: 10, price_override: '', sku: '', is_active: true })),
      });
    }

    openModal(isEdit ? `Edit: ${prod.name}` : 'Add New Product', `
      <form id="prodForm">
        <div class="form-grid">
          <div class="field span-2"><label>Product Name *</label><input name="name" required value="${esc(prod?.name || '')}" /></div>
          <div class="field"><label>Category</label><select name="category_id"><option value="">None</option>${catOptions}</select></div>
          <div class="field"><label>SKU Prefix</label><input name="sku_prefix" value="${esc(prod?.sku_prefix || '')}" placeholder="FZ-TEE-09" /></div>
          <div class="field"><label>Selling Price (₹) *</label><input name="base_price" type="number" required min="1" value="${esc(prod?.base_price || '')}" /></div>
          <div class="field"><label>MRP (₹) *</label><input name="mrp" type="number" required min="1" value="${esc(prod?.mrp || '')}" /></div>
          <div class="field span-2"><label>Short Description</label><input name="short_description" value="${esc(prod?.short_description || '')}" /></div>
          <div class="field span-2"><label>Full Description</label><textarea name="description" rows="2">${esc(prod?.description || '')}</textarea></div>
          <div class="field"><label>Fabric &amp; Care</label><input name="fabric_care" value="${esc(prod?.fabric_care || '')}" /></div>
          <div class="field"><label>Fit Note</label><input name="fit_note" value="${esc(prod?.fit_note || '')}" /></div>
          <div class="field span-2"><label>Tags (comma separated)</label><input name="tags" value="${esc((prod?.tags || []).join(', '))}" placeholder="Drop 01, New, Streetwear" /></div>
        </div>

        <div class="builder-section">
          <div class="builder-head">
            <div>
              <h4>Product Gallery Photos (Multiple Images)</h4>
              <small>Upload multiple photos at once, then pick which <strong>Colour</strong> belongs to each photo using the dropdown on the photo. Click ★ Primary for the main card image.</small>
            </div>
            <label class="btn-secondary btn-sm" style="cursor:pointer;">
              + Upload Photos
              <input id="pfGalleryFiles" type="file" accept="image/png,image/jpeg,image/webp" multiple style="display:none" />
            </label>
          </div>
          <div class="upload-row">
            <input id="pfGalleryUrlInput" type="text" placeholder="Paste image URL (/assets/uploads/... or https://...)" style="flex:1;height:36px;background:var(--bg);border:1px solid var(--line-2);border-radius:6px;padding:0 10px;color:var(--text)" />
            <button type="button" class="btn-secondary btn-sm" id="pfGalleryAddUrl">Add URL</button>
          </div>
          <div class="gallery-grid" id="pfGalleryGrid"></div>
        </div>

        <div class="builder-section">
          <div class="builder-head">
            <div>
              <h4>Colours, Photos &amp; Size Variants</h4>
              <small>Add each colour with its own photo, pick sizes (S–XXL or custom), and set stock &amp; optional price override.</small>
            </div>
            <button type="button" class="btn-primary btn-sm" id="pfAddColorBtn">+ Add Colour</button>
          </div>
          <div class="color-group-list" id="pfColorGroups"></div>
        </div>

        <div class="check-row" style="margin-top:14px">
          <label><input type="checkbox" name="is_active" ${!prod || prod.is_active ? 'checked' : ''} /> Active on Store</label>
          <label><input type="checkbox" name="is_featured" ${prod?.is_featured ? 'checked' : ''} /> Featured</label>
          <label><input type="checkbox" name="is_new_arrival" ${!prod || prod.is_new_arrival ? 'checked' : ''} /> New Arrival</label>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:16px">
          <button type="button" class="btn-secondary" id="cancelProdModal">Cancel</button>
          <button type="submit" class="btn-primary">${isEdit ? 'Save Changes' : 'Create Product'}</button>
        </div>
      </form>
    `, { large: true });

    const renderGallery = () => {
      const grid = $('#pfGalleryGrid');
      if (!grid) return;
      if (!gallery.length) {
        grid.innerHTML = '<small style="color:var(--muted)">No gallery photos added yet.</small>';
        return;
      }
      if (!gallery.includes(primaryImg)) primaryImg = gallery[0];
      grid.innerHTML = gallery.map((url, idx) => {
        const matchedIdx = colorGroups.findIndex((g) => String(g.image_url || '').trim() === url);
        const matchedGroup = matchedIdx >= 0 ? colorGroups[matchedIdx] : null;
        const badgeHtml = matchedGroup
          ? `<span class="gallery-color-badge"><i style="background:${esc(matchedGroup.color_hex || '#151919')}"></i>${esc(matchedGroup.color_name || 'Colour')}</span>`
          : '';
        const colorOpts = colorGroups.map((g, gi) =>
          `<option value="${gi}" ${matchedIdx === gi ? 'selected' : ''}>${esc(g.color_name || `Colour ${gi + 1}`)}</option>`
        ).join('');
        return `
          <div class="gallery-tile ${url === primaryImg ? 'primary' : ''}">
            ${badgeHtml}
            <img src="${esc(url)}" alt="Photo ${idx + 1}" />
            <select class="gallery-color-select" data-gassign="${idx}" title="Assign this photo to a colour">
              <option value="">All / Unassigned</option>
              ${colorOpts}
              <option value="__new__">+ New Colour...</option>
            </select>
            <div class="gallery-tile-actions">
              <button type="button" class="${url === primaryImg ? 'is-primary' : ''}" data-gprim="${idx}">${url === primaryImg ? '★ Primary' : 'Set Main'}</button>
              <button type="button" class="rm" data-grm="${idx}" title="Remove">✕</button>
            </div>
          </div>
        `;
      }).join('');

      grid.querySelectorAll('[data-gassign]').forEach((sel) => sel.onchange = () => {
        const photoIdx = Number(sel.dataset.gassign);
        const url = gallery[photoIdx];
        const val = sel.value;
        // Clear previous colour assignment for this exact URL if unassigning or switching
        if (val === '') {
          colorGroups.forEach((g) => {
            if (String(g.image_url || '').trim() === url) g.image_url = '';
          });
          toast('Photo unassigned from colour.', 'ok');
        } else if (val === '__new__') {
          colorGroups.push({
            color_name: `Colour ${colorGroups.length + 1}`,
            color_hex: '#4f7fae',
            image_url: url,
            sizes: ['S', 'M', 'L', 'XL'].map((s) => ({ id: null, size: s, stock: 10, price_override: '', sku: '', is_active: true })),
          });
          toast('New colour added with this photo — rename it below!', 'ok');
        } else {
          const gi = Number(val);
          if (colorGroups[gi]) {
            colorGroups[gi].image_url = url;
            toast(`Assigned photo to "${colorGroups[gi].color_name || 'Colour'}"!`, 'ok');
          }
        }
        renderGallery();
        renderColorGroups();
      });
      grid.querySelectorAll('[data-gprim]').forEach((b) => b.onclick = () => {
        primaryImg = gallery[Number(b.dataset.gprim)];
        renderGallery();
      });
      grid.querySelectorAll('[data-grm]').forEach((b) => b.onclick = () => {
        const idx = Number(b.dataset.grm);
        const removed = gallery.splice(idx, 1)[0];
        if (removed === primaryImg) primaryImg = gallery[0] || '';
        colorGroups.forEach((g) => {
          if (String(g.image_url || '').trim() === removed) g.image_url = '';
        });
        renderGallery();
        renderColorGroups();
      });
    };

    const renderColorGroups = () => {
      const wrap = $('#pfColorGroups');
      if (!wrap) return;
      if (!colorGroups.length) {
        wrap.innerHTML = '<p style="color:var(--muted);font-size:13px">No colours added. Click <strong>+ Add Colour</strong> to add sizes &amp; stock.</p>';
        return;
      }
      wrap.innerHTML = colorGroups.map((g, gi) => {
        const activeSizes = g.sizes.map((s) => s.size.toUpperCase());
        return `
          <div class="color-group-card" data-gi="${gi}">
            <div class="color-group-top">
              <div class="field"><label>Colour Name *</label><input type="text" data-gfield="color_name" value="${esc(g.color_name)}" placeholder="e.g. Navy Blue" required /></div>
              <div class="field"><label>Hex</label><input type="color" data-gfield="color_hex" value="${esc(g.color_hex || '#151919')}" style="height:38px;padding:3px" /></div>
              <div class="field">
                <label>Colour Photo (optional)</label>
                <div class="color-photo-wrap">
                  <img class="color-photo-prev" src="${esc(g.image_url || primaryImg || '/assets/images/prod_oversized_tee.jpg')}" alt="" />
                  <input type="text" data-gfield="image_url" value="${esc(g.image_url || '')}" placeholder="Uses primary photo if blank" style="flex:1;min-width:120px" />
                  <label class="btn-secondary btn-sm" style="cursor:pointer;white-space:nowrap;">
                    Upload
                    <input type="file" accept="image/png,image/jpeg,image/webp" data-gupload="${gi}" style="display:none" />
                  </label>
                </div>
              </div>
              <button type="button" class="btn-danger btn-sm" data-gdel="${gi}">Remove</button>
            </div>

            <div class="size-chip-row">
              <small style="color:var(--muted);margin-right:4px">Sizes:</small>
              ${STD_SIZES.map((sz) => `<button type="button" class="size-chip-btn ${activeSizes.includes(sz) ? 'active' : ''}" data-gtoggle="${sz}">${sz}</button>`).join('')}
              <input type="text" data-gcustom-sz placeholder="Custom (e.g. 32)" style="width:110px;height:28px;background:var(--bg);border:1px solid var(--line-2);border-radius:4px;padding:0 7px;color:var(--text);font-size:11.5px" />
              <button type="button" class="btn-secondary btn-sm" data-gadd-custom>+ Size</button>
            </div>

            <table class="size-table">
              <thead><tr><th style="width:76px">Size</th><th style="width:92px">Stock Qty</th><th style="width:120px">Price Override (₹)</th><th>SKU (optional)</th><th style="width:42px"></th></tr></thead>
              <tbody>
                ${g.sizes.map((sr, si) => `
                  <tr data-si="${si}">
                    <td><strong>${esc(sr.size)}</strong></td>
                    <td><input type="number" min="0" data-sfield="stock" value="${esc(sr.stock)}" /></td>
                    <td><input type="number" min="1" data-sfield="price_override" value="${esc(sr.price_override)}" placeholder="Base price" /></td>
                    <td><input type="text" data-sfield="sku" value="${esc(sr.sku)}" placeholder="Auto-generated" /></td>
                    <td><button type="button" class="icon-x" data-sdel="${si}" title="Remove size" style="font-size:14px">✕</button></td>
                  </tr>
                `).join('') || '<tr><td colspan="5" style="color:var(--muted);padding:8px 6px">Click size buttons above to add sizes for this colour.</td></tr>'}
              </tbody>
            </table>
          </div>
        `;
      }).join('');

      wrap.querySelectorAll('.color-group-card').forEach((card) => {
        const gi = Number(card.dataset.gi);
        const g = colorGroups[gi];

        card.querySelectorAll('[data-gfield]').forEach((inp) => {
          inp.addEventListener('input', () => {
            g[inp.dataset.gfield] = inp.value;
            if (inp.dataset.gfield === 'image_url') {
              const prev = card.querySelector('.color-photo-prev');
              if (prev) prev.src = inp.value.trim() || primaryImg || '/assets/images/prod_oversized_tee.jpg';
            }
            if (inp.dataset.gfield === 'color_name' || inp.dataset.gfield === 'color_hex') {
              renderGallery();
            }
          });
        });

        card.querySelector('[data-gupload]')?.addEventListener('change', async (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          try {
            const dataUrl = await fileToDataUrl(file);
            const res = await ADMIN_API.uploadImage(file.name, dataUrl);
            g.image_url = res.url;
            pushGallery(res.url);
            renderGallery();
            renderColorGroups();
            toast(`Photo uploaded for ${g.color_name || 'colour'}!`, 'ok');
          } catch (err) { toast(err.message, 'err'); }
        });

        card.querySelector('[data-gdel]')?.addEventListener('click', () => {
          colorGroups.splice(gi, 1);
          renderColorGroups();
        });

        card.querySelectorAll('[data-gtoggle]').forEach((btn) => {
          btn.addEventListener('click', () => {
            const sz = btn.dataset.gtoggle;
            const idx = g.sizes.findIndex((s) => s.size.toUpperCase() === sz);
            if (idx >= 0) g.sizes.splice(idx, 1);
            else g.sizes.push({ id: null, size: sz, stock: 10, price_override: '', sku: '', is_active: true });
            renderColorGroups();
          });
        });

        card.querySelector('[data-gadd-custom]')?.addEventListener('click', () => {
          const inp = card.querySelector('[data-gcustom-sz]');
          const sz = String(inp?.value || '').trim().toUpperCase();
          if (!sz) return;
          if (!g.sizes.some((s) => s.size.toUpperCase() === sz)) {
            g.sizes.push({ id: null, size: sz, stock: 10, price_override: '', sku: '', is_active: true });
          }
          renderColorGroups();
        });

        card.querySelectorAll('[data-sfield]').forEach((inp) => {
          inp.addEventListener('input', () => {
            const si = Number(inp.closest('tr').dataset.si);
            g.sizes[si][inp.dataset.sfield] = inp.value;
          });
        });

        card.querySelectorAll('[data-sdel]').forEach((btn) => {
          btn.addEventListener('click', () => {
            g.sizes.splice(Number(btn.dataset.sdel), 1);
            renderColorGroups();
          });
        });
      });
    };

    renderGallery();
    renderColorGroups();

    $('#pfGalleryFiles').addEventListener('change', async (e) => {
      const files = Array.from(e.target.files || []);
      if (!files.length) return;
      let uploaded = 0;
      for (const file of files) {
        try {
          const dataUrl = await fileToDataUrl(file);
          const res = await ADMIN_API.uploadImage(file.name, dataUrl);
          pushGallery(res.url);
          if (!primaryImg) primaryImg = res.url;
          uploaded += 1;
        } catch (err) {
          toast(`${file.name}: ${err.message}`, 'err');
        }
      }
      e.target.value = '';
      if (uploaded) {
        toast(`${uploaded} photo(s) uploaded!`, 'ok');
        renderGallery();
      }
    });

    $('#pfGalleryAddUrl').onclick = () => {
      const inp = $('#pfGalleryUrlInput');
      const url = inp.value.trim();
      if (!url) return;
      pushGallery(url);
      if (!primaryImg) primaryImg = url;
      inp.value = '';
      renderGallery();
    };

    $('#pfAddColorBtn').onclick = () => {
      colorGroups.push({
        color_name: '',
        color_hex: '#4f7fae',
        image_url: '',
        sizes: ['S', 'M', 'L', 'XL'].map((s) => ({ id: null, size: s, stock: 10, price_override: '', sku: '', is_active: true })),
      });
      renderColorGroups();
    };

    $('#cancelProdModal').onclick = closeModal;
    $('#prodForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);

      const flatVariants = [];
      for (const g of colorGroups) {
        const cname = String(g.color_name || '').trim();
        if (!cname) {
          toast('Please enter a Colour Name for every colour group.', 'err');
          return;
        }
        if (g.image_url) pushGallery(g.image_url);
        for (const s of g.sizes) {
          flatVariants.push({
            id: s.id || undefined,
            size: s.size,
            color_name: cname,
            color_hex: g.color_hex || '#151919',
            stock: Number(s.stock || 0),
            price_override: s.price_override === '' || s.price_override === null ? null : Number(s.price_override),
            sku: String(s.sku || '').trim(),
            image_url: String(g.image_url || '').trim(),
            is_active: s.is_active !== false,
          });
        }
      }
      if (!flatVariants.length) {
        toast('Please add at least one Colour & Size variant.', 'err');
        return;
      }

      const finalPrimary = primaryImg || gallery[0] || '/assets/images/prod_oversized_tee.jpg';
      if (!gallery.includes(finalPrimary)) gallery.unshift(finalPrimary);

      const payload = {
        name: fd.get('name'),
        category_id: fd.get('category_id') || null,
        sku_prefix: fd.get('sku_prefix'),
        base_price: Number(fd.get('base_price')),
        mrp: Number(fd.get('mrp')),
        image_url: finalPrimary,
        gallery,
        variants: flatVariants,
        sync_variants: true,
        short_description: fd.get('short_description'),
        description: fd.get('description'),
        fabric_care: fd.get('fabric_care'),
        fit_note: fd.get('fit_note'),
        tags: fd.get('tags'),
        is_active: fd.get('is_active') === 'on',
        is_featured: fd.get('is_featured') === 'on',
        is_new_arrival: fd.get('is_new_arrival') === 'on',
      };
      try {
        if (isEdit) await ADMIN_API.updateProduct(prod.id, payload);
        else await ADMIN_API.createProduct(payload);
        closeModal();
        toast(isEdit ? 'Product, photos & variants updated live!' : 'Product created with colours & variants!', 'ok');
        renderProducts($('#workspace'));
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- 3. CATEGORIES ---------------- */
  async function renderCategories(ws) {
    const res = await ADMIN_API.categories();
    state.categories = res.categories || [];
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Categories (${state.categories.length})</h3><button class="btn-primary" id="addCatBtn">+ Add Category</button></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Image</th><th>Name</th><th>Slug</th><th>Products</th><th>Order</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${state.categories.map((c) => `
                <tr>
                  <td><img class="thumb-sm" src="${esc(c.image_url || '/assets/images/prod_oversized_tee.jpg')}" /></td>
                  <td><strong>${esc(c.name)}</strong><br/><small style="color:var(--muted)">${esc(c.description)}</small></td>
                  <td><code>${esc(c.slug)}</code></td>
                  <td>${c.product_count}</td>
                  <td>${c.sort_order}</td>
                  <td>${c.is_active ? '<span class="pill ok">Active</span>' : '<span class="pill err">Hidden</span>'}</td>
                  <td>
                    <button class="btn-secondary btn-sm" data-ec="${c.id}">Edit</button>
                    <button class="btn-danger btn-sm" data-dc="${c.id}">Delete</button>
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    $('#addCatBtn').onclick = () => openCategoryForm(null);
    ws.querySelectorAll('[data-ec]').forEach((b) => b.onclick = () => openCategoryForm(state.categories.find((x) => x.id === Number(b.dataset.ec))));
    ws.querySelectorAll('[data-dc]').forEach((b) => b.onclick = async () => {
      if (!(await confirmDialog('Delete Category?', 'Products inside will stay intact as uncategorized.'))) return;
      await ADMIN_API.deleteCategory(Number(b.dataset.dc));
      toast('Category deleted.', 'ok');
      renderCategories(ws);
    });
  }

  function openCategoryForm(cat) {
    openModal(cat ? `Edit Category: ${cat.name}` : 'Create Category', `
      <form id="catForm">
        <div class="form-grid">
          <div class="field span-2"><label>Name *</label><input name="name" required value="${esc(cat?.name || '')}" /></div>
          <div class="field"><label>Sort Order</label><input name="sort_order" type="number" value="${cat?.sort_order ?? 1}" /></div>
          <div class="field"><label>Image URL</label><input name="image_url" value="${esc(cat?.image_url || '/assets/images/prod_oversized_tee.jpg')}" /></div>
          <div class="field span-2"><label>Description</label><textarea name="description" rows="2">${esc(cat?.description || '')}</textarea></div>
        </div>
        <div class="check-row"><label><input type="checkbox" name="is_active" ${!cat || cat.is_active ? 'checked' : ''} /> Visible on Store</label></div>
        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:14px">
          <button type="button" class="btn-secondary" onclick="document.getElementById('modalCloseBtn').click()">Cancel</button>
          <button type="submit" class="btn-primary">${cat ? 'Save' : 'Create'}</button>
        </div>
      </form>
    `);
    $('#catForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const b = { name: fd.get('name'), sort_order: Number(fd.get('sort_order')), image_url: fd.get('image_url'), description: fd.get('description'), is_active: fd.get('is_active') === 'on' };
      try {
        if (cat) await ADMIN_API.updateCategory(cat.id, b); else await ADMIN_API.createCategory(b);
        closeModal(); toast('Category saved!', 'ok'); renderCategories($('#workspace'));
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- 4. VARIANTS ---------------- */
  async function renderVariants(ws) {
    const qs = state.variantProductFilter ? `product_id=${encodeURIComponent(state.variantProductFilter)}` : '';
    const [vRes, pRes] = await Promise.all([ADMIN_API.variants(qs), ADMIN_API.products()]);
    const variants = vRes.variants || [];
    state.products = pRes.products || [];
    const filterOpts = state.products.map((p) => `<option value="${p.id}" ${String(p.id) === String(state.variantProductFilter) ? 'selected' : ''}>${esc(p.name)}</option>`).join('');
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <h3>Product Variants (${variants.length} SKUs)</h3>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <select id="varProdFilter" style="height:34px;background:var(--bg);border:1px solid var(--line-2);border-radius:6px;padding:0 10px;color:var(--text);font-size:12.5px">
              <option value="">All Products</option>
              ${filterOpts}
            </select>
            <button class="btn-primary" id="addVarBtn">+ Add Variant</button>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Photo</th><th>Product</th><th>SKU</th><th>Size</th><th>Colour</th><th>Price</th><th>Stock</th><th>Actions</th></tr></thead>
            <tbody>
              ${variants.map((v) => `
                <tr>
                  <td><img class="thumb-sm" src="${esc(v.image_url || v.product_image || '/assets/images/prod_oversized_tee.jpg')}" alt="" /></td>
                  <td><strong>${esc(v.product_name)}</strong></td>
                  <td><code>${esc(v.sku)}</code></td>
                  <td>${esc(v.size)}</td>
                  <td><span class="color-chip"><i style="background:${esc(v.color_hex)}"></i>${esc(v.color_name)}</span></td>
                  <td>${inr(v.price_override ?? v.base_price)}</td>
                  <td><span class="pill ${v.stock === 0 ? 'err' : v.stock <= 5 ? 'warn' : 'ok'}">${v.stock}</span></td>
                  <td>
                    <div class="act-btns">
                      <button class="btn-secondary btn-sm" data-ev="${v.id}">Edit</button>
                      <button class="btn-danger btn-sm" data-dv="${v.id}">Delete</button>
                    </div>
                  </td>
                </tr>
              `).join('') || '<tr><td colspan="8" style="color:var(--muted)">No variants found for this filter.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    $('#varProdFilter').onchange = (e) => {
      state.variantProductFilter = e.target.value;
      renderVariants(ws);
    };
    $('#addVarBtn').onclick = () => openVariantForm(null);
    ws.querySelectorAll('[data-ev]').forEach((b) => b.onclick = () => openVariantForm(variants.find((x) => x.id === Number(b.dataset.ev))));
    ws.querySelectorAll('[data-dv]').forEach((b) => b.onclick = async () => {
      if (!(await confirmDialog('Delete Variant?', 'Remove this size/colour SKU from inventory?'))) return;
      await ADMIN_API.deleteVariant(Number(b.dataset.dv));
      toast('Variant deleted.', 'ok');
      renderVariants(ws);
    });
  }

  function openVariantForm(v) {
    const defaultPid = v ? String(v.product_id) : String(state.variantProductFilter || '');
    const pOpts = state.products.map((p) => `<option value="${p.id}" ${String(p.id) === defaultPid ? 'selected' : ''}>${esc(p.name)}</option>`).join('');
    openModal(v ? `Edit Variant: ${v.sku}` : 'Add Size/Colour Variant', `
      <form id="varForm">
        <div class="form-grid">
          <div class="field span-2"><label>Product *</label><select name="product_id" ${v ? 'disabled' : ''}>${pOpts}</select></div>
          <div class="field"><label>Size (S, M, L, XL, XXL) *</label><input name="size" required value="${esc(v?.size || 'M')}" /></div>
          <div class="field"><label>Stock Qty *</label><input name="stock" type="number" min="0" required value="${v?.stock ?? 10}" /></div>
          <div class="field"><label>Colour Name *</label><input name="color_name" required value="${esc(v?.color_name || 'Obsidian Black')}" /></div>
          <div class="field"><label>Colour Hex</label><input name="color_hex" type="color" value="${esc(v?.color_hex || '#151919')}" style="height:40px;padding:3px" /></div>
          <div class="field span-2">
            <label>Colour Variant Photo (URL or Upload)</label>
            <div class="upload-row">
              <input id="vfImgUrl" name="image_url" style="flex:1" value="${esc(v?.image_url || '')}" placeholder="Leave blank to use product primary image" />
              <input id="vfImgFile" type="file" accept="image/png,image/jpeg,image/webp" />
            </div>
          </div>
          <div class="field"><label>Custom SKU (optional)</label><input name="sku" value="${esc(v?.sku || '')}" /></div>
          <div class="field"><label>Price Override (₹ optional)</label><input name="price_override" type="number" min="1" value="${v?.price_override ?? ''}" /></div>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:16px">
          <button type="button" class="btn-secondary" onclick="document.getElementById('modalCloseBtn').click()">Cancel</button>
          <button type="submit" class="btn-primary">${v ? 'Save Variant' : 'Create Variant'}</button>
        </div>
      </form>
    `);
    bindImageUpload('vfImgFile', 'vfImgUrl');
    $('#varForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const b = {
        product_id: v ? v.product_id : Number(fd.get('product_id')),
        size: fd.get('size'),
        color_name: fd.get('color_name'),
        color_hex: fd.get('color_hex'),
        image_url: fd.get('image_url'),
        sku: fd.get('sku'),
        stock: Number(fd.get('stock')),
        price_override: fd.get('price_override') || null,
      };
      try {
        if (v) await ADMIN_API.updateVariant(v.id, b); else await ADMIN_API.createVariant(b);
        closeModal(); toast('Variant saved!', 'ok'); renderVariants($('#workspace'));
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- 5. INVENTORY ---------------- */
  async function renderInventory(ws) {
    const res = await ADMIN_API.variants();
    const variants = res.variants || [];
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <h3>Stock Management</h3>
          <div class="toolbar" style="margin:0">
            <label style="font-size:13px;display:flex;gap:6px;align-items:center;cursor:pointer">
              <input type="checkbox" id="invLowOnly" /> Show Low Stock Only (≤ 5)
            </label>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Product</th><th>SKU</th><th>Variant</th><th>Status</th><th>Quick Restock</th></tr></thead>
            <tbody id="invTbody"></tbody>
          </table>
        </div>
      </div>
    `;
    const draw = (lowOnly) => {
      const list = lowOnly ? variants.filter((v) => v.stock <= 5) : variants;
      $('#invTbody').innerHTML = list.map((v) => `
        <tr>
          <td><strong>${esc(v.product_name)}</strong></td>
          <td><code>${esc(v.sku)}</code></td>
          <td>${esc(v.color_name)} / ${esc(v.size)}</td>
          <td><span class="pill ${v.stock === 0 ? 'err' : v.stock <= 5 ? 'warn' : 'ok'}">${v.stock} in stock</span></td>
          <td>
            <div class="stock-quick">
              <button class="btn-secondary btn-sm" data-sdelta="-1" data-vid="${v.id}">-1</button>
              <input type="number" min="0" value="${v.stock}" id="stk-${v.id}" />
              <button class="btn-secondary btn-sm" data-sdelta="5" data-vid="${v.id}">+5</button>
              <button class="btn-primary btn-sm" data-ssave="${v.id}">Save</button>
            </div>
          </td>
        </tr>
      `).join('');
      ws.querySelectorAll('[data-sdelta]').forEach((b) => b.onclick = async () => {
        const vid = Number(b.dataset.vid), d = Number(b.dataset.sdelta);
        const r = await ADMIN_API.updateVariant(vid, { stock_delta: d });
        const item = variants.find((x) => x.id === vid); item.stock = r.variant.stock;
        toast(`Stock updated to ${r.variant.stock}`, 'ok'); draw($('#invLowOnly').checked);
      });
      ws.querySelectorAll('[data-ssave]').forEach((b) => b.onclick = async () => {
        const vid = Number(b.dataset.ssave);
        const val = Number($(`#stk-${vid}`).value);
        const r = await ADMIN_API.updateVariant(vid, { stock: val });
        const item = variants.find((x) => x.id === vid); item.stock = r.variant.stock;
        toast(`Stock saved: ${r.variant.stock}`, 'ok'); draw($('#invLowOnly').checked);
      });
    };
    draw(false);
    $('#invLowOnly').onchange = (e) => draw(e.target.checked);
  }

  /* ---------------- 6. ORDERS ---------------- */
  async function confirmAndDeleteOrder(o, afterFn) {
    const isFinal = o.order_status === 'delivered' || o.order_status === 'cancelled';
    if (isFinal) {
      const ok = await confirmDialog(
        `Delete Order ${o.order_number}?`,
        `This ${o.order_status} order will be permanently removed and customer totals will be recalculated. Stock will NOT be changed.`,
        { okLabel: 'Delete Order' }
      );
      if (!ok) return;
      try {
        await ADMIN_API.deleteOrder(o.id, 'restore_stock=0');
        toast(`Order ${o.order_number} deleted.`, 'ok');
        if (afterFn) afterFn();
      } catch (err) { toast(err.message, 'err'); }
    } else {
      const res = await confirmDialog(
        `Delete Order ${o.order_number}?`,
        `This order (${o.order_status}) will be permanently deleted and customer totals will be recalculated.`,
        {
          checkboxLabel: 'Restore item quantities back to product stock',
          checkboxDefault: !o.stock_restored,
          okLabel: 'Delete Order',
        }
      );
      if (!res.confirmed) return;
      try {
        await ADMIN_API.deleteOrder(o.id, `restore_stock=${res.checked ? '1' : '0'}`);
        toast(`Order ${o.order_number} deleted${res.checked ? ' (stock restored)' : ''}.`, 'ok');
        if (afterFn) afterFn();
      } catch (err) { toast(err.message, 'err'); }
    }
  }

  async function renderOrders(ws) {
    const res = await ADMIN_API.orders();
    const orders = res.orders || [];
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <h3>Orders (${orders.length})</h3>
          <button class="btn-secondary btn-sm" id="expCsvBtn">↓ Export CSV</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Order #</th><th>Customer</th><th>Items</th><th>Total</th><th>Payment</th><th>Status</th><th>Courier / AWB</th><th>Action</th></tr></thead>
            <tbody>
              ${orders.map((o) => {
                const firstImg = o.items?.[0]?.product_image || '/assets/images/prod_oversized_tee.jpg';
                const extraCnt = Math.max(0, (o.items?.length || 0) - 1);
                return `
                <tr>
                  <td><code>${esc(o.order_number)}</code><br/><small style="color:var(--subtle)">${esc(String(o.created_at).slice(0, 16))}</small></td>
                  <td><strong>${esc(o.customer_name)}</strong><br/><small style="color:var(--muted)">${esc(o.customer_phone)} · ${esc(o.city)}</small></td>
                  <td>
                    <div class="ord-thumb-cell">
                      <div class="ord-thumb-stack">
                        <img src="${esc(firstImg)}" alt="Ordered item" />
                        ${extraCnt > 0 ? `<span class="ord-thumb-more">+${extraCnt}</span>` : ''}
                      </div>
                      <span>${o.items.length} item(s)</span>
                    </div>
                  </td>
                  <td><strong>${inr(o.total_amount)}</strong></td>
                  <td>${esc(o.payment_method.toUpperCase())}<br/>${statusPill(o.payment_status)}</td>
                  <td>${statusPill(o.order_status)}</td>
                  <td>${esc(o.courier_name || '—')}<br/><small>${esc(o.awb_code || '')}</small></td>
                  <td>
                    <div class="act-btns">
                      <button class="btn-primary btn-sm" data-manage-ord="${o.id}">Manage</button>
                      <button class="btn-danger btn-sm" data-del-ord="${o.id}">Delete</button>
                    </div>
                  </td>
                </tr>
              `;
              }).join('') || '<tr><td colspan="8" style="color:var(--muted)">No orders yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    $('#expCsvBtn').onclick = downloadCsv;
    ws.querySelectorAll('[data-manage-ord]').forEach((b) => b.onclick = () => openOrderModal(orders.find((x) => x.id === Number(b.dataset.manageOrd))));
    ws.querySelectorAll('[data-del-ord]').forEach((b) => b.onclick = () => {
      const ord = orders.find((x) => x.id === Number(b.dataset.delOrd));
      if (ord) confirmAndDeleteOrder(ord, () => renderOrders(ws));
    });
  }

  function openOrderModal(o) {
    openModal(`Order ${o.order_number}`, `
      <div style="display:grid;gap:12px;font-size:13.5px;margin-bottom:16px">
        <div style="background:var(--card-2);padding:12px;border-radius:6px">
          <strong>${esc(o.customer_name)}</strong> · ${esc(o.customer_phone)} ${o.customer_email ? `· ${esc(o.customer_email)}` : ''}<br/>
          <small style="color:var(--muted)">${esc(o.shipping_address)}${o.landmark ? ', ' + esc(o.landmark) : ''}, ${esc(o.city)}, ${esc(o.state)} - ${esc(o.pincode)}</small>
        </div>
        <div style="border:1px solid var(--line);border-radius:6px;padding:10px 12px">
          ${o.items.map((it) => `
            <div class="ord-item-row">
              <img src="${esc(it.product_image || '/assets/images/prod_oversized_tee.jpg')}" alt="${esc(it.product_name)}" />
              <div class="ord-item-info">
                <strong>${esc(it.product_name)}</strong>
                <small>${esc(it.color_name)} / ${esc(it.size)} · Qty: ${it.quantity} · SKU: <code>${esc(it.sku)}</code></small>
              </div>
              <strong>${inr(it.line_total)}</strong>
            </div>
          `).join('')}
          <div style="display:flex;justify-content:space-between;border-top:1px solid var(--line);margin-top:8px;padding-top:8px"><strong>Total</strong><strong>${inr(o.total_amount)}</strong></div>
        </div>
      </div>

      <form id="ordUpdateForm">
        <div class="form-grid">
          <div class="field">
            <label>Order Status</label>
            <select name="order_status">
              ${['placed', 'confirmed', 'processing', 'shipped', 'delivered', 'cancelled'].map((s) => `<option value="${s}" ${o.order_status === s ? 'selected' : ''}>${s.toUpperCase()}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label>Payment Status</label>
            <select name="payment_status">
              ${['pending', 'paid', 'failed', 'refunded'].map((s) => `<option value="${s}" ${o.payment_status === s ? 'selected' : ''}>${s.toUpperCase()}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label>Courier Name</label><input name="courier_name" value="${esc(o.courier_name || '')}" placeholder="Delhivery / DTDC / BlueDart" /></div>
          <div class="field"><label>AWB / Tracking No.</label><input name="awb_code" value="${esc(o.awb_code || '')}" /></div>
          <div class="field span-2"><label>Tracking URL</label><input name="tracking_url" value="${esc(o.tracking_url || '')}" placeholder="https://..." /></div>
          <div class="field span-2"><label>Update Note</label><input name="note" placeholder="Optional note added to order timeline" /></div>
        </div>
        <div class="check-row" style="margin-top:10px">
          <label><input type="checkbox" name="send_tracking_email" ${o.customer_email ? 'checked' : 'disabled'} /> Send shipping tracking link to customer email ${o.customer_email ? `(${esc(o.customer_email)})` : '(No email on this order)'}</label>
        </div>
        <div style="display:flex;justify-content:space-between;gap:10px;margin-top:16px;flex-wrap:wrap">
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn-secondary" id="pushSrBtn">Book on Shiprocket</button>
            <button type="button" class="btn-danger" id="delOrdModalBtn">Delete Order</button>
          </div>
          <div style="display:flex;gap:8px">
            <button type="button" class="btn-secondary" onclick="document.getElementById('modalCloseBtn').click()">Close</button>
            <button type="submit" class="btn-primary">Update Order</button>
          </div>
        </div>
      </form>
    `);
    $('#delOrdModalBtn').onclick = () => confirmAndDeleteOrder(o, () => {
      closeModal();
      renderOrders($('#workspace'));
    });
    $('#ordUpdateForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = Object.fromEntries(fd.entries());
      body.send_tracking_email = fd.get('send_tracking_email') === 'on';
      try {
        const res = await ADMIN_API.updateOrder(o.id, body);
        closeModal();
        const en = res.email_notification;
        if (en && en.sent) {
          toast(`Order updated & tracking email sent to ${en.to}!`, 'ok');
        } else if (en && !en.sent) {
          toast(`Order updated! ${en.message}`, 'info');
        } else {
          toast('Order updated! Stock auto-restored if cancelled.', 'ok');
        }
        renderOrders($('#workspace'));
      } catch (err) { toast(err.message, 'err'); }
    };
    $('#pushSrBtn').onclick = async () => {
      try {
        await ADMIN_API.pushShiprocket(o.id);
        closeModal(); toast('Shipment created on Shiprocket!', 'ok'); renderOrders($('#workspace'));
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- 7. CUSTOMERS ---------------- */
  async function renderCustomers(ws) {
    const res = await ADMIN_API.customers();
    const list = res.customers || [];
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Customers (${list.length})</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Name</th><th>Phone</th><th>Location</th><th>Orders</th><th>Lifetime Spend</th><th>Actions</th></tr></thead>
            <tbody>
              ${list.map((c) => `
                <tr>
                  <td><strong>${esc(c.name)}</strong><br/><small style="color:var(--muted)">${esc(c.email)}</small></td>
                  <td>${esc(c.phone)}</td>
                  <td>${esc(c.city)}, ${esc(c.state)}</td>
                  <td>${c.total_orders}</td>
                  <td><strong>${inr(c.total_spent)}</strong></td>
                  <td>
                    <div class="act-btns">
                      <button class="btn-secondary btn-sm" data-cust-hist="${c.id}">Orders (${c.orders.length})</button>
                      <button class="btn-danger btn-sm" data-cust-del="${c.id}">Delete</button>
                    </div>
                  </td>
                </tr>
              `).join('') || '<tr><td colspan="6" style="color:var(--muted)">No customer records yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    ws.querySelectorAll('[data-cust-hist]').forEach((b) => b.onclick = () => {
      const c = list.find((x) => x.id === Number(b.dataset.custHist));
      openModal(`Order History: ${c.name}`, `
        <p style="font-size:13px;color:var(--muted);margin-bottom:14px">${esc(c.default_address)}, ${esc(c.city)} - ${esc(c.pincode)} · ${esc(c.phone)}</p>
        ${c.orders.map((o) => `<div style="display:flex;justify-content:space-between;padding:10px;border-bottom:1px solid var(--line);font-size:13px"><span><code>${esc(o.order_number)}</code> · ${esc(String(o.created_at).slice(0, 10))}</span><span>${statusPill(o.order_status)} <strong>${inr(o.total_amount)}</strong></span></div>`).join('') || '<p>No orders.</p>'}
      `);
    });
    ws.querySelectorAll('[data-cust-del]').forEach((b) => b.onclick = async () => {
      const c = list.find((x) => x.id === Number(b.dataset.custDel));
      if (!c) return;
      if (c.orders.length > 0) {
        const res = await confirmDialog(
          `Delete Customer: ${c.name}?`,
          `This customer has ${c.orders.length} order(s). Choose whether to keep completed order records or delete them too.`,
          {
            checkboxLabel: `Also delete this customer's ${c.orders.length} order(s)`,
            checkboxDefault: false,
            okLabel: 'Delete Customer',
          }
        );
        if (!res.confirmed) return;
        try {
          const dRes = await ADMIN_API.deleteCustomer(c.id, `delete_orders=${res.checked ? '1' : '0'}`);
          toast(`Customer "${c.name}" deleted${dRes.deleted_orders ? ` (with ${dRes.deleted_orders} order(s))` : ''}.`, 'ok');
          renderCustomers(ws);
        } catch (err) { toast(err.message, 'err'); }
      } else {
        const ok = await confirmDialog(`Delete Customer: ${c.name}?`, 'Remove this customer profile permanently?', { okLabel: 'Delete Customer' });
        if (!ok) return;
        try {
          await ADMIN_API.deleteCustomer(c.id);
          toast(`Customer "${c.name}" deleted.`, 'ok');
          renderCustomers(ws);
        } catch (err) { toast(err.message, 'err'); }
      }
    });
  }

  /* ---------------- 8. COUPONS ---------------- */
  async function renderCoupons(ws) {
    const res = await ADMIN_API.coupons();
    const coupons = res.coupons || [];
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Coupons &amp; Discounts</h3><button class="btn-primary" id="addCpnBtn">+ Create Coupon</button></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Code</th><th>Type / Value</th><th>Min Order</th><th>Used</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${coupons.map((c) => `
                <tr>
                  <td><code>${esc(c.code)}</code><br/><small style="color:var(--muted)">${esc(c.description)}</small></td>
                  <td>${c.discount_type === 'percent' ? `${c.discount_value}% OFF` : `${inr(c.discount_value)} FLAT`}</td>
                  <td>${inr(c.min_order_amount)}</td>
                  <td>${c.used_count}${c.usage_limit ? ` / ${c.usage_limit}` : ''}</td>
                  <td>${c.is_active ? '<span class="pill ok">Active</span>' : '<span class="pill err">Off</span>'}</td>
                  <td>
                    <button class="btn-secondary btn-sm" data-ecpn="${c.id}">Edit</button>
                    <button class="btn-danger btn-sm" data-dcpn="${c.id}">Delete</button>
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    $('#addCpnBtn').onclick = () => openCouponForm(null);
    ws.querySelectorAll('[data-ecpn]').forEach((b) => b.onclick = () => openCouponForm(coupons.find((x) => x.id === Number(b.dataset.ecpn))));
    ws.querySelectorAll('[data-dcpn]').forEach((b) => b.onclick = async () => {
      if (!(await confirmDialog('Delete Coupon?', 'Remove this discount code permanently?'))) return;
      await ADMIN_API.deleteCoupon(Number(b.dataset.dcpn));
      toast('Coupon deleted.', 'ok'); renderCoupons(ws);
    });
  }

  function openCouponForm(c) {
    openModal(c ? `Edit Coupon: ${c.code}` : 'Create Coupon', `
      <form id="cpnForm">
        <div class="form-grid">
          <div class="field"><label>Code *</label><input name="code" required value="${esc(c?.code || '')}" placeholder="FZ15" /></div>
          <div class="field"><label>Discount Type</label><select name="discount_type"><option value="percent" ${c?.discount_type === 'percent' ? 'selected' : ''}>Percentage (%)</option><option value="flat" ${c?.discount_type === 'flat' ? 'selected' : ''}>Flat (₹)</option></select></div>
          <div class="field"><label>Discount Value *</label><input name="discount_value" type="number" min="1" required value="${c?.discount_value ?? 10}" /></div>
          <div class="field"><label>Min Order (₹)</label><input name="min_order_amount" type="number" min="0" value="${c?.min_order_amount ?? 999}" /></div>
          <div class="field"><label>Max Discount Cap (₹)</label><input name="max_discount_amount" type="number" min="0" value="${c?.max_discount_amount ?? ''}" /></div>
          <div class="field"><label>Usage Limit</label><input name="usage_limit" type="number" min="1" value="${c?.usage_limit ?? ''}" /></div>
          <div class="field span-2"><label>Description</label><input name="description" value="${esc(c?.description || '')}" /></div>
        </div>
        <div class="check-row"><label><input type="checkbox" name="is_active" ${!c || c.is_active ? 'checked' : ''} /> Active</label></div>
        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:14px">
          <button type="button" class="btn-secondary" onclick="document.getElementById('modalCloseBtn').click()">Cancel</button>
          <button type="submit" class="btn-primary">Save Coupon</button>
        </div>
      </form>
    `);
    $('#cpnForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const b = { code: fd.get('code'), discount_type: fd.get('discount_type'), discount_value: Number(fd.get('discount_value')), min_order_amount: Number(fd.get('min_order_amount') || 0), max_discount_amount: fd.get('max_discount_amount') || null, usage_limit: fd.get('usage_limit') || null, description: fd.get('description'), is_active: fd.get('is_active') === 'on' };
      try {
        if (c) await ADMIN_API.updateCoupon(c.id, b); else await ADMIN_API.createCoupon(b);
        closeModal(); toast('Coupon saved!', 'ok'); renderCoupons($('#workspace'));
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- 9. BANNERS ---------------- */
  async function renderBanners(ws) {
    const res = await ADMIN_API.banners();
    const banners = res.banners || [];
    ws.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Homepage Banners</h3><button class="btn-primary" id="addBanBtn">+ Add Banner</button></div>
        <div class="prod-grid">
          ${banners.map((b) => `
            <div class="prod-card">
              <img src="${esc(b.image_url)}" alt="${esc(b.title)}" />
              <div class="prod-card-body">
                <div style="display:flex;justify-content:space-between"><span class="pill info">${esc(b.placement)}</span>${b.is_active ? '<span class="pill ok">Live</span>' : '<span class="pill err">Off</span>'}</div>
                <strong>${esc(b.title)}</strong>
                <small>${esc(b.eyebrow)}</small>
                <div class="prod-card-actions">
                  <button class="btn-secondary btn-sm" data-eb="${b.id}">Edit</button>
                  <button class="btn-danger btn-sm" data-db="${b.id}">Delete</button>
                </div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `;
    $('#addBanBtn').onclick = () => openBannerForm(null);
    ws.querySelectorAll('[data-eb]').forEach((b) => b.onclick = () => openBannerForm(banners.find((x) => x.id === Number(b.dataset.eb))));
    ws.querySelectorAll('[data-db]').forEach((b) => b.onclick = async () => {
      if (!(await confirmDialog('Delete Banner?', 'Remove this banner from the homepage?'))) return;
      await ADMIN_API.deleteBanner(Number(b.dataset.db));
      toast('Banner removed.', 'ok'); renderBanners(ws);
    });
  }

  function openBannerForm(b) {
    openModal(b ? `Edit Banner` : 'Add Banner', `
      <form id="banForm">
        <div class="form-grid">
          <div class="field span-2"><label>Title *</label><input name="title" required value="${esc(b?.title || '')}" /></div>
          <div class="field"><label>Eyebrow</label><input name="eyebrow" value="${esc(b?.eyebrow || '')}" /></div>
          <div class="field"><label>Placement</label><select name="placement"><option value="hero" ${b?.placement === 'hero' ? 'selected' : ''}>Hero</option><option value="campaign" ${b?.placement === 'campaign' ? 'selected' : ''}>Campaign</option><option value="promo_strip" ${b?.placement === 'promo_strip' ? 'selected' : ''}>Promo Strip</option></select></div>
          <div class="field span-2"><label>Subtitle</label><textarea name="subtitle" rows="2">${esc(b?.subtitle || '')}</textarea></div>
          <div class="field span-2">
            <label>Image URL or Upload</label>
            <div class="upload-row"><input id="bfImgUrl" name="image_url" style="flex:1" value="${esc(b?.image_url || '/assets/images/hero_main.jpg')}" /><input id="bfImgFile" type="file" accept="image/png,image/jpeg,image/webp" /></div>
          </div>
          <div class="field"><label>CTA Label</label><input name="cta_label" value="${esc(b?.cta_label || 'Shop Now')}" /></div>
          <div class="field"><label>Sort Order</label><input name="sort_order" type="number" value="${b?.sort_order ?? 1}" /></div>
        </div>
        <div class="check-row"><label><input type="checkbox" name="is_active" ${!b || b.is_active ? 'checked' : ''} /> Active</label></div>
        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:14px">
          <button type="button" class="btn-secondary" onclick="document.getElementById('modalCloseBtn').click()">Cancel</button>
          <button type="submit" class="btn-primary">Save Banner</button>
        </div>
      </form>
    `);
    bindImageUpload('bfImgFile', 'bfImgUrl');
    $('#banForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = { title: fd.get('title'), eyebrow: fd.get('eyebrow'), subtitle: fd.get('subtitle'), placement: fd.get('placement'), image_url: fd.get('image_url'), cta_label: fd.get('cta_label'), sort_order: Number(fd.get('sort_order')), is_active: fd.get('is_active') === 'on' };
      try {
        if (b) await ADMIN_API.updateBanner(b.id, body); else await ADMIN_API.createBanner(body);
        closeModal(); toast('Banner updated!', 'ok'); renderBanners($('#workspace'));
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- 10. REPORTS ---------------- */
  async function downloadCsv() {
    try {
      const csv = await ADMIN_API.ordersCsv();
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a'); a.href = url; a.download = 'fashionzone04-orders-report.csv';
      a.click(); URL.revokeObjectURL(url);
      toast('Orders CSV exported!', 'ok');
    } catch (err) { toast(err.message, 'err'); }
  }

  async function renderReports(ws) {
    const r = await ADMIN_API.reports(state.reportDays);
    const maxCat = Math.max(...(r.by_category || []).map((c) => Number(c.revenue || 0)), 1);
    ws.innerHTML = `
      <div class="panel-head">
        <div style="display:flex;gap:8px">
          ${[7, 30, 90].map((d) => `<button class="${state.reportDays === d ? 'btn-primary' : 'btn-secondary'} btn-sm" data-rd="${d}">Last ${d} Days</button>`).join('')}
        </div>
        <button class="btn-primary btn-sm" id="repCsvBtn">↓ Download Orders CSV</button>
      </div>
      <div class="kpi-grid">
        <div class="kpi-card"><small>Gross Revenue</small><strong>${inr(r.summary.gross_revenue)}</strong></div>
        <div class="kpi-card"><small>Orders</small><strong>${r.summary.order_count}</strong></div>
        <div class="kpi-card"><small>Avg Order Value</small><strong>${inr(r.summary.avg_order_value)}</strong></div>
        <div class="kpi-card"><small>Total Discounts</small><strong>${inr(r.summary.total_discounts)}</strong></div>
      </div>
      <div class="grid-2">
        <div class="panel"><h3>Daily Sales Trend</h3>${salesChartSvg(r.daily)}</div>
        <div class="panel">
          <h3>Revenue by Category</h3>
          ${(r.by_category || []).map((c) => `
            <div class="bar-row"><span>${esc(c.category)}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.round((c.revenue / maxCat) * 100)}%"></div></div><strong>${inr(c.revenue)}</strong></div>
          `).join('') || '<p style="color:var(--muted)">No sales data yet.</p>'}
        </div>
      </div>
      <div class="grid-2">
        <div class="panel"><h3>Top Cities</h3><table><thead><tr><th>City</th><th>Orders</th><th>Revenue</th></tr></thead><tbody>${(r.by_city || []).map((c) => `<tr><td>${esc(c.city)}, ${esc(c.state)}</td><td>${c.orders}</td><td><strong>${inr(c.revenue)}</strong></td></tr>`).join('') || '<tr><td colspan="3" style="color:var(--muted)">—</td></tr>'}</tbody></table></div>
        <div class="panel"><h3>By Payment Method</h3><table><thead><tr><th>Method</th><th>Orders</th><th>Revenue</th></tr></thead><tbody>${(r.by_payment || []).map((p) => `<tr><td>${esc(p.payment_method.toUpperCase())}</td><td>${p.orders}</td><td><strong>${inr(p.revenue)}</strong></td></tr>`).join('') || '<tr><td colspan="3" style="color:var(--muted)">—</td></tr>'}</tbody></table></div>
      </div>
    `;
    $('#repCsvBtn').onclick = downloadCsv;
    ws.querySelectorAll('[data-rd]').forEach((b) => b.onclick = () => { state.reportDays = Number(b.dataset.rd); renderReports(ws); });
  }

  /* ---------------- 11. SETTINGS ---------------- */
  async function renderSettings(ws) {
    const res = await ADMIN_API.settings();
    const s = res.settings || {};
    const ig = res.integrations || {};
    ws.innerHTML = `
      <div class="grid-2">
        <form class="panel" id="settingsForm">
          <div class="panel-head"><h3>Store Information &amp; Rules</h3></div>
          <div class="form-grid">
            <div class="field"><label>Store Name</label><input name="store_name" value="${esc(s.store_name || '')}" /></div>
            <div class="field"><label>Tagline</label><input name="store_tagline" value="${esc(s.store_tagline || '')}" /></div>
            <div class="field"><label>Phone</label><input name="phone" value="${esc(s.phone || '')}" /></div>
            <div class="field"><label>WhatsApp (digits)</label><input name="whatsapp" value="${esc(s.whatsapp || '')}" /></div>
            <div class="field span-2"><label>Instagram URL</label><input name="instagram" value="${esc(s.instagram || '')}" /></div>
            <div class="field span-2"><label>Shop Address</label><textarea name="address" rows="2">${esc(s.address || '')}</textarea></div>
            <div class="field"><label>Shipping Fee (₹)</label><input name="shipping_fee" type="number" value="${esc(s.shipping_fee || '99')}" /></div>
            <div class="field"><label>Free Shipping Above (₹)</label><input name="free_shipping_threshold" type="number" value="${esc(s.free_shipping_threshold || '1499')}" /></div>
            <div class="field"><label>COD Enabled</label><select name="cod_enabled"><option value="true" ${s.cod_enabled === 'true' ? 'selected' : ''}>Enabled</option><option value="false" ${s.cod_enabled === 'false' ? 'selected' : ''}>Disabled</option></select></div>
            <div class="field"><label>Store Email</label><input name="email" value="${esc(s.email || '')}" /></div>
            <div class="field span-2"><label>Announcement Bar Text</label><input name="announcement_text" value="${esc(s.announcement_text || '')}" /></div>
          </div>
          <button type="submit" class="btn-primary" style="margin-top:16px">Save Store Settings</button>
        </form>

        <div style="display:grid;gap:18px;align-content:start">
          <div class="panel">
            <h3 style="margin-bottom:12px">External Integrations (.env)</h3>
            <p style="font-size:13px;color:var(--muted);margin-bottom:10px">Configure live credentials inside your server's <code>.env</code> file and restart the server. Secrets are never stored in browser code.</p>
            <div style="display:grid;gap:10px;font-size:13px">
              <div style="background:var(--card-2);padding:12px;border-radius:6px;display:flex;justify-content:space-between;align-items:center">
                <span><strong>Razorpay Gateway</strong></span>
                <span class="pill ${ig.razorpay?.configured ? 'ok' : 'warn'}">${ig.razorpay?.configured ? 'Configured' : 'Not Configured'}</span>
              </div>
              <div style="background:var(--card-2);padding:12px;border-radius:6px;display:flex;justify-content:space-between;align-items:center">
                <span><strong>Shiprocket Courier</strong></span>
                <span class="pill ${ig.shiprocket?.configured ? 'ok' : 'warn'}">${ig.shiprocket?.configured ? 'Configured' : 'Not Configured'}</span>
              </div>
              <div style="background:var(--card-2);padding:12px;border-radius:6px;display:flex;justify-content:space-between;align-items:center">
                <span><strong>Shipping Email (SMTP)</strong></span>
                <span class="pill ${ig.smtp?.configured ? 'ok' : 'warn'}">${ig.smtp?.configured ? 'Configured' : 'Not Configured'}</span>
              </div>
            </div>
          </div>

          <form class="panel" id="smtpSettingsForm">
            <div class="panel-head" style="margin-bottom:8px"><h3>Shipping Email (Auto Tracking Link)</h3></div>
            <p style="font-size:12.5px;color:var(--muted);margin-bottom:12px">When you mark an order as <strong>Shipped</strong>, the tracking link is sent directly to the customer's email <strong>from this email</strong>. For Gmail, use a 16-character <strong>App Password</strong>.</p>
            <div class="form-grid">
              <div class="field span-2"><label>Sender Email (Gmail / Business Email) *</label><input name="smtp_user" type="email" value="${esc(s.smtp_user || '')}" placeholder="fashionzone04@gmail.com" /></div>
              <div class="field span-2"><label>Email App Password ${s.smtp_password_set === 'true' ? '(Saved — leave blank to keep)' : '*'}</label><input name="smtp_password" type="password" placeholder="${s.smtp_password_set === 'true' ? '•••••••••••• (already saved)' : 'Enter 16-char App Password'}" /></div>
              <div class="field"><label>From Name</label><input name="smtp_from_name" value="${esc(s.smtp_from_name || s.store_name || 'FashionZone 04')}" /></div>
              <div class="field"><label>From Email (optional)</label><input name="smtp_from_email" type="email" value="${esc(s.smtp_from_email || s.smtp_user || '')}" placeholder="Same as sender email" /></div>
              <div class="field"><label>SMTP Host</label><input name="smtp_host" value="${esc(s.smtp_host || 'smtp.gmail.com')}" /></div>
              <div class="field"><label>SMTP Port</label><input name="smtp_port" type="number" value="${esc(s.smtp_port || '587')}" /></div>
            </div>
            <div class="check-row" style="margin-top:8px">
              <label><input type="checkbox" name="smtp_auto_email" ${s.smtp_auto_email !== 'false' ? 'checked' : ''} /> Auto-send tracking email when order is marked Shipped</label>
            </div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px">
              <button type="submit" class="btn-primary">Save Email Settings</button>
              <button type="button" class="btn-secondary" id="testEmailBtn">Send Test Email</button>
            </div>
          </form>

          <div class="panel">
            <h3 style="margin-bottom:8px">Database Backup</h3>
            <p style="font-size:13px;color:var(--muted);margin-bottom:14px">Creates an atomic online SQLite snapshot under <code>Database/backups/</code> without stopping the store.</p>
            <button class="btn-primary" id="runBackupBtn">Create Backup Snapshot Now</button>
            <div id="backupResult" style="margin-top:10px;font-size:12.5px;color:var(--ok)"></div>
          </div>

          <form class="panel" id="adminAccountForm">
            <div class="panel-head" style="margin-bottom:8px"><h3>Admin Account &amp; Password</h3></div>
            <p style="font-size:12.5px;color:var(--muted);margin-bottom:14px">Change your admin display name, login email (username), or password. Enter your current password to confirm changes.</p>
            <div class="form-grid">
              <div class="field span-2"><label>Admin Name *</label><input name="name" required value="${esc(state.admin?.name || '')}" /></div>
              <div class="field span-2"><label>Login Email / Username *</label><input name="email" type="email" required value="${esc(state.admin?.email || '')}" /></div>
              <div class="field span-2"><label>Current Password *</label><input name="current_password" type="password" required placeholder="Enter current password to save" /></div>
              <div class="field"><label>New Password (optional)</label><input name="new_password" type="password" minlength="8" placeholder="Min 8 characters" /></div>
              <div class="field"><label>Confirm New Password</label><input name="confirm_password" type="password" minlength="8" placeholder="Repeat new password" /></div>
            </div>
            <button type="submit" class="btn-primary" style="margin-top:14px">Update Admin Account</button>
          </form>
        </div>
      </div>
    `;
    $('#settingsForm').onsubmit = async (e) => {
      e.preventDefault();
      try {
        await ADMIN_API.updateSettings(Object.fromEntries(new FormData(e.target).entries()));
        toast('Store settings saved & updated live!', 'ok');
      } catch (err) { toast(err.message, 'err'); }
    };
    $('#smtpSettingsForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = Object.fromEntries(fd.entries());
      body.smtp_auto_email = fd.get('smtp_auto_email') === 'on' ? 'true' : 'false';
      try {
        const saved = await ADMIN_API.updateSettings(body);
        toast(saved.smtp_configured ? 'Shipping email settings saved & ready!' : 'Saved (add App Password to activate sending).', 'ok');
        renderSettings(ws);
      } catch (err) { toast(err.message, 'err'); }
    };
    $('#testEmailBtn').onclick = async () => {
      const to = ($('#smtpSettingsForm input[name="smtp_user"]')?.value || '').trim() || state.admin?.email || '';
      if (!to) { toast('Enter a Sender Email first.', 'err'); return; }
      try {
        const r = await ADMIN_API.sendTestEmail(to);
        toast(r.message, 'ok');
      } catch (err) { toast(err.message, 'err'); }
    };
    $('#adminAccountForm').onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const newPw = String(fd.get('new_password') || '');
      const confirmPw = String(fd.get('confirm_password') || '');
      if (newPw && newPw !== confirmPw) {
        toast('New password and confirm password do not match.', 'err');
        return;
      }
      try {
        const res = await ADMIN_API.updateAccount({
          name: fd.get('name'),
          email: fd.get('email'),
          current_password: fd.get('current_password'),
          new_password: newPw,
          confirm_password: confirmPw,
        });
        state.admin = res.admin;
        $('#adminName').textContent = state.admin.name;
        $('#adminEmail').textContent = state.admin.email;
        e.target.current_password.value = '';
        e.target.new_password.value = '';
        e.target.confirm_password.value = '';
        toast(res.password_changed ? 'Admin username & password updated!' : 'Admin name/email updated!', 'ok');
      } catch (err) { toast(err.message, 'err'); }
    };
    $('#runBackupBtn').onclick = async () => {
      try {
        const b = await ADMIN_API.createBackup();
        $('#backupResult').textContent = `✓ Saved ${b.file} (${Math.round(b.size_bytes / 1024)} KB)`;
        toast('Backup snapshot created!', 'ok');
      } catch (err) { toast(err.message, 'err'); }
    };
  }

  /* ---------------- Global Bindings ---------------- */
  $('#loginForm').onsubmit = async (e) => {
    e.preventDefault();
    $('#loginError').classList.add('hidden');
    const btn = $('#loginBtn');
    btn.disabled = true; btn.textContent = 'Signing in...';
    try {
      const res = await ADMIN_API.login($('#loginEmail').value.trim(), $('#loginPassword').value);
      ADMIN_API.setToken(res.token);
      state.admin = res.admin;
      const me = await ADMIN_API.me();
      state.integrations = me.integrations || {};
      showShell();
      loadTab('dashboard');
      toast('Welcome back!', 'ok');
    } catch (err) {
      $('#loginError').textContent = err.message;
      $('#loginError').classList.remove('hidden');
    } finally {
      btn.disabled = false; btn.textContent = 'Sign In to Dashboard';
    }
  };

  $('#logoutBtn').onclick = async () => {
    await ADMIN_API.logout().catch(() => {});
    ADMIN_API.setToken('');
    state.admin = null;
    showLogin();
  };

  $$('#sideNav button').forEach((b) => b.onclick = () => loadTab(b.dataset.tab));
  $('#modalCloseBtn').onclick = closeModal;
  $('#adminModalBg').onclick = (e) => { if (e.target.id === 'adminModalBg') closeModal(); };
  $('#burgerBtn').onclick = () => $('#sidebar').classList.add('open');
  $('#sideCloseBtn').onclick = () => $('#sidebar').classList.remove('open');

  tryRestoreSession();
})();
