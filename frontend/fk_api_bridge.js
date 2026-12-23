/**
 * FreshKart Supermarket — Live FastAPI + MySQL 8.0 API Bridge
 *
 * Connects the 4 standalone HTML portals (Customer, Delivery Partner, Manager, Admin)
 * to the live FastAPI backend at /api/v1 without rewriting any portal layout or CSS.
 *
 * Usage: add right before </body> in each HTML file:
 *   <script src="fk_api_bridge.js" data-fk-portal="customer|partner|manager|admin"></script>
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
          || location.hostname.endsWith('.devtunnels.ms')
          || location.hostname.endsWith('.github.dev')
          ? location.origin
          : `${location.protocol}//${location.hostname || '127.0.0.1'}:8000`)
      : 'http://127.0.0.1:8000';
  const API_BASE = ORIGIN + '/api/v1';
  const HEALTH_URL = ORIGIN + '/health';
  const TOKEN_KEY = 'fk_live_jwt_' + PORTAL;

  const DEMO_AUTH = {
    admin: { type: 'staff', identifier: 'admin@freshkart-demo.in', password: 'Demo@2026' },
    manager: { type: 'staff', identifier: 'priya.mgr@freshkart-demo.in', password: 'Demo@2026' },
    partner: { type: 'staff', identifier: '+91 98402 11045', password: 'Partner@2026' },
    customer: { type: 'otp', phone: '+91 98410 22334', otp: '123456' },
  };

  let token = localStorage.getItem(TOKEN_KEY) || '';
  let currentUser = null;
  let online = false;
  let syncing = false;
  let autoSyncTimer = null;
  let lastSyncTime = '';
  let badgeExpanded = false;
  const syncChannel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('freshkart_live_sync') : null;
  const broadcastSync = (reason = 'update') => {
    try { if (syncChannel) syncChannel.postMessage({ portal: PORTAL, reason, ts: Date.now() }); } catch (_) {}
  };
  if (syncChannel) {
    syncChannel.onmessage = () => {
      if (online) syncNow(false);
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

  async function ensureAuth() {
    if (token) {
      try {
        currentUser = await api('GET', '/auth/me');
        const expectedRole =
          PORTAL === 'admin' ? 'ADMIN'
            : PORTAL === 'manager' ? 'MANAGER'
              : PORTAL === 'partner' ? 'DELIVERY_PARTNER'
                : 'CUSTOMER';
        if (currentUser.role === expectedRole) return currentUser;
      } catch (_) {
        token = '';
        localStorage.removeItem(TOKEN_KEY);
      }
    }
    const cfg = DEMO_AUTH[PORTAL];
    if (cfg.type === 'staff') {
      const res = await api('POST', '/auth/login', { identifier: cfg.identifier, password: cfg.password }, { noAuth: true });
      token = res.access_token;
      currentUser = res.user;
    } else {
      await api('POST', '/auth/otp/request', { phone: cfg.phone }, { noAuth: true });
      const res = await api('POST', '/auth/otp/verify', { phone: cfg.phone, otp: cfg.otp }, { noAuth: true });
      token = res.access_token;
      currentUser = res.user;
    }
    localStorage.setItem(TOKEN_KEY, token);
    updateBadge();
    return currentUser;
  }

  // ---------- Field Mappers (Backend JSON <-> HTML Prototype state) ----------
  const fmtTime = (iso) => {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
  };
  const fmtStamp = (iso) => {
    if (!iso) return '';
    return String(iso).replace('T', ' ').slice(0, 16);
  };
  const dayBucket = (iso) => {
    if (!iso) return 'today';
    const d = new Date(iso);
    const diffDays = (Date.now() - d.getTime()) / 86400000;
    if (diffDays < 1) return 'today';
    if (diffDays < 7) return '7d';
    return '30d';
  };

  const mapProductForAdmin = (p) => ({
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
    desc: p.description || '',
    unitsSold: Number(p.units_sold || 0),
  });

  const mapProductForCustomer = (p) => ({
    id: p.id,
    sku: p.sku,
    name: p.name,
    category: p.category_name,
    unit: p.unit,
    mrp: Number(p.mrp),
    price: Number(p.selling_price),
    inStock: Boolean(p.in_stock),
    isImported: Boolean(p.is_imported),
    origin: p.country_of_origin || 'India',
    tax: p.tax_mode || 'Inclusive (GST)',
    emoji: p.emoji || '📦',
    tint: p.tint_hex || '#f1f5f9',
    desc: p.description || '',
    sold: Number(p.units_sold || 0),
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
    const [me, products, addresses, cart, orders, notifs, policy] = await Promise.all([
      api('GET', '/customers/me'),
      api('GET', '/catalog/products'),
      api('GET', '/customers/me/addresses'),
      api('GET', '/cart'),
      api('GET', '/orders'),
      api('GET', '/notifications'),
      api('GET', '/gps/policy'),
    ]);

    st.loggedIn = true;
    st.user = {
      id: me.id,
      name: me.full_name,
      phone: me.phone,
      email: me.email || '',
      deletionPending: me.status === 'Deletion Requested',
    };
    st.products = products.map(mapProductForCustomer);
    st.addresses = addresses.map((a) => ({
      id: a.id,
      label: a.label,
      name: a.receiver_name,
      phone: a.phone.replace(/\D/g, '').slice(-10),
      line1: a.line1,
      landmark: a.landmark || '',
      city: a.city,
      pin: a.pin,
      lat: a.lat ? Number(a.lat) : null,
      lng: a.lng ? Number(a.lng) : null,
      isDefault: Boolean(a.is_default),
      serviceable: Boolean(a.is_serviceable),
    }));
    if (st.addresses.length && !st.addresses.some((a) => a.id === st.selectedAddressId)) {
      st.selectedAddressId = (st.addresses.find((a) => a.isDefault) || st.addresses[0]).id;
    }
    st.cart = (cart.items || []).map((c) => ({
      productId: c.product_id,
      qty: Number(c.qty),
      snapPrice: Number(c.snap_price),
    }));
    st.cartAlerts = (cart.alerts || []).map((a) => ({
      type: a.type,
      productId: a.product_id,
      name: a.product_name,
      msg: a.message,
    }));
    st.orders = orders.map(mapOrderCommon);
    if (st.orders.length && !st.orders.some((o) => o.id === st.selectedOrderId)) {
      st.selectedOrderId = st.orders[0].id;
    }
    st.notifications = notifs.map((n) => ({
      id: n.id,
      orderId: n.order_id,
      title: n.title,
      body: n.body,
      text: `${n.title}: ${n.body}`,
      time: fmtTime(n.created_at),
      read: Boolean(n.is_read),
    }));
    if (st.gpsRbacPolicy) {
      st.gpsRbacPolicy.customerSeeOnAssigned = Boolean(policy.customer_see_on_assigned);
    }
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
      id: me.id,
      name: me.full_name,
      phone: me.phone,
      vehicle: me.vehicle_info || 'Two-Wheeler',
      active: me.status === 'Active',
      available: Boolean(me.is_available),
      pinZones: me.pin_zones || [],
      totalDelivered: Number(me.lifetime_delivered || 0),
    };
    const pIdx = (st.partners || []).findIndex((p) => p.id === me.id);
    if (pIdx >= 0) st.partners[pIdx] = mappedPartner;
    else if (Array.isArray(st.partners)) st.partners.unshift(mappedPartner);

    const combined = [...queue, ...history].map(mapOrderCommon);
    st.orders = combined;
    if (queue.length && !queue.some((o) => o.id === st.selectedOrderId)) {
      st.selectedOrderId = queue[0].id;
    }
    st.shiftLogs = logs.map((l) => ({
      time: fmtTime(l.created_at),
      event: l.event_text,
      available: Boolean(l.is_available),
    }));
    st.notifications = notifs.map((n) => ({
      id: n.id,
      orderId: n.order_id,
      title: n.title,
      text: n.body,
      time: fmtTime(n.created_at),
      read: Boolean(n.is_read),
    }));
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
    st.products = products.map(mapProductForAdmin);
    st.orders = orders.map(mapOrderCommon);

    st.customers = customers.map((c) => ({
      id: c.id,
      name: c.full_name,
      phone: c.phone,
      email: c.email || '',
      status: c.status,
      totalOrders: st.orders.filter((o) => o.customerId === c.id).length,
      totalSpend: st.orders
        .filter((o) => o.customerId === c.id && o.status !== 'Cancelled')
        .reduce((s, o) => s + o.deliveryFee + o.items.reduce((a, it) => a + it.qty * it.price, 0), 0),
      addresses: [],
    }));

    st.notifications = notifs.map((n) => ({
      id: n.id,
      orderId: n.order_id,
      text: `${n.title} — ${n.body}`,
      time: fmtTime(n.created_at),
      read: Boolean(n.is_read),
    }));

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
      st.gpsZones = zones.map((z) => ({
        pin: z.pin,
        label: z.label,
        lat: z.center_lat,
        lng: z.center_lng,
        radiusKm: z.radius_km,
        active: z.is_active,
        color: z.color_hex,
      }));
    }
    if (st.gpsPolicy) {
      st.gpsPolicy.pingIntervalSec = policy.ping_interval_sec;
      st.gpsPolicy.retentionDays = policy.retention_days;
      st.gpsPolicy.customerSeeOnAssigned = policy.customer_see_on_assigned;
      st.gpsPolicy.managerSeeActiveTrail = policy.manager_see_active_trail;
      st.gpsPolicy.hideOffDutyRiders = policy.hide_off_duty_riders;
      st.gpsPolicy.adminBreakGlass = policy.admin_break_glass;
    }

    // Update rider availability/telemetry from /gps/fleet
    const fleetMap = Object.fromEntries((fleet.riders || []).map((r) => [r.partner_id, r]));
    if (isAdmin) {
      const [partners, managers, payments, refunds, auditLogs] = await Promise.all([
        api('GET', '/admin/partners'),
        api('GET', '/admin/managers'),
        api('GET', '/payments'),
        api('GET', '/refunds'),
        api('GET', '/admin/audit-logs'),
      ]);
      st.partners = partners.map((p) => {
        const fl = fleetMap[p.id];
        const activeOrders = st.orders.filter(
          (o) => o.partnerId === p.id && ['Assigned', 'Out for Delivery'].includes(o.status)
        ).length;
        return {
          id: p.id,
          name: p.full_name,
          phone: p.phone,
          email: p.email || '',
          vehicle: p.vehicle_info || 'Two-Wheeler',
          active: p.status === 'Active',
          available: Boolean(p.is_available),
          pinZones: p.pin_zones || [],
          activeOrders,
          totalDelivered: Number(p.lifetime_delivered || 0),
          masked: fl ? Boolean(fl.masked) : !p.is_available,
        };
      });
      st.managers = managers.map((m) => ({
        id: m.id,
        name: m.full_name,
        email: m.email || '',
        phone: m.phone,
        status: m.status,
      }));
      st.payments = payments.map((p) => ({
        id: p.id,
        orderId: p.order_id,
        method: p.method,
        gatewayId: p.gateway_payment_id || p.gateway_order_id || '—',
        amount: Number(p.amount),
        status: p.status,
        webhook: p.webhook_verified || 'N/A',
        codVerified: p.cod_verified,
      }));
      st.refunds = refunds.map((r) => ({
        id: r.id,
        orderId: r.order_id,
        customer: r.customer_name,
        amount: Number(r.amount),
        type: r.refund_type,
        reason: r.reason,
        idemKey: r.idempotency_key,
        rzpRefundId: r.razorpay_refund_id || '—',
        status: r.status,
        updatedAt: fmtStamp(r.updated_at),
      }));
      st.auditLogs = auditLogs.map((a) => ({
        id: a.id,
        time: fmtStamp(a.created_at),
        actor: a.actor_name,
        role: a.actor_role,
        action: a.action,
        entity: a.entity,
        oldVal: a.old_value || '—',
        newVal: a.new_value || '—',
        channel: a.channel,
      }));
    } else {
      // Manager sees fleet riders without hitting Admin-only CRUD/ledger APIs
      st.partners = (fleet.riders || []).map((r) => {
        const activeOrders = st.orders.filter(
          (o) => o.partnerId === r.partner_id && ['Assigned', 'Out for Delivery'].includes(o.status)
        ).length;
        return {
          id: r.partner_id,
          name: r.full_name,
          phone: '',
          vehicle: r.vehicle_info || 'Two-Wheeler',
          active: r.status === 'Active',
          available: Boolean(r.is_available),
          pinZones: r.pin_zones || [],
          activeOrders,
          totalDelivered: 0,
          masked: Boolean(r.masked),
        };
      });
    }
  }

  async function syncNow(showToast = false) {
    if (syncing) return;
    syncing = true;
    updateBadge();
    try {
      const ok = await checkHealth();
      if (!ok) {
        if (showToast) notify('Backend API offline (http://127.0.0.1:8000). Showing cached demo data.', 'warn');
        return;
      }
      await ensureAuth();
      if (PORTAL === 'customer') await syncCustomer();
      else if (PORTAL === 'partner') await syncPartner();
      else await syncStaffPortal();

      lastSyncTime = new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      safeRender();
      if (showToast) notify(`Synced live from MySQL (${lastSyncTime})`, 'success');
    } catch (err) {
      console.warn('[FreshKart API] Sync failed:', err);
      if (showToast) notify(`Sync error: ${err.message}`, 'error');
    } finally {
      syncing = false;
      updateBadge();
    }
  }

  // ---------- Action Wrappers (Persist Real Changes to MySQL 8.0) ----------
  function wrapCustomerActions() {
    const origVerifyOtp = window.verifyOtp;
    window.verifyOtp = async function () {
      const code = [0, 1, 2, 3, 4, 5].map((i) => (document.getElementById('otp-' + i)?.value || '')).join('');
      const phone = '+91 ' + String(window.state?.pendingPhone || '9841022334').replace(/\D/g, '').slice(-10);
      if (!online) return origVerifyOtp && origVerifyOtp();
      try {
        await api('POST', '/auth/otp/request', { phone }, { noAuth: true });
        const res = await api('POST', '/auth/otp/verify', { phone, otp: code }, { noAuth: true });
        token = res.access_token;
        currentUser = res.user;
        localStorage.setItem(TOKEN_KEY, token);
        await syncCustomer();
        notify(`Signed in as ${res.user.full_name} (JWT verified)`, 'success');
        if (typeof window.go === 'function') window.go('home', { clearStack: true });
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origAddToCart = window.addToCart;
    window.addToCart = async function (pid) {
      if (origAddToCart) origAddToCart(pid);
      if (!online || !token) return;
      try {
        await api('POST', '/cart/items', { product_id: pid, qty: 1 });
      } catch (e) {
        notify(`Cart sync: ${e.message}`, 'error');
        syncCustomer().then(safeRender);
      }
    };

    const origUpdateQty = window.updateQty;
    window.updateQty = async function (pid, delta) {
      if (origUpdateQty) origUpdateQty(pid, delta);
      if (!online || !token) return;
      const line = (window.state?.cart || []).find((c) => c.productId === pid);
      const qty = line ? Number(line.qty) : 0;
      try {
        if (qty <= 0) await api('DELETE', `/cart/items/${pid}`);
        else await api('PUT', `/cart/items/${pid}`, { qty });
      } catch (e) {
        notify(`Cart sync: ${e.message}`, 'error');
        syncCustomer().then(safeRender);
      }
    };

    const origRemoveOOS = window.removeOOSFromCart;
    window.removeOOSFromCart = async function () {
      if (origRemoveOOS) origRemoveOOS();
      if (!online || !token) return;
      try { await api('POST', '/cart/clear-oos'); } catch (_) {}
    };

    const origAcceptPrices = window.acceptCartPrices;
    window.acceptCartPrices = async function () {
      if (origAcceptPrices) origAcceptPrices();
      if (!online || !token) return;
      try { await api('POST', '/cart/accept-prices'); } catch (_) {}
    };

    const origFinalizeOrder = window.finalizeOrder;
    window.finalizeOrder = async function (method) {
      if (!online || !token) return origFinalizeOrder && origFinalizeOrder(method);
      const st = window.state;
      const addr = (st.addresses || []).find((a) => a.id === st.selectedAddressId);
      if (!addr) { notify('Select a delivery address first.', 'error'); return; }
      try {
        const order = await api('POST', '/orders', {
          address_id: addr.id.startsWith('ADR-') ? addr.id : null,
          address_override: addr.id.startsWith('ADR-') ? null : {
            label: addr.label,
            receiver_name: addr.name,
            phone: addr.phone,
            line1: addr.line1,
            landmark: addr.landmark || '',
            city: addr.city || 'Chennai',
            pin: addr.pin,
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
        notify(`Order ${order.id} saved in MySQL (₹${order.grand_total})`, 'success');
        broadcastSync('order_created');
        if (typeof window.go === 'function') window.go('confirmation', { clearStack: true });
        safeRender();
      } catch (e) {
        notify(`Checkout failed: ${e.message}`, 'error');
      }
    };

    const origConfirmCancel = window.confirmCancelOrder;
    window.confirmCancelOrder = async function (oid) {
      if (!online || !token) return origConfirmCancel && origConfirmCancel(oid);
      const reason = document.getElementById('can-rsn')?.value || 'Cancelled by customer';
      try {
        await api('POST', `/orders/${oid}/cancel`, { reason });
        if (typeof window.closeSheet === 'function') window.closeSheet();
        await syncCustomer();
        notify(`Order ${oid} cancelled in MySQL`, 'warn');
        broadcastSync('order_cancelled');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };
  }

  function wrapPartnerActions() {
    const origLogin = window.submitPartnerLogin;
    window.submitPartnerLogin = async function (e) {
      if (!online) return origLogin && origLogin(e);
      if (e && e.preventDefault) e.preventDefault();
      const ident = document.getElementById('login-id')?.value || document.getElementById('dp-phone')?.value || '';
      const pwd = document.getElementById('login-pwd')?.value || document.getElementById('dp-pwd')?.value || 'Partner@2026';
      const fallbackPhone = window.state?.partners?.find((p) => p.id === window.state.loginPickId)?.phone || '+91 98402 11045';
      try {
        const res = await api('POST', '/auth/login', { identifier: ident || fallbackPhone, password: pwd }, { noAuth: true });
        token = res.access_token;
        currentUser = res.user;
        localStorage.setItem(TOKEN_KEY, token);
        await syncPartner();
        notify(`Signed in as ${res.user.full_name}`, 'success');
        if (typeof window.go === 'function') window.go('home', { clearStack: true });
      } catch (err) {
        window.state.loginError = err.message;
        notify(err.message, 'error');
        safeRender();
      }
    };

    const origToggleAvail = window.toggleAvailability;
    window.toggleAvailability = async function () {
      if (!online || !token) return origToggleAvail && origToggleAvail();
      const me = (window.state?.partners || []).find((p) => p.id === window.state.activePartnerId);
      const next = !(me && me.available);
      try {
        await api('PATCH', '/delivery/availability', { is_available: next });
        await syncPartner();
        notify(next ? 'You are Online (MySQL synced)' : 'You are Offline (MySQL synced)', next ? 'success' : 'warn');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origMarkOFD = window.markOutForDelivery;
    window.markOutForDelivery = async function (oid) {
      if (!online || !token) return origMarkOFD && origMarkOFD(oid);
      try {
        await api('POST', `/delivery/orders/${oid}/start`);
        await syncPartner();
        notify(`${oid} marked Out for Delivery`, 'success');
        broadcastSync('order_ofd');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origCompletePrepaid = window.completePrepaidDelivery;
    window.completePrepaidDelivery = async function (oid) {
      if (!online || !token) return origCompletePrepaid && origCompletePrepaid(oid);
      try {
        await api('POST', `/delivery/orders/${oid}/complete`, {
          cod_collected: false,
          tendered_amount: 0,
          cash_confirmed_checkbox: false,
          note: window.state?.deliveryNote || 'Delivered prepaid order',
        });
        await syncPartner();
        notify(`Prepaid order ${oid} delivered in MySQL`, 'success');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origConfirmCod = window.confirmCodDelivery;
    window.confirmCodDelivery = async function (oid) {
      if (!online || !token) return origConfirmCod && origConfirmCod(oid);
      const tendered = Number(window.state?.codCashReceived || 0);
      const checked = Boolean(window.state?.codCheckConfirmed);
      try {
        await api('POST', `/delivery/orders/${oid}/complete`, {
          cod_collected: checked,
          tendered_amount: tendered,
          cash_confirmed_checkbox: checked,
          note: window.state?.codNote || `COD ₹${tendered} collected`,
        });
        window.state.codCashReceived = '';
        window.state.codCheckConfirmed = false;
        await syncPartner();
        notify(`COD order ${oid} completed & cash verified in MySQL`, 'success');
        broadcastSync('order_cod_delivered');
        if (typeof window.go === 'function') window.go('history', { clearStack: true });
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origSubmitIssue = window.submitIssue;
    window.submitIssue = async function (oid) {
      if (!online || !token) return origSubmitIssue && origSubmitIssue(oid);
      const issueType = document.getElementById('iss-type')?.value || 'Delivery Issue';
      const details = document.getElementById('iss-note')?.value || 'Reported from partner portal';
      try {
        await api('POST', `/delivery/orders/${oid}/issue`, { issue_type: issueType, details });
        if (typeof window.closeSheet === 'function') window.closeSheet();
        notify(`Issue reported to managers for ${oid}`, 'warn');
        await syncPartner();
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };
  }

  function wrapStaffActions() {
    const origToggleStock = window.toggleStock;
    window.toggleStock = async function (id) {
      if (!online || !token) return origToggleStock && origToggleStock(id);
      const p = (window.state?.products || []).find((x) => x.id === id);
      if (!p) return;
      try {
        await api('PATCH', `/catalog/products/${id}/stock`, { in_stock: !p.inStock });
        await syncStaffPortal();
        notify(`${p.name} stock updated in MySQL`, 'success');
        broadcastSync('stock_updated');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origBulkStock = window.bulkStock;
    window.bulkStock = async function (val) {
      if (!online || !token) return origBulkStock && origBulkStock(val);
      const checked = Array.from(document.querySelectorAll('.inv-chk:checked')).map((el) => el.value);
      const targetIds = checked.length ? checked : (window.state?.products || []).map((p) => p.id);
      try {
        await api('POST', '/catalog/products/bulk-stock', {
          items: targetIds.map((pid) => ({ product_id: pid, in_stock: Boolean(val) })),
        });
        await syncStaffPortal();
        notify(`Bulk stock updated (${targetIds.length} SKUs)`, 'success');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origSaveProduct = window.saveProduct;
    window.saveProduct = async function (id) {
      if (!online || !token) return origSaveProduct && origSaveProduct(id);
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
        notify(`Product ${payload.name} saved in MySQL`, 'success');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origTransition = window.transitionOrder;
    window.transitionOrder = async function (orderId, newStatus) {
      if (!online || !token) return origTransition && origTransition(orderId, newStatus);
      try {
        await api('PATCH', `/orders/${orderId}/status`, { status: newStatus });
        await syncStaffPortal();
        notify(`${orderId} → ${newStatus} saved in MySQL`, 'success');
        broadcastSync('order_status');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origConfirmCancel = window.confirmCancel;
    window.confirmCancel = async function (orderId) {
      if (!online || !token) return origConfirmCancel && origConfirmCancel(orderId);
      const reason = document.getElementById('can-reason')?.value || 'Cancelled by staff';
      const note = document.getElementById('can-note')?.value || '';
      try {
        await api('POST', `/orders/${orderId}/cancel`, { reason: note ? `${reason} — ${note}` : reason });
        if (typeof window.closeModal === 'function') window.closeModal();
        await syncStaffPortal();
        notify(`${orderId} cancelled in MySQL`, 'warn');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origAssign = window.assignPartner;
    window.assignPartner = async function (orderId, partnerId) {
      if (!online || !token) return origAssign && origAssign(orderId, partnerId);
      try {
        await api('POST', `/orders/${orderId}/assign`, { partner_id: partnerId });
        await syncStaffPortal();
        notify(`Assigned ${orderId} → ${partnerId} in MySQL`, 'success');
        broadcastSync('order_assigned');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origRetryRefund = window.retryRefund;
    window.retryRefund = async function (id) {
      if (!online || !token) return origRetryRefund && origRetryRefund(id);
      try {
        const res = await api('POST', `/refunds/${id}/retry`);
        await syncStaffPortal();
        notify(`Refund ${id}: ${res.status} (idempotent key preserved)`, 'success');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origToggleZone = window.toggleGpsZone;
    window.toggleGpsZone = async function (pin) {
      if (!online || !token) return origToggleZone && origToggleZone(pin);
      const z = (window.state?.gpsZones || []).find((x) => x.pin === pin);
      try {
        await api('PUT', `/gps/zones/${pin}`, { is_active: !(z && z.active) });
        await syncStaffPortal();
        notify(`GPS zone ${pin} updated in MySQL`, 'success');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origUpdateRadius = window.updateGpsZoneRadius;
    window.updateGpsZoneRadius = async function (pin, val) {
      if (!online || !token) return origUpdateRadius && origUpdateRadius(pin, val);
      try {
        await api('PUT', `/gps/zones/${pin}`, { radius_km: Number(val) });
        await syncStaffPortal();
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origBreakGlass = window.toggleOffDutyBreakGlass;
    window.toggleOffDutyBreakGlass = async function () {
      if (!online || !token) return origBreakGlass && origBreakGlass();
      const next = !(window.state?.gpsPolicy?.adminBreakGlass);
      try {
        await api('POST', '/gps/break-glass', {
          enabled: next,
          reason: next ? 'Emergency dispatch check from Admin portal' : 'Closing emergency visibility window',
        });
        await syncStaffPortal();
        notify(`Break-glass ${next ? 'ENABLED' : 'DISABLED'} (audit logged)`, 'warn');
        safeRender();
      } catch (e) {
        notify(e.message, 'error');
      }
    };

    const origMarkAllRead = window.markAllNotifsRead;
    window.markAllNotifsRead = async function () {
      if (origMarkAllRead) origMarkAllRead();
      if (!online || !token) return;
      try { await api('POST', '/notifications/read-all'); } catch (_) {}
    };
  }

  // ---------- Floating Live API Status Pill ----------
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
      'padding:6px 10px', 'max-width:300px', 'backdrop-filter:blur(6px)',
    ].join(';');
    document.body.appendChild(el);
    updateBadge();
  }

  function updateBadge() {
    const el = document.getElementById('fk-api-pill');
    if (!el) return;
    const dotColor = online ? '#16a34a' : '#dc2626';
    const statusLabel = syncing
      ? 'Syncing...'
      : online
        ? `Live MySQL (${currentUser ? currentUser.id : PORTAL.toUpperCase()})`
        : 'API Offline (Demo Mode)';
    el.innerHTML = `
      <div style="display:flex;align-items:center;gap:7px;">
        <span style="width:8px;height:8px;border-radius:50%;background:${dotColor};display:inline-block;flex-shrink:0;"></span>
        <strong style="font-weight:700;cursor:pointer;" id="fk-pill-toggle">${statusLabel}</strong>
        <button id="fk-pill-sync" style="margin-left:auto;border:1px solid #cbd5e1;background:#f8fafc;border-radius:6px;padding:2px 7px;font-size:10.5px;cursor:pointer;">Sync</button>
      </div>
      ${badgeExpanded ? `
        <div style="margin-top:6px;padding-top:6px;border-top:1px solid #e2e8f0;color:#475569;font-size:10.5px;">
          <div>Portal: <b>${PORTAL}</b> · Role: <b>${currentUser?.role || '—'}</b></div>
          <div>API: <code>${API_BASE}</code></div>
          <div>Last sync: <b>${lastSyncTime || 'pending'}</b></div>
          <div style="margin-top:5px;display:flex;gap:6px;">
            <a href="${ORIGIN}/apps/" style="color:#15803d;text-decoration:none;font-weight:600;">All 4 Apps</a>
            <span>·</span>
            <a href="${ORIGIN}/docs" target="_blank" style="color:#2563eb;text-decoration:none;font-weight:600;">Swagger</a>
          </div>
        </div>` : ''}
    `;
    document.getElementById('fk-pill-toggle').onclick = () => { badgeExpanded = !badgeExpanded; updateBadge(); };
    document.getElementById('fk-pill-sync').onclick = () => syncNow(true);
  }

  // ---------- Boot ----------
  window.FK_API = { api, syncNow, checkHealth, portal: PORTAL, apiBase: API_BASE };

  function boot() {
    mountBadge();
    if (PORTAL === 'customer') wrapCustomerActions();
    else if (PORTAL === 'partner') wrapPartnerActions();
    else wrapStaffActions();

    syncNow(false);
    autoSyncTimer = setInterval(() => {
      if (online && document.visibilityState === 'visible') syncNow(false);
    }, 12000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
