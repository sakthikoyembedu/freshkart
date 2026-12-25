/**
 * FreshKart Supermarket — Production FastAPI + MySQL API Bridge
 *
 * Zero demo auto-login, zero mock OTP bypass.
 * All 4 portals authenticate with real Argon2id Phone/Email + Password JWTs.
 * Customer App supports self-registration (Create Account) + Sign In.
 *
 * Usage:
 *   <script src="fk_api_bridge.js?v=5" data-fk-portal="customer|partner|manager|admin"></script>
 */
(() => {
  'use strict';

  const currentScript = document.currentScript || document.querySelector('script[data-fk-portal]');
  const PORTAL = (currentScript && currentScript.getAttribute('data-fk-portal')) || 'admin';

  const urlApiOverride = new URLSearchParams(location.search).get('api');
  if (urlApiOverride) localStorage.setItem('fk_api_origin', urlApiOverride.replace(/\/+$/, ''));
  const savedApiOrigin = localStorage.getItem('fk_api_origin');
  const ORIGIN = savedApiOrigin
    ? savedApiOrigin
    : (location.protocol === 'http:' || location.protocol === 'https:')
      ? (location.port === '8000'
          || location.port === ''
          || location.hostname.endsWith('.run.app')
          || location.hostname.endsWith('.trycloudflare.com')
          || location.hostname.endsWith('.devtunnels.ms')
          || location.hostname.endsWith('.github.dev')
          ? location.origin
          : `${location.protocol}//${location.hostname || '127.0.0.1'}:8000`)
      : 'http://127.0.0.1:8000';
  const API_BASE = ORIGIN + '/api/v1';
  const HEALTH_URL = ORIGIN + '/health';
  const TOKEN_KEY = 'fk_live_jwt_' + PORTAL;

  const PORTAL_META = {
    customer: { title: 'FreshKart', subtitle: 'Fresh groceries delivered to your door', color: '#059669', icon: '/apps/icons/customer-192.png', allowedRoles: ['CUSTOMER'] },
    partner: { title: 'FK Rider', subtitle: 'Delivery Partner Sign In', color: '#0f172a', icon: '/apps/icons/partner-192.png', allowedRoles: ['DELIVERY_PARTNER'] },
    manager: { title: 'FreshKart Manager', subtitle: 'Store Operations Sign In', color: '#0f766e', icon: '/apps/icons/customer-192.png', allowedRoles: ['MANAGER', 'ADMIN'] },
    admin: { title: 'FreshKart Admin', subtitle: 'Super Admin Console Sign In', color: '#0f172a', icon: '/apps/icons/partner-192.png', allowedRoles: ['ADMIN'] },
  };
  const META = PORTAL_META[PORTAL] || PORTAL_META.admin;

  let token = localStorage.getItem(TOKEN_KEY) || '';
  let currentUser = null;
  let online = false;
  let syncing = false;
  let lastSyncTime = '';
  let badgeExpanded = false;
  let authMode = 'login'; // 'login' | 'register' (customer only)
  let pendingCartOps = 0;
  let geoWatchId = null;
  let lastGpsSentAt = 0;
  const syncChannel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('freshkart_live_sync') : null;
  const broadcastSync = (reason = 'update') => {
    try { if (syncChannel) syncChannel.postMessage({ portal: PORTAL, reason, ts: Date.now() }); } catch (_) {}
  };
  if (syncChannel) {
    syncChannel.onmessage = () => {
      if (online && token) syncNow(false);
    };
  }

  const notify = (msg, kind = 'success') => {
    try {
      if (typeof window.toast === 'function') window.toast(msg, kind);
      else console.log(`[FreshKart API] ${kind}: ${msg}`);
    } catch (_) {
      console.log(`[FreshKart API] ${kind}: ${msg}`);
    }
  };

  const safeRender = () => {
    try {
      if (typeof window.render === 'function') window.render();
      if (typeof window.saveState === 'function') window.saveState();
      else if (typeof window.save === 'function') window.save();
    } catch (e) {
      console.warn('[FreshKart API] render error:', e);
    }
  };

  async function api(method, path, body = undefined, opts = {}) {
    const headers = { 'Content-Type': 'application/json' };
    if (token && !opts.noAuth) headers.Authorization = 'Bearer ' + token;
    const res = await fetch(API_BASE + path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    const text = await res.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (_) {
      data = { detail: text };
    }
    if (!res.ok) {
      const err = new Error((data && (data.detail || data.message)) || `HTTP ${res.status}`);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  async function checkHealth() {
    try {
      const res = await fetch(HEALTH_URL, { cache: 'no-store' });
      const data = await res.json();
      online = res.ok && data && data.database === 'connected';
    } catch (_) {
      online = false;
    }
    updateBadge();
    return online;
  }

  // ---------- Production Auth Gate (No Auto-Login, No Demo OTP) ----------
  function hideAuthGate() {
    const gate = document.getElementById('fk-auth-gate');
    if (gate) gate.remove();
  }

  function showAuthGate(errorMsg = '') {
    let gate = document.getElementById('fk-auth-gate');
    if (!gate) {
      gate = document.createElement('div');
      gate.id = 'fk-auth-gate';
      document.body.appendChild(gate);
    }
    const isCustomer = PORTAL === 'customer';
    const isPartner = PORTAL === 'partner';
    const isReg = isCustomer && authMode === 'register';
    const identLabel = isCustomer || isPartner ? 'Mobile Number (+91)' : 'Email or Mobile Number';
    const identPlaceholder = isCustomer || isPartner ? '10-digit mobile (e.g. 9841022334)' : 'admin@yourdomain.com';

    gate.style.cssText = [
      'position:fixed', 'inset:0', 'z-index:200000',
      'display:flex', 'align-items:center', 'justify-content:center',
      'padding:20px', 'overflow-y:auto',
      `background:linear-gradient(160deg, ${META.color} 0%, #0f172a 100%)`,
      'font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif',
    ].join(';');

    gate.innerHTML = `
      <div style="width:100%;max-width:390px;background:#ffffff;border-radius:20px;padding:26px 22px;box-shadow:0 24px 60px rgba(0,0,0,0.32);">
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:16px;">
          <img src="${META.icon}" alt="${META.title}" style="width:48px;height:48px;border-radius:12px;flex-shrink:0;" onerror="this.style.display='none'" />
          <div>
            <div style="font-size:20px;font-weight:800;color:#0f172a;line-height:1.15;">${META.title}</div>
            <div style="font-size:12.5px;color:#64748b;margin-top:2px;">${META.subtitle}</div>
          </div>
        </div>

        ${isCustomer ? `
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;background:#f1f5f9;padding:4px;border-radius:11px;margin-bottom:16px;">
            <button type="button" id="fk-tab-login" style="border:0;border-radius:8px;padding:8px;font-weight:700;font-size:13px;cursor:pointer;background:${!isReg ? '#fff' : 'transparent'};color:${!isReg ? '#059669' : '#475569'};box-shadow:${!isReg ? '0 1px 4px rgba(0,0,0,0.08)' : 'none'};">Sign In</button>
            <button type="button" id="fk-tab-register" style="border:0;border-radius:8px;padding:8px;font-weight:700;font-size:13px;cursor:pointer;background:${isReg ? '#fff' : 'transparent'};color:${isReg ? '#059669' : '#475569'};box-shadow:${isReg ? '0 1px 4px rgba(0,0,0,0.08)' : 'none'};">Create Account</button>
          </div>
        ` : ''}

        ${errorMsg ? `<div style="background:#fef2f2;border:1px solid #fecaca;color:#b91c1c;border-radius:10px;padding:9px 11px;font-size:12.5px;font-weight:600;margin-bottom:12px;">${errorMsg}</div>` : ''}

        <form id="fk-auth-form" autocomplete="on" style="display:flex;flex-direction:column;gap:12px;">
          ${isReg ? `
            <div>
              <label style="display:block;font-size:12px;font-weight:700;color:#334155;margin-bottom:4px;">Full Name *</label>
              <input id="fk-auth-name" type="text" required minlength="2" placeholder="Enter your full name" style="width:100%;box-sizing:border-box;padding:11px 12px;border:1.5px solid #cbd5e1;border-radius:10px;font-size:14px;outline:none;" />
            </div>
          ` : ''}

          <div>
            <label style="display:block;font-size:12px;font-weight:700;color:#334155;margin-bottom:4px;">${identLabel} *</label>
            <input id="fk-auth-ident" type="${isCustomer || isPartner ? 'tel' : 'text'}" required autocomplete="username" placeholder="${identPlaceholder}" style="width:100%;box-sizing:border-box;padding:11px 12px;border:1.5px solid #cbd5e1;border-radius:10px;font-size:14px;outline:none;" />
          </div>

          ${isReg ? `
            <div>
              <label style="display:block;font-size:12px;font-weight:700;color:#334155;margin-bottom:4px;">Email (optional)</label>
              <input id="fk-auth-email" type="email" autocomplete="email" placeholder="you@example.com" style="width:100%;box-sizing:border-box;padding:11px 12px;border:1.5px solid #cbd5e1;border-radius:10px;font-size:14px;outline:none;" />
            </div>
          ` : ''}

          <div>
            <label style="display:block;font-size:12px;font-weight:700;color:#334155;margin-bottom:4px;">Password *</label>
            <input id="fk-auth-pwd" type="password" required minlength="6" autocomplete="${isReg ? 'new-password' : 'current-password'}" placeholder="${isReg ? 'Minimum 6 characters' : 'Enter your password'}" style="width:100%;box-sizing:border-box;padding:11px 12px;border:1.5px solid #cbd5e1;border-radius:10px;font-size:14px;outline:none;" />
          </div>

          <button id="fk-auth-submit" type="submit" style="margin-top:4px;border:0;border-radius:11px;padding:12px;background:${META.color};color:#fff;font-size:14.5px;font-weight:800;cursor:pointer;">
            ${isReg ? 'Create Account & Continue' : 'Sign In'}
          </button>
        </form>

        <div style="margin-top:14px;display:flex;align-items:center;justify-content:space-between;font-size:11.5px;color:#64748b;">
          <span>${online ? '🟢 Server connected' : '🔴 Checking server…'}</span>
          <a href="${ORIGIN}/apps/" style="color:${META.color};font-weight:700;text-decoration:none;">All Apps</a>
        </div>
      </div>
    `;

    if (isCustomer) {
      document.getElementById('fk-tab-login').onclick = () => { authMode = 'login'; showAuthGate(); };
      document.getElementById('fk-tab-register').onclick = () => { authMode = 'register'; showAuthGate(); };
    }

    document.getElementById('fk-auth-form').onsubmit = async (ev) => {
      ev.preventDefault();
      const btn = document.getElementById('fk-auth-submit');
      btn.disabled = true;
      btn.textContent = isReg ? 'Creating account…' : 'Signing in…';
      try {
        const ok = await checkHealth();
        if (!ok) throw new Error('Backend server is unreachable. Please retry in a moment.');
        const ident = document.getElementById('fk-auth-ident').value.trim();
        const password = document.getElementById('fk-auth-pwd').value;
        let res;
        if (isCustomer) {
          if (isReg) {
            const full_name = document.getElementById('fk-auth-name').value.trim();
            const email = document.getElementById('fk-auth-email').value.trim() || null;
            res = await api('POST', '/auth/customer/register', { full_name, phone: ident, password, email }, { noAuth: true });
          } else {
            res = await api('POST', '/auth/customer/login', { phone: ident, password }, { noAuth: true });
          }
        } else {
          res = await api('POST', '/auth/login', { identifier: ident, password }, { noAuth: true });
        }
        if (!META.allowedRoles.includes(res.user.role)) {
          throw new Error(`This account (${res.user.role}) cannot access the ${META.title} portal.`);
        }
        token = res.access_token;
        currentUser = res.user;
        localStorage.setItem(TOKEN_KEY, token);
        hideAuthGate();
        await syncNow(false);
        notify(`Welcome, ${res.user.full_name}!`, 'success');
      } catch (err) {
        showAuthGate(err.message || 'Sign in failed.');
      }
    };
  }

  function stopPartnerGeoWatch() {
    if (geoWatchId !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(geoWatchId);
      geoWatchId = null;
    }
  }

  function updatePartnerGeoWatch() {
    if (PORTAL !== 'partner' || !token || !navigator.geolocation) {
      stopPartnerGeoWatch();
      return;
    }
    const st = window.state;
    const me = (st?.partners || []).find((p) => p.id === st?.activePartnerId);
    const activeOfd = (st?.orders || []).find((o) => o.status === 'Out for Delivery');
    const shouldBroadcast = Boolean((me && me.available) || activeOfd);
    if (!shouldBroadcast) {
      stopPartnerGeoWatch();
      return;
    }
    if (geoWatchId !== null) return;
    geoWatchId = navigator.geolocation.watchPosition(
      async (pos) => {
        const now = Date.now();
        if (now - lastGpsSentAt < 5000) return;
        lastGpsSentAt = now;
        const speedKmph = pos.coords.speed != null && pos.coords.speed >= 0
          ? Number((pos.coords.speed * 3.6).toFixed(1))
          : 0;
        const curOfd = (window.state?.orders || []).find((o) => o.status === 'Out for Delivery');
        try {
          await api('POST', '/delivery/gps', {
            order_id: curOfd ? curOfd.id : null,
            lat: Number(pos.coords.latitude.toFixed(6)),
            lng: Number(pos.coords.longitude.toFixed(6)),
            speed_kmph: speedKmph,
            accuracy_m: Number((pos.coords.accuracy || 10).toFixed(1)),
            heading_deg: pos.coords.heading != null && !Number.isNaN(pos.coords.heading) ? Number(pos.coords.heading.toFixed(1)) : 0,
            battery_pct: 100,
            signal_label: 'Live GPS',
          });
        } catch (_) {}
      },
      (err) => {
        console.warn('[FreshKart GPS] Geolocation unavailable:', err.message);
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 }
    );
  }

  function signOutUser() {
    stopPartnerGeoWatch();
    token = '';
    currentUser = null;
    localStorage.removeItem(TOKEN_KEY);
    if (window.state) {
      window.state.loggedIn = false;
      window.state.cart = [];
      window.state.cartAlerts = [];
      window.state.addresses = [];
      window.state.orders = [];
      window.state.notifications = [];
      window.state.selectedAddressId = null;
      window.state.selectedOrderId = null;
      window.state.lastPlacedOrderId = null;
    }
    badgeExpanded = false;
    updateBadge();
    showAuthGate();
  }

  async function verifySession() {
    if (!token) {
      showAuthGate();
      return null;
    }
    try {
      const me = await api('GET', '/auth/me');
      if (!META.allowedRoles.includes(me.role)) {
        token = '';
        localStorage.removeItem(TOKEN_KEY);
        showAuthGate(`Your session (${me.role}) does not match this portal.`);
        return null;
      }
      currentUser = me;
      hideAuthGate();
      return me;
    } catch (_) {
      token = '';
      localStorage.removeItem(TOKEN_KEY);
      showAuthGate('Your session expired. Please sign in again.');
      return null;
    }
  }

  // ---------- Field Mappers ----------
  const fmtTime = (iso) => {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
  };
  const fmtStamp = (iso) => (!iso ? '' : String(iso).replace('T', ' ').slice(0, 16));
  const dayBucket = (iso) => {
    if (!iso) return 'today';
    const d = new Date(iso);
    const diffDays = (Date.now() - d.getTime()) / 86400000;
    if (diffDays < 1) return 'today';
    if (diffDays < 7) return '7d';
    return '30d';
  };

  const mapProduct = (p, forCustomer = false) => ({
    id: p.id,
    sku: p.sku,
    name: p.name,
    category: p.category_name,
    categoryId: p.category_id,
    unit: p.unit,
    mrp: Number(p.mrp),
    price: Number(p.selling_price),
    inStock: Boolean(p.in_stock),
    isImported: Boolean(p.is_imported),
    origin: p.country_of_origin || 'India',
    tax: p.tax_mode || 'Inclusive (GST)',
    emoji: p.emoji || '📦',
    tint: p.tint_hex || '#f1f5f9',
    imageUrl: p.image_url || null,
    desc: p.description || '',
    ...(forCustomer ? { sold: Number(p.units_sold || 0) } : { unitsSold: Number(p.units_sold || 0) }),
  });

  const mapOrderCommon = (o) => {
    const snap = o.address_snapshot || {};
    const addrText = snap.line1
      ? `${snap.label ? snap.label + ' — ' : ''}${snap.line1}, ${snap.city || 'Chennai'} - ${snap.pin || o.pin}`
      : `PIN ${o.pin}`;
    return {
      id: o.id,
      date: fmtStamp(o.created_at),
      dayBucket: dayBucket(o.created_at),
      status: o.status,
      customerId: o.customer_id,
      customerName: o.customer_name || snap.receiver_name || o.customer_id,
      customerPhone: snap.phone || '',
      phone: snap.phone || '',
      partnerId: o.partner_id || null,
      partnerName: o.partner_name || null,
      partnerPhone: null,
      paymentMethod: o.payment_method,
      paymentStatus: o.payment_status,
      deliveryFee: Number(o.delivery_fee),
      pin: o.pin,
      address: addrText,
      addressSnapshot: addrText,
      landmark: o.landmark || snap.landmark || '',
      cancelReason: o.cancel_reason || '',
      codCollected: Boolean(o.cod_collected),
      codTendered: Number(o.cod_tendered || 0),
      codHandedOver: Boolean(o.cod_handed_over),
      handoverNote: o.handover_note || '',
      assignedAt: fmtTime(o.assigned_at),
      deliveredAt: fmtTime(o.delivered_at),
      items: (o.items || []).map((it) => ({
        productId: it.product_id,
        name: it.product_name_snapshot,
        unit: it.unit_snapshot,
        qty: Number(it.qty),
        price: Number(it.unit_price_snapshot),
        emoji: it.emoji || '📦',
      })),
      timeline: (o.history || []).map((h) => ({
        status: h.status,
        time: fmtTime(h.created_at),
        by: h.actor_label,
        note: h.note || '',
      })),
    };
  };

  // ---------- Portal Sync Functions ----------
  async function syncCustomer() {
    const st = window.state;
    if (!st) return;
    const [me, products, addresses, cart, orders, notifs, policy, settings, zones] = await Promise.all([
      api('GET', '/customers/me'),
      api('GET', '/catalog/products'),
      api('GET', '/customers/me/addresses'),
      api('GET', '/cart'),
      api('GET', '/orders'),
      api('GET', '/notifications'),
      api('GET', '/gps/policy'),
      api('GET', '/admin/settings'),
      api('GET', '/gps/zones'),
    ]);
    if (window.STORE && settings) {
      window.STORE.name = settings.store_name || window.STORE.name;
      window.STORE.address = settings.store_address || window.STORE.address;
      window.STORE.flatDeliveryFee = Number(settings.flat_delivery_fee);
      window.STORE.minOrderValue = Number(settings.min_order_value);
      window.STORE.cancellationCutoff = settings.cancellation_cutoff || window.STORE.cancellationCutoff;
      window.STORE.hours = settings.store_hours || window.STORE.hours;
      window.STORE.fssai = settings.fssai_license || window.STORE.fssai;
      window.STORE.grievanceOfficer = settings.grievance_officer || window.STORE.grievanceOfficer;
      window.STORE.grievanceEmail = settings.grievance_email || window.STORE.grievanceEmail;
      window.STORE.grievancePhone = settings.grievance_phone || window.STORE.grievancePhone;
      if (Array.isArray(zones)) {
        window.STORE.serviceablePins = zones.filter((z) => z.is_active).map((z) => z.pin);
      }
    }
    st.loggedIn = true;
    st.user = {
      id: me.id,
      name: me.full_name,
      phone: me.phone,
      email: me.email || '',
      deletionPending: me.status === 'Deletion Requested',
    };
    st.products = products.map((p) => mapProduct(p, true));
    st.addresses = addresses.map((a) => ({
      id: a.id, label: a.label, name: a.receiver_name,
      phone: a.phone.replace(/\D/g, '').slice(-10),
      line1: a.line1, landmark: a.landmark || '', city: a.city, pin: a.pin,
      lat: a.lat ? Number(a.lat) : null, lng: a.lng ? Number(a.lng) : null,
      locationScope: a.location_scope || 'none',
      isDefault: Boolean(a.is_default), serviceable: Boolean(a.is_serviceable),
    }));
    if (st.addresses.length && !st.addresses.some((a) => a.id === st.selectedAddressId)) {
      st.selectedAddressId = (st.addresses.find((a) => a.isDefault) || st.addresses[0]).id;
    } else if (!st.addresses.length) {
      st.selectedAddressId = null;
    }
    if (pendingCartOps === 0) {
      st.cart = (cart.items || []).map((c) => ({ productId: c.product_id, qty: Number(c.qty), snapPrice: Number(c.snap_price) }));
      st.cartAlerts = (cart.alerts || []).map((a) => ({
        kind: a.type === 'out_of_stock' ? 'oos' : 'price',
        type: a.type,
        productId: a.product_id,
        name: a.product_name,
        msg: a.message,
      }));
    }
    st.orders = orders.map(mapOrderCommon);
    if (st.orders.length && !st.orders.some((o) => o.id === st.selectedOrderId)) st.selectedOrderId = st.orders[0].id;
    st.notifications = notifs.map((n) => ({ id: n.id, orderId: n.order_id, title: n.title, body: n.body, text: `${n.title}: ${n.body}`, time: fmtTime(n.created_at), read: Boolean(n.is_read) }));
    if (st.gpsRbacPolicy) st.gpsRbacPolicy.customerSeeOnAssigned = Boolean(policy.customer_see_on_assigned);
  }

  async function syncPartner() {
    const st = window.state;
    if (!st) return;
    const [me, queue, history, logs, notifs] = await Promise.all([
      api('GET', '/auth/me'),
      api('GET', '/delivery/orders'),
      api('GET', '/delivery/history'),
      api('GET', '/delivery/shift-logs'),
      api('GET', '/notifications'),
    ]);
    st.loggedIn = true;
    st.activePartnerId = me.id;
    const mappedPartner = {
      id: me.id, name: me.full_name, phone: me.phone,
      vehicle: me.vehicle_info || 'Two-Wheeler',
      active: me.status === 'Active', available: Boolean(me.is_available),
      pinZones: me.pin_zones || [], totalDelivered: Number(me.lifetime_delivered || 0),
    };
    const pIdx = (st.partners || []).findIndex((p) => p.id === me.id);
    if (pIdx >= 0) st.partners[pIdx] = mappedPartner;
    else if (Array.isArray(st.partners)) st.partners.unshift(mappedPartner);
    st.orders = [...queue, ...history].map(mapOrderCommon);
    if (queue.length && !queue.some((o) => o.id === st.selectedOrderId)) st.selectedOrderId = queue[0].id;
    st.shiftLogs = logs.map((l) => ({ time: fmtTime(l.created_at), event: l.event_text, available: Boolean(l.is_available) }));
    st.notifications = notifs.map((n) => ({ id: n.id, orderId: n.order_id, title: n.title, text: n.body, time: fmtTime(n.created_at), read: Boolean(n.is_read) }));
  }

  async function syncStaffPortal() {
    const st = window.state;
    if (!st) return;
    const isAdmin = PORTAL === 'admin';
    const [categories, products, orders, customers, notifs, settings, zones, policy, fleet] = await Promise.all([
      api('GET', '/catalog/categories'),
      api('GET', '/catalog/products'),
      api('GET', '/orders'),
      api('GET', '/admin/customers'),
      api('GET', '/notifications'),
      api('GET', '/admin/settings'),
      api('GET', '/gps/zones'),
      api('GET', '/gps/policy'),
      api('GET', '/gps/fleet'),
    ]);
    st.role = isAdmin ? 'ADMIN' : 'MANAGER';
    st.categories = categories.map((c) => c.name);
    window.__fkCategoryMap = Object.fromEntries(categories.map((c) => [c.name, c.id]));
    st.products = products.map((p) => mapProduct(p, false));
    st.orders = orders.map(mapOrderCommon);
    st.customers = customers.map((c) => ({
      id: c.id, name: c.full_name, phone: c.phone, email: c.email || '', status: c.status,
      totalOrders: st.orders.filter((o) => o.customerId === c.id).length,
      totalSpend: st.orders.filter((o) => o.customerId === c.id && o.status !== 'Cancelled').reduce((s, o) => s + o.deliveryFee + o.items.reduce((a, it) => a + it.qty * it.price, 0), 0),
      addresses: [],
    }));
    st.notifications = notifs.map((n) => ({ id: n.id, orderId: n.order_id, text: `${n.title} — ${n.body}`, time: fmtTime(n.created_at), read: Boolean(n.is_read) }));
    if (st.settings) {
      st.settings.storeName = settings.store_name;
      st.settings.storeAddress = settings.store_address;
      st.settings.flatDeliveryFee = Number(settings.flat_delivery_fee);
      st.settings.minOrderValue = Number(settings.min_order_value);
      st.settings.cancellationCutoff = settings.cancellation_cutoff;
      st.settings.maxOrdersPerPartner = Number(settings.max_orders_per_partner);
      st.settings.taxDisplay = settings.tax_display;
      st.settings.partialRefunds = Boolean(settings.partial_refunds);
      st.settings.storeHours = settings.store_hours;
      st.settings.fssaiLicense = settings.fssai_license;
      st.settings.grievanceOfficer = settings.grievance_officer;
      st.settings.grievanceEmail = settings.grievance_email;
      st.settings.grievancePhone = settings.grievance_phone;
      st.settings.serviceablePins = zones.filter((z) => z.is_active).map((z) => z.pin);
    }
    if (Array.isArray(st.gpsZones)) {
      st.gpsZones = zones.map((z) => ({ pin: z.pin, label: z.label, lat: z.center_lat, lng: z.center_lng, radiusKm: z.radius_km, active: z.is_active, color: z.color_hex }));
    }
    if (st.gpsPolicy) {
      st.gpsPolicy.pingIntervalSec = policy.ping_interval_sec;
      st.gpsPolicy.retentionDays = policy.retention_days;
      st.gpsPolicy.customerSeeOnAssigned = policy.customer_see_on_assigned;
      st.gpsPolicy.managerSeeActiveTrail = policy.manager_see_active_trail;
      st.gpsPolicy.hideOffDutyRiders = policy.hide_off_duty_riders;
      st.gpsPolicy.adminBreakGlass = policy.admin_break_glass;
    }
    const fleetMap = Object.fromEntries((fleet.riders || []).map((r) => [r.partner_id, r]));
    if (isAdmin) {
      const [partners, managers, payments, refunds, auditLogs] = await Promise.all([
        api('GET', '/admin/partners'),
        api('GET', '/admin/managers'),
        api('GET', '/payments'),
        api('GET', '/refunds'),
        api('GET', '/admin/audit-logs'),
      ]);
      st.partners = partners.map((p) => ({
        id: p.id, name: p.full_name, phone: p.phone, email: p.email || '',
        vehicle: p.vehicle_info || 'Two-Wheeler', active: p.status === 'Active',
        available: Boolean(p.is_available), pinZones: p.pin_zones || [],
        activeOrders: st.orders.filter((o) => o.partnerId === p.id && ['Assigned', 'Out for Delivery'].includes(o.status)).length,
        totalDelivered: Number(p.lifetime_delivered || 0),
        masked: fleetMap[p.id] ? Boolean(fleetMap[p.id].masked) : !p.is_available,
      }));
      st.managers = managers.map((m) => ({ id: m.id, name: m.full_name, email: m.email || '', phone: m.phone, status: m.status }));
      st.payments = payments.map((p) => ({ id: p.id, orderId: p.order_id, method: p.method, gatewayId: p.gateway_payment_id || p.gateway_order_id || '—', amount: Number(p.amount), status: p.status, webhook: p.webhook_verified || 'N/A', codVerified: p.cod_verified }));
      st.refunds = refunds.map((r) => ({ id: r.id, orderId: r.order_id, customer: r.customer_name, amount: Number(r.amount), type: r.refund_type, reason: r.reason, idemKey: r.idempotency_key, rzpRefundId: r.razorpay_refund_id || '—', status: r.status, updatedAt: fmtStamp(r.updated_at) }));
      st.auditLogs = auditLogs.map((a) => ({ id: a.id, time: fmtStamp(a.created_at), actor: a.actor_name, role: a.actor_role, action: a.action, entity: a.entity, oldVal: a.old_value || '—', newVal: a.new_value || '—', channel: a.channel }));
    } else {
      st.partners = (fleet.riders || []).map((r) => ({
        id: r.partner_id, name: r.full_name, phone: '', vehicle: r.vehicle_info || 'Two-Wheeler',
        active: r.status === 'Active', available: Boolean(r.is_available), pinZones: r.pin_zones || [],
        activeOrders: st.orders.filter((o) => o.partnerId === r.partner_id && ['Assigned', 'Out for Delivery'].includes(o.status)).length,
        totalDelivered: 0, masked: Boolean(r.masked),
      }));
    }
  }

  async function syncNow(showToast = false) {
    if (syncing) return;
    syncing = true;
    updateBadge();
    try {
      const ok = await checkHealth();
      if (!ok) {
        if (!token) showAuthGate('Backend server is unreachable. Please retry.');
        else if (showToast) notify('Backend API offline. Check connection.', 'warn');
        return;
      }
      const user = await verifySession();
      if (!user) return;

      if (PORTAL === 'customer') await syncCustomer();
      else if (PORTAL === 'partner') {
        await syncPartner();
        updatePartnerGeoWatch();
      } else await syncStaffPortal();
      if (window.state) window.state.gpsSimPlaying = false;

      lastSyncTime = new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      safeRender();
      if (showToast) notify(`Synced (${lastSyncTime})`, 'success');
    } catch (err) {
      console.warn('[FreshKart API] Sync failed:', err);
      if (showToast) notify(`Sync error: ${err.message}`, 'error');
    } finally {
      syncing = false;
      updateBadge();
    }
  }

  // ---------- Action Wrappers ----------
  function wrapCustomerActions() {
    window.customerSignOut = signOutUser;

    const origGo = window.go;
    if (origGo) {
      window.go = function (screen, opts) {
        if ((screen === 'login' || screen === 'otp') && !token) {
          showAuthGate();
          return;
        }
        return origGo(screen, opts);
      };
    }

    const origAddToCart = window.addToCart;
    window.addToCart = async function (pid) {
      if (!token) { showAuthGate(); return; }
      pendingCartOps++;
      if (origAddToCart) origAddToCart(pid);
      try { await api('POST', '/cart/items', { product_id: pid, qty: 1 }); }
      catch (e) { notify(`Cart sync: ${e.message}`, 'error'); }
      finally {
        pendingCartOps = Math.max(0, pendingCartOps - 1);
        if (pendingCartOps === 0) syncCustomer().then(safeRender).catch(() => {});
      }
    };

    const origUpdateQty = window.updateQty;
    window.updateQty = async function (pid, delta) {
      if (!token) { showAuthGate(); return; }
      pendingCartOps++;
      if (origUpdateQty) origUpdateQty(pid, delta);
      const line = (window.state?.cart || []).find((c) => c.productId === pid);
      const qty = line ? Number(line.qty) : 0;
      try {
        if (qty <= 0) await api('DELETE', `/cart/items/${pid}`);
        else await api('PUT', `/cart/items/${pid}`, { qty });
      } catch (e) { notify(`Cart sync: ${e.message}`, 'error'); }
      finally {
        pendingCartOps = Math.max(0, pendingCartOps - 1);
        if (pendingCartOps === 0) syncCustomer().then(safeRender).catch(() => {});
      }
    };

    window.removeOOSFromCart = async function () {
      if (!token) { showAuthGate(); return; }
      try { await api('POST', '/cart/clear-oos'); await syncCustomer(); safeRender(); notify('Removed out-of-stock items', 'warn'); }
      catch (e) { notify(e.message, 'error'); }
    };

    window.acceptCartPrices = async function () {
      if (!token) { showAuthGate(); return; }
      try { await api('POST', '/cart/accept-prices'); await syncCustomer(); safeRender(); notify('Updated prices accepted', 'success'); }
      catch (e) { notify(e.message, 'error'); }
    };

    window.saveAddress = async function (e) {
      if (e && typeof e.preventDefault === 'function') e.preventDefault();
      if (!token) { showAuthGate(); return; }
      const st = window.state;
      const label = document.getElementById('af-label')?.value.trim() || 'Home';
      const receiver_name = document.getElementById('af-name')?.value.trim() || st.user?.name || 'Customer';
      const phone = document.getElementById('af-phone')?.value.trim() || st.user?.phone || '';
      const line1 = document.getElementById('af-line1')?.value.trim() || '';
      const landmark = document.getElementById('af-land')?.value.trim() || '';
      const city = document.getElementById('af-city')?.value.trim() || 'Chennai';
      const pin = document.getElementById('af-pin')?.value.trim() || '';
      if (!/^\d{6}$/.test(pin)) { notify('Enter a valid 6-digit PIN code', 'error'); return; }
      if (!line1) { notify('Enter street address', 'error'); return; }
      const body = {
        label, receiver_name, phone, line1, landmark, city, pin,
        lat: st.locPermission?.granted ? Number(st.mapPickPin?.lat || 13.085) : null,
        lng: st.locPermission?.granted ? Number(st.mapPickPin?.lng || 80.2101) : null,
        location_scope: st.locPermission?.granted ? (st.locPermission.scope || 'fine') : 'none',
        is_default: true,
      };
      try {
        let saved;
        if (st.editingAddressId && String(st.editingAddressId).startsWith('ADR-')) {
          saved = await api('PUT', `/customers/me/addresses/${st.editingAddressId}`, body);
        } else {
          saved = await api('POST', '/customers/me/addresses', body);
        }
        st.editingAddressId = null;
        await syncCustomer();
        st.selectedAddressId = saved.id;
        notify('Delivery address saved', 'success');
        if (typeof window.go === 'function') window.go('addresses');
        safeRender();
      } catch (err) {
        notify(err.message, 'error');
      }
    };

    window.deleteAddress = async function (id) {
      if (!token) { showAuthGate(); return; }
      try {
        if (String(id).startsWith('ADR-')) {
          await api('DELETE', `/customers/me/addresses/${id}`);
        }
        await syncCustomer();
        notify('Address removed', 'warn');
        safeRender();
      } catch (err) {
        notify(err.message, 'error');
      }
    };

    window.selectAddress = async function (id) {
      if (!token) { showAuthGate(); return; }
      window.state.selectedAddressId = id;
      safeRender();
      try {
        if (String(id).startsWith('ADR-')) {
          await api('PUT', `/customers/me/addresses/${id}`, { is_default: true });
        }
        notify('Delivery address updated', 'success');
      } catch (err) {
        notify(err.message, 'error');
      }
    };

    window.saveCustomerProfile = async function () {
      if (!token) { showAuthGate(); return; }
      const full_name = document.getElementById('ep-name')?.value.trim() || '';
      const email = document.getElementById('ep-mail')?.value.trim() || '';
      try {
        await api('PUT', '/customers/me', { full_name: full_name || undefined, email: email || null });
        if (typeof window.closeSheet === 'function') window.closeSheet();
        await syncCustomer();
        notify('Profile updated', 'success');
        safeRender();
      } catch (err) {
        notify(err.message, 'error');
      }
    };

    window.submitCustomerPasswordChange = async function () {
      if (!token) { showAuthGate(); return; }
      const current_password = document.getElementById('cp-cur')?.value || '';
      const new_password = document.getElementById('cp-new')?.value || '';
      if (new_password.length < 6) { notify('New password must be at least 6 characters', 'error'); return; }
      try {
        await api('POST', '/auth/change-password', { current_password, new_password });
        if (typeof window.closeSheet === 'function') window.closeSheet();
        notify('Password updated successfully!', 'success');
      } catch (err) {
        notify(err.message, 'error');
      }
    };

    window.submitDeleteAccount = async function () {
      if (!token) { showAuthGate(); return; }
      try {
        await api('POST', '/customers/me/delete-request', { reason: 'Customer requested DPDP account deletion' });
        if (typeof window.closeSheet === 'function') window.closeSheet();
        await syncCustomer();
        notify('Account deletion request submitted', 'warn');
        safeRender();
      } catch (err) {
        notify(err.message, 'error');
      }
    };

    window.nMarkGo = async function (nid, oid) {
      if (!token) { showAuthGate(); return; }
      try {
        if (nid) await api('PATCH', `/notifications/${nid}/read`);
        const n = (window.state?.notifications || []).find((x) => x.id === nid);
        if (n) n.read = true;
      } catch (_) {}
      if (oid && typeof window.go === 'function') window.go('order-detail', { orderId: oid });
      else safeRender();
    };

    window.markAllCustomerNotifsRead = async function () {
      if (!token) { showAuthGate(); return; }
      try {
        await api('POST', '/notifications/read-all');
        await syncCustomer();
        notify('Marked all read', 'success');
        safeRender();
      } catch (err) {
        notify(err.message, 'error');
      }
    };

    window.grantCustomerLoc = function (scope = 'fine') {
      const st = window.state;
      if (typeof window.closeSheet === 'function') window.closeSheet();
      if (!navigator.geolocation) {
        notify('GPS not supported on this browser. Enter address manually.', 'warn');
        return;
      }
      notify('Requesting real device GPS…', 'normal');
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          st.locPermission = { granted: true, scope, disclosed: true };
          st.mapPickPin = {
            lat: Number(pos.coords.latitude.toFixed(6)),
            lng: Number(pos.coords.longitude.toFixed(6)),
          };
          notify(`GPS captured: ${st.mapPickPin.lat}, ${st.mapPickPin.lng}`, 'success');
          safeRender();
        },
        (err) => {
          notify(`Location permission denied: ${err.message}`, 'warn');
        },
        { enableHighAccuracy: scope === 'fine', timeout: 12000, maximumAge: 0 }
      );
    };

    window.reorder = async function (oid) {
      if (!token) { showAuthGate(); return; }
      const st = window.state;
      const o = (st.orders || []).find((x) => x.id === oid);
      if (!o) return;
      let added = 0;
      for (const it of (o.items || [])) {
        if (it.productId) {
          try {
            await api('POST', '/cart/items', { product_id: it.productId, qty: it.qty });
            added++;
          } catch (_) {}
        }
      }
      await syncCustomer();
      notify(`Added ${added} available item(s) to cart`, added ? 'success' : 'warn');
      if (typeof window.go === 'function') window.go('cart');
      safeRender();
    };

    window.finalizeOrder = async function (method) {
      if (!token) { showAuthGate(); return; }
      const st = window.state;
      const addr = (st.addresses || []).find((a) => a.id === st.selectedAddressId);
      if (!addr) { notify('Add/select a delivery address first.', 'error'); return; }
      try {
        const order = await api('POST', '/orders', {
          address_id: addr.id.startsWith('ADR-') ? addr.id : null,
          address_override: addr.id.startsWith('ADR-') ? null : {
            label: addr.label, receiver_name: addr.name, phone: addr.phone,
            line1: addr.line1, landmark: addr.landmark || '', city: addr.city || 'Chennai', pin: addr.pin,
          },
          landmark: addr.landmark || '',
          payment_method: method,
          consent_confirmed: true,
          use_cart: false,
          items: st.cart.map((c) => ({ product_id: c.productId, qty: c.qty })),
        });
        if (method === 'Razorpay') {
          const rzp = await api('POST', '/payments/razorpay/order', { order_id: order.id });
          await api('POST', '/payments/razorpay/verify', {
            order_id: order.id,
            razorpay_order_id: rzp.gateway_order_id,
            razorpay_payment_id: 'pay_FKweb_' + order.id.split('-').pop(),
            razorpay_signature: 'mock_valid_signature',
          });
        }
        await api('DELETE', '/cart');
        if (typeof window.closeSheet === 'function') window.closeSheet();
        await syncCustomer();
        st.cart = [];
        st.cartAlerts = [];
        st.consentChecked = false;
        st.lastPlacedOrderId = order.id;
        st.selectedOrderId = order.id;
        notify(`Order ${order.id} placed (₹${order.grand_total})`, 'success');
        broadcastSync('order_created');
        if (typeof window.go === 'function') window.go('confirmation', { clearStack: true });
        safeRender();
      } catch (e) {
        notify(`Checkout failed: ${e.message}`, 'error');
      }
    };

    window.confirmCancelOrder = async function (oid) {
      if (!token) { showAuthGate(); return; }
      const reason = document.getElementById('can-rsn')?.value || 'Cancelled by customer';
      try {
        await api('POST', `/orders/${oid}/cancel`, { reason });
        if (typeof window.closeSheet === 'function') window.closeSheet();
        await syncCustomer();
        notify(`Order ${oid} cancelled`, 'warn');
        broadcastSync('order_cancelled');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };
  }

  function wrapPartnerActions() {
    window.signOut = signOutUser;

    window.toggleAvailability = async function () {
      if (!token) { showAuthGate(); return; }
      const me = (window.state?.partners || []).find((p) => p.id === window.state.activePartnerId);
      const next = !(me && me.available);
      try {
        await api('PATCH', '/delivery/availability', { is_available: next });
        await syncPartner();
        notify(next ? 'You are Online' : 'You are Offline', next ? 'success' : 'warn');
        broadcastSync('partner_avail');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.markOutForDelivery = async function (oid) {
      if (!token) { showAuthGate(); return; }
      try {
        await api('POST', `/delivery/orders/${oid}/start`);
        await syncPartner();
        notify(`${oid} marked Out for Delivery`, 'success');
        broadcastSync('order_ofd');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.completePrepaidDelivery = async function (oid) {
      if (!token) { showAuthGate(); return; }
      try {
        await api('POST', `/delivery/orders/${oid}/complete`, {
          cod_collected: false, tendered_amount: 0, cash_confirmed_checkbox: false,
          note: window.state?.deliveryNote || 'Delivered prepaid order',
        });
        await syncPartner();
        notify(`Order ${oid} delivered`, 'success');
        broadcastSync('order_delivered');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.confirmCodDelivery = async function (oid) {
      if (!token) { showAuthGate(); return; }
      const tendered = Number(window.state?.codCashReceived || 0);
      const checked = Boolean(window.state?.codCheckConfirmed);
      try {
        await api('POST', `/delivery/orders/${oid}/complete`, {
          cod_collected: checked, tendered_amount: tendered, cash_confirmed_checkbox: checked,
          note: window.state?.codNote || `COD ₹${tendered} collected`,
        });
        window.state.codCashReceived = '';
        window.state.codCheckConfirmed = false;
        await syncPartner();
        notify(`COD order ${oid} completed & cash verified`, 'success');
        broadcastSync('order_cod_delivered');
        if (typeof window.go === 'function') window.go('history', { clearStack: true });
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.submitIssue = async function (oid) {
      if (!token) { showAuthGate(); return; }
      const issueType = document.getElementById('iss-type')?.value || 'Delivery Issue';
      const details = document.getElementById('iss-note')?.value || 'Reported from partner portal';
      try {
        await api('POST', `/delivery/orders/${oid}/issue`, { issue_type: issueType, details });
        if (typeof window.closeSheet === 'function') window.closeSheet();
        notify(`Issue reported for ${oid}`, 'warn');
        await syncPartner();
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };
  }

  function wrapStaffActions() {
    window.toggleStock = async function (id) {
      if (!token) { showAuthGate(); return; }
      const p = (window.state?.products || []).find((x) => x.id === id);
      if (!p) return;
      try {
        await api('PATCH', `/catalog/products/${id}/stock`, { in_stock: !p.inStock });
        await syncStaffPortal();
        notify(`${p.name} stock updated`, 'success');
        broadcastSync('stock_updated');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.bulkStock = async function (val) {
      if (!token) { showAuthGate(); return; }
      const checked = Array.from(document.querySelectorAll('.inv-chk:checked')).map((el) => el.value);
      const targetIds = checked.length ? checked : (window.state?.products || []).map((p) => p.id);
      try {
        await api('POST', '/catalog/products/bulk-stock', { items: targetIds.map((pid) => ({ product_id: pid, in_stock: Boolean(val) })) });
        await syncStaffPortal();
        notify(`Bulk stock updated (${targetIds.length} SKUs)`, 'success');
        broadcastSync('stock_updated');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.saveProduct = async function (id) {
      if (!token) { showAuthGate(); return; }
      const catName = document.getElementById('pf-cat')?.value;
      const catId = (window.__fkCategoryMap && window.__fkCategoryMap[catName]) || 1;
      const payload = {
        sku: document.getElementById('pf-sku')?.value.trim(),
        name: document.getElementById('pf-name')?.value.trim(),
        category_id: catId,
        unit: document.getElementById('pf-unit')?.value.trim() || '1 pc',
        tax_mode: document.getElementById('pf-tax')?.value || 'Inclusive (GST)',
        mrp: Number(document.getElementById('pf-mrp')?.value),
        selling_price: Number(document.getElementById('pf-price')?.value),
        country_of_origin: document.getElementById('pf-origin')?.value.trim() || 'India',
        is_imported: Boolean(document.getElementById('pf-imp')?.checked),
        in_stock: Boolean(document.getElementById('pf-stock')?.checked),
      };
      try {
        if (id) await api('PUT', `/catalog/products/${id}`, payload);
        else await api('POST', '/catalog/products', payload);
        if (typeof window.closeModal === 'function') window.closeModal();
        await syncStaffPortal();
        notify(`Product ${payload.name} saved`, 'success');
        broadcastSync('product_saved');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.transitionOrder = async function (orderId, newStatus) {
      if (!token) { showAuthGate(); return; }
      try {
        await api('PATCH', `/orders/${orderId}/status`, { status: newStatus });
        await syncStaffPortal();
        notify(`${orderId} → ${newStatus}`, 'success');
        broadcastSync('order_status');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.confirmCancel = async function (orderId) {
      if (!token) { showAuthGate(); return; }
      const reason = document.getElementById('can-reason')?.value || 'Cancelled by staff';
      const note = document.getElementById('can-note')?.value || '';
      try {
        await api('POST', `/orders/${orderId}/cancel`, { reason: note ? `${reason} — ${note}` : reason });
        if (typeof window.closeModal === 'function') window.closeModal();
        await syncStaffPortal();
        notify(`${orderId} cancelled`, 'warn');
        broadcastSync('order_cancelled');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.assignPartner = async function (orderId, partnerId) {
      if (!token) { showAuthGate(); return; }
      try {
        await api('POST', `/orders/${orderId}/assign`, { partner_id: partnerId });
        await syncStaffPortal();
        notify(`Assigned ${orderId} → ${partnerId}`, 'success');
        broadcastSync('order_assigned');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.retryRefund = async function (id) {
      if (!token) { showAuthGate(); return; }
      try {
        const res = await api('POST', `/refunds/${id}/retry`);
        await syncStaffPortal();
        notify(`Refund ${id}: ${res.status}`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.toggleGpsZone = async function (pin) {
      if (!token) { showAuthGate(); return; }
      const z = (window.state?.gpsZones || []).find((x) => x.pin === pin);
      try {
        await api('PUT', `/gps/zones/${pin}`, { is_active: !(z && z.active) });
        await syncStaffPortal();
        notify(`GPS zone ${pin} updated`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.updateGpsZoneRadius = async function (pin, val) {
      if (!token) { showAuthGate(); return; }
      try {
        await api('PUT', `/gps/zones/${pin}`, { radius_km: Number(val) });
        await syncStaffPortal();
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.toggleOffDutyBreakGlass = async function () {
      if (!token) { showAuthGate(); return; }
      const next = !(window.state?.gpsPolicy?.adminBreakGlass);
      try {
        await api('POST', '/gps/break-glass', { enabled: next, reason: next ? 'Emergency dispatch check' : 'Closing emergency visibility' });
        await syncStaffPortal();
        notify(`Break-glass ${next ? 'ENABLED' : 'DISABLED'}`, 'warn');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.markAllNotifsRead = async function () {
      if (!token) return;
      try { await api('POST', '/notifications/read-all'); await syncStaffPortal(); safeRender(); } catch (_) {}
    };

    window.savePartner = async function (id) {
      if (!token) { showAuthGate(); return; }
      const payload = {
        full_name: document.getElementById('dp-name')?.value.trim(),
        phone: document.getElementById('dp-phone')?.value.trim(),
        vehicle_info: document.getElementById('dp-veh')?.value.trim() || 'Two-Wheeler',
        pin_zones: (document.getElementById('dp-zones')?.value || '600040').split(',').map((s) => s.trim()).filter(Boolean),
        status: document.getElementById('dp-active')?.checked === false ? 'Deactivated' : 'Active',
      };
      try {
        if (id) await api('PUT', `/admin/partners/${id}`, payload);
        else await api('POST', '/admin/partners', payload);
        if (typeof window.closeModal === 'function') window.closeModal();
        await syncStaffPortal();
        notify(`Partner ${payload.full_name} saved`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.saveManager = async function (id) {
      if (!token) { showAuthGate(); return; }
      const payload = {
        full_name: document.getElementById('mg-name')?.value.trim(),
        email: document.getElementById('mg-email')?.value.trim(),
        phone: document.getElementById('mg-phone')?.value.trim(),
        status: document.getElementById('mg-active')?.checked === false ? 'Inactive' : 'Active',
      };
      try {
        if (id) await api('PUT', `/admin/managers/${id}`, payload);
        else await api('POST', '/admin/managers', payload);
        if (typeof window.closeModal === 'function') window.closeModal();
        await syncStaffPortal();
        notify(`Manager ${payload.full_name} saved`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.changePwd = async function () {
      const cur = document.getElementById('pwd-cur')?.value || '';
      const nxt = document.getElementById('pwd-new')?.value || '';
      try {
        await api('POST', '/auth/change-password', { current_password: cur, new_password: nxt });
        notify('Password updated successfully!', 'success');
      } catch (e) { notify(e.message, 'error'); }
    };

    window.togglePartnerActive = async function (id) {
      if (!token) { showAuthGate(); return; }
      const p = (window.state?.partners || []).find((x) => x.id === id);
      if (!p) return;
      try {
        await api('PUT', `/admin/partners/${id}`, { status: p.active ? 'Deactivated' : 'Active' });
        await syncStaffPortal();
        notify(`Partner ${p.name} ${p.active ? 'deactivated' : 'activated'}`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.toggleManager = async function (id) {
      if (!token) { showAuthGate(); return; }
      const m = (window.state?.managers || []).find((x) => x.id === id);
      if (!m) return;
      const next = m.status === 'Active' ? 'Inactive' : 'Active';
      try {
        await api('PUT', `/admin/managers/${id}`, { status: next });
        await syncStaffPortal();
        notify(`Manager ${m.name} set to ${next}`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.submitManualRefund = async function () {
      if (!token) { showAuthGate(); return; }
      const order_id = document.getElementById('rf-ord')?.value || '';
      const amount = Number(document.getElementById('rf-amt')?.value || 0);
      const refund_type = document.getElementById('rf-type')?.value || 'Full';
      const reason = document.getElementById('rf-rsn')?.value.trim() || 'Manual admin refund';
      try {
        await api('POST', '/refunds', { order_id, amount, refund_type, reason });
        if (typeof window.closeModal === 'function') window.closeModal();
        await syncStaffPortal();
        notify(`Refund processed for ${order_id}`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.saveStoreSettings = async function () {
      if (!token) { showAuthGate(); return; }
      const payload = {
        store_name: document.getElementById('set-name')?.value.trim() || undefined,
        store_address: document.getElementById('set-addr')?.value.trim() || undefined,
        flat_delivery_fee: document.getElementById('set-fee') ? Number(document.getElementById('set-fee').value) : undefined,
        min_order_value: document.getElementById('set-min') ? Number(document.getElementById('set-min').value) : undefined,
        cancellation_cutoff: document.getElementById('set-cut')?.value || undefined,
        max_orders_per_partner: document.getElementById('set-max') ? Number(document.getElementById('set-max').value) : undefined,
        store_hours: document.getElementById('set-hours')?.value.trim() || undefined,
      };
      Object.keys(payload).forEach((k) => payload[k] === undefined && delete payload[k]);
      try {
        await api('PUT', '/admin/settings', payload);
        await syncStaffPortal();
        notify('Store settings saved', 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.saveComplianceSettings = async function () {
      if (!token) { showAuthGate(); return; }
      const payload = {
        fssai_license: document.getElementById('cmp-fssai')?.value.trim() || undefined,
        grievance_officer: document.getElementById('cmp-go')?.value.trim() || undefined,
        grievance_email: document.getElementById('cmp-email')?.value.trim() || undefined,
        grievance_phone: document.getElementById('cmp-phone')?.value.trim() || undefined,
      };
      Object.keys(payload).forEach((k) => payload[k] === undefined && delete payload[k]);
      try {
        await api('PUT', '/admin/settings', payload);
        await syncStaffPortal();
        notify('Compliance settings saved', 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };

    window.toggleGpsPolicy = async function (key) {
      if (!token) { showAuthGate(); return; }
      const keyMap = {
        customerSeeOnAssigned: 'customer_see_on_assigned',
        managerSeeActiveTrail: 'manager_see_active_trail',
        hideOffDutyRiders: 'hide_off_duty_riders',
      };
      const apiKey = keyMap[key];
      if (!apiKey) return;
      const next = !(window.state?.gpsPolicy && window.state.gpsPolicy[key]);
      try {
        await api('PUT', '/gps/policy', { [apiKey]: next });
        await syncStaffPortal();
        notify(`GPS policy updated`, 'success');
        safeRender();
      } catch (e) { notify(e.message, 'error'); }
    };
  }

  // ---------- Compact Live Status Pill ----------
  function mountBadge() {
    if (document.getElementById('fk-api-pill')) return;
    const el = document.createElement('div');
    el.id = 'fk-api-pill';
    el.style.cssText = [
      'position:fixed', 'left:12px', 'bottom:12px', 'z-index:99999',
      'font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif',
      'font-size:11.5px', 'line-height:1.3', 'color:#0f172a',
      'background:rgba(255,255,255,0.96)', 'border:1px solid #cbd5e1',
      'border-radius:10px', 'box-shadow:0 6px 20px rgba(15,23,42,0.14)',
      'padding:6px 10px', 'max-width:290px', 'backdrop-filter:blur(6px)',
    ].join(';');
    document.body.appendChild(el);
    updateBadge();
  }

  function updateBadge() {
    const el = document.getElementById('fk-api-pill');
    if (!el) return;
    const dotColor = online ? '#16a34a' : '#dc2626';
    const label = syncing ? 'Syncing…' : online ? (currentUser ? currentUser.id : 'Live') : 'Offline';
    el.innerHTML = `
      <div style="display:flex;align-items:center;gap:6px;">
        <span style="width:7px;height:7px;border-radius:50%;background:${dotColor};display:inline-block;flex-shrink:0;"></span>
        <strong style="font-weight:700;cursor:pointer;" id="fk-pill-toggle">${label}</strong>
        <button id="fk-pill-sync" style="border:1px solid #cbd5e1;background:#f8fafc;border-radius:6px;padding:1px 6px;font-size:10px;cursor:pointer;">Sync</button>
      </div>
      ${badgeExpanded ? `
        <div style="margin-top:6px;padding-top:6px;border-top:1px solid #e2e8f0;color:#475569;font-size:10.5px;">
          <div>User: <b>${currentUser?.full_name || '—'}</b> (${currentUser?.role || 'signed out'})</div>
          <div>Last sync: <b>${lastSyncTime || 'pending'}</b></div>
          <div style="margin-top:6px;display:flex;gap:8px;align-items:center;">
            <a href="${ORIGIN}/apps/" style="color:#15803d;text-decoration:none;font-weight:700;">All Apps</a>
            ${token ? '<button id="fk-pill-logout" style="margin-left:auto;border:1px solid #fecaca;background:#fef2f2;color:#b91c1c;border-radius:6px;padding:2px 8px;font-size:10px;font-weight:700;cursor:pointer;">Sign Out</button>' : ''}
          </div>
        </div>` : ''}
    `;
    document.getElementById('fk-pill-toggle').onclick = () => { badgeExpanded = !badgeExpanded; updateBadge(); };
    document.getElementById('fk-pill-sync').onclick = () => syncNow(true);
    const outBtn = document.getElementById('fk-pill-logout');
    if (outBtn) outBtn.onclick = signOutUser;
  }

  window.FK_API = { api, syncNow, checkHealth, signOut: signOutUser, portal: PORTAL, apiBase: API_BASE };

  function boot() {
    mountBadge();
    if (PORTAL === 'customer') wrapCustomerActions();
    else if (PORTAL === 'partner') wrapPartnerActions();
    else wrapStaffActions();

    // Immediately show Auth Gate if no JWT saved (zero auto-login!)
    if (!token) showAuthGate();
    syncNow(false);
    setInterval(() => {
      if (online && token && document.visibilityState === 'visible') syncNow(false);
    }, 12000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
