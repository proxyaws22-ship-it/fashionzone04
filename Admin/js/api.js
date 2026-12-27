/* FashionZone 04 – Protected Admin API Client */
const ADMIN_API = (() => {
  const TOKEN_KEY = 'fz04_admin_bearer';

  function getToken() { return sessionStorage.getItem(TOKEN_KEY) || ''; }
  function setToken(t) { if (t) sessionStorage.setItem(TOKEN_KEY, t); else sessionStorage.removeItem(TOKEN_KEY); }

  async function req(url, options = {}) {
    const token = getToken();
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    if (token) headers.Authorization = `Bearer ${token}`;

    const res = await fetch(url, { credentials: 'include', ...options, headers });
    if (options.rawText) {
      if (!res.ok) throw new Error(`Export failed (${res.status})`);
      return res.text();
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  return {
    getToken,
    setToken,
    login: (email, password) => req('/api/admin/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
    logout: () => req('/api/admin/logout', { method: 'POST' }),
    me: () => req('/api/admin/me'),
    updateAccount: (b) => req('/api/admin/account', { method: 'PUT', body: JSON.stringify(b) }),
    dashboard: () => req('/api/admin/dashboard'),

    categories: () => req('/api/admin/categories'),
    createCategory: (b) => req('/api/admin/categories', { method: 'POST', body: JSON.stringify(b) }),
    updateCategory: (id, b) => req(`/api/admin/categories/${id}`, { method: 'PUT', body: JSON.stringify(b) }),
    deleteCategory: (id) => req(`/api/admin/categories/${id}`, { method: 'DELETE' }),

    products: () => req('/api/admin/products'),
    createProduct: (b) => req('/api/admin/products', { method: 'POST', body: JSON.stringify(b) }),
    updateProduct: (id, b) => req(`/api/admin/products/${id}`, { method: 'PUT', body: JSON.stringify(b) }),
    deleteProduct: (id) => req(`/api/admin/products/${id}`, { method: 'DELETE' }),

    variants: (qs = '') => req(`/api/admin/variants${qs ? '?' + qs : ''}`),
    createVariant: (b) => req('/api/admin/variants', { method: 'POST', body: JSON.stringify(b) }),
    updateVariant: (id, b) => req(`/api/admin/variants/${id}`, { method: 'PUT', body: JSON.stringify(b) }),
    deleteVariant: (id) => req(`/api/admin/variants/${id}`, { method: 'DELETE' }),

    orders: (qs = '') => req(`/api/admin/orders${qs ? '?' + qs : ''}`),
    order: (id) => req(`/api/admin/orders/${id}`),
    updateOrder: (id, b) => req(`/api/admin/orders/${id}`, { method: 'PUT', body: JSON.stringify(b) }),
    deleteOrder: (id, qs = '') => req(`/api/admin/orders/${id}${qs ? '?' + qs : ''}`, { method: 'DELETE' }),
    pushShiprocket: (id) => req(`/api/admin/orders/${id}/shiprocket`, { method: 'POST' }),

    customers: (q = '') => req(`/api/admin/customers${q ? '?q=' + encodeURIComponent(q) : ''}`),
    deleteCustomer: (id, qs = '') => req(`/api/admin/customers/${id}${qs ? '?' + qs : ''}`, { method: 'DELETE' }),

    coupons: () => req('/api/admin/coupons'),
    createCoupon: (b) => req('/api/admin/coupons', { method: 'POST', body: JSON.stringify(b) }),
    updateCoupon: (id, b) => req(`/api/admin/coupons/${id}`, { method: 'PUT', body: JSON.stringify(b) }),
    deleteCoupon: (id) => req(`/api/admin/coupons/${id}`, { method: 'DELETE' }),

    banners: () => req('/api/admin/banners'),
    createBanner: (b) => req('/api/admin/banners', { method: 'POST', body: JSON.stringify(b) }),
    updateBanner: (id, b) => req(`/api/admin/banners/${id}`, { method: 'PUT', body: JSON.stringify(b) }),
    deleteBanner: (id) => req(`/api/admin/banners/${id}`, { method: 'DELETE' }),

    reports: (days = 30) => req(`/api/admin/reports?days=${days}`),
    ordersCsv: () => req('/api/admin/reports/orders.csv', { rawText: true }),

    settings: () => req('/api/admin/settings'),
    updateSettings: (b) => req('/api/admin/settings', { method: 'PUT', body: JSON.stringify(b) }),
    sendTestEmail: (to_email) => req('/api/admin/settings/test-email', { method: 'POST', body: JSON.stringify({ to_email }) }),
    uploadImage: (filename, data_url) => req('/api/admin/upload', { method: 'POST', body: JSON.stringify({ filename, data_url }) }),
    createBackup: () => req('/api/admin/backup', { method: 'POST' }),
  };
})();
