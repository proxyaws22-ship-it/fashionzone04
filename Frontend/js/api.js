/* FashionZone 04 – Public Storefront API Client */
const FZ_API = (() => {
  const CART_KEY = 'fz04_cart_token';

  function getCartToken() {
    let t = localStorage.getItem(CART_KEY);
    if (!t) t = '';
    return t;
  }
  function setCartToken(token) {
    if (token) localStorage.setItem(CART_KEY, token);
  }

  async function req(url, options = {}) {
    const res = await fetch(url, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    });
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
    getCartToken,
    setCartToken,
    bootstrap: () => req('/api/bootstrap'),
    products: (params = {}) => {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined) qs.set(k, v); });
      return req(`/api/products?${qs.toString()}`);
    },
    product: (slugOrId) => req(`/api/products/${encodeURIComponent(slugOrId)}`),
    getCart: async () => {
      const data = await req(`/api/cart?cart_token=${encodeURIComponent(getCartToken())}`);
      if (data.cart?.cart_token) setCartToken(data.cart.cart_token);
      return data;
    },
    addToCart: async (variantId, quantity = 1) => {
      const data = await req('/api/cart/items', {
        method: 'POST',
        body: JSON.stringify({ cart_token: getCartToken(), variant_id: variantId, quantity }),
      });
      if (data.cart?.cart_token) setCartToken(data.cart.cart_token);
      return data;
    },
    updateCartItem: (itemId, quantity) => req(`/api/cart/items/${itemId}`, {
      method: 'PUT',
      body: JSON.stringify({ cart_token: getCartToken(), quantity }),
    }),
    removeCartItem: (itemId) => req(`/api/cart/items/${itemId}?cart_token=${encodeURIComponent(getCartToken())}`, {
      method: 'DELETE',
    }),
    validateCoupon: (code, subtotal) => req('/api/coupons/validate', {
      method: 'POST',
      body: JSON.stringify({ code, subtotal }),
    }),
    checkPincode: (pin) => req(`/api/pincode/${encodeURIComponent(pin)}`),
    checkout: (payload) => req('/api/checkout', {
      method: 'POST',
      body: JSON.stringify({ ...payload, cart_token: getCartToken() }),
    }),
    verifyRazorpay: (payload) => req('/api/payments/razorpay/verify', {
      method: 'POST',
      body: JSON.stringify({ ...payload, cart_token: getCartToken() }),
    }),
    trackOrder: (orderNumber, phone = '') => req(`/api/orders/track?order_number=${encodeURIComponent(orderNumber)}&phone=${encodeURIComponent(phone)}`),
    ordersByPhone: (phone) => req(`/api/orders/by-phone?phone=${encodeURIComponent(phone)}`),
  };
})();
