/**
 * FreshKart Production Live GPS & Interactive Street Map Engine
 *
 * Uses:
 *  - Leaflet 1.9.4 + OpenStreetMap street tiles (zero API key, works worldwide)
 *  - OSRM (router.project-osrm.org) real road routing & ETA
 *  - Nominatim reverse geocoding (auto-fills street, city & 6-digit PIN)
 *  - Real browser/device Geolocation (navigator.geolocation)
 *  - Live backend polling (/orders/{id}/tracking & /gps/fleet)
 *
 * Zero fake SVG maps, zero dummy coordinates, zero simulated dots.
 */
(() => {
  'use strict';

  const scriptEl = document.currentScript || document.querySelector('script[data-lm-portal]');
  const PORTAL = (scriptEl && scriptEl.getAttribute('data-lm-portal')) || 'customer';

  const LEAFLET_CSS = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
  const LEAFLET_JS = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
  const TILE_URL = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
  const INDIA_CENTER = [13.0827, 80.2707];

  let leafletReadyPromise = null;
  let activeMaps = {};
  let pollTimer = null;
  let lastOrderTrackingId = null;
  let partnerRouteCache = {};

  function loadLeaflet() {
    if (window.L && typeof window.L.map === 'function') return Promise.resolve(window.L);
    if (leafletReadyPromise) return leafletReadyPromise;
    leafletReadyPromise = new Promise((resolve, reject) => {
      if (!document.querySelector('link[data-fk-leaflet]')) {
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = LEAFLET_CSS;
        link.setAttribute('data-fk-leaflet', '1');
        document.head.appendChild(link);
      }
      const s = document.createElement('script');
      s.src = LEAFLET_JS;
      s.async = true;
      s.onload = () => resolve(window.L);
      s.onerror = () => reject(new Error('Failed to load Leaflet map library. Check internet connection.'));
      document.head.appendChild(s);
    });
    return leafletReadyPromise;
  }

  function injectMapStyles() {
    if (document.getElementById('fk-live-map-css')) return;
    const style = document.createElement('style');
    style.id = 'fk-live-map-css';
    style.textContent = `
      .fk-lm-box {
        border-radius: 14px;
        overflow: hidden;
        border: 1px solid #cbd5e1;
        background: #f8fafc;
        position: relative;
        font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      }
      .fk-lm-canvas { width: 100%; height: 240px; background: #e2e8f0; }
      .fk-lm-canvas.tall { height: 340px; }
      .fk-lm-canvas.fleet { height: 420px; }
      .fk-lm-bar {
        display: flex; align-items: center; justify-content: space-between;
        flex-wrap: wrap; gap: 6px; padding: 8px 10px;
        background: #fff; border-top: 1px solid #e2e8f0; font-size: 11.5px; color: #334155;
      }
      .fk-lm-pill {
        display: inline-flex; align-items: center; gap: 5px;
        padding: 3px 8px; border-radius: 999px; font-weight: 700; font-size: 10.5px;
      }
      .fk-lm-pill.ok { background: #dcfce7; color: #166534; }
      .fk-lm-pill.wait { background: #fef3c7; color: #92400e; }
      .fk-lm-pill.off { background: #f1f5f9; color: #475569; }
      .fk-lm-btn {
        border: 0; border-radius: 8px; padding: 5px 10px; font-size: 11px;
        font-weight: 700; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;
      }
      .fk-lm-btn.gmap { background: #2563eb; color: #fff; }
      .fk-lm-btn.loc { background: #059669; color: #fff; }
      .fk-dot-rider {
        width: 18px; height: 18px; border-radius: 50%; background: #059669;
        border: 3px solid #fff; box-shadow: 0 2px 8px rgba(5,150,105,0.6);
      }
      .fk-dot-dest {
        width: 16px; height: 16px; border-radius: 50%; background: #dc2626;
        border: 3px solid #fff; box-shadow: 0 2px 8px rgba(220,38,38,0.5);
      }
      .fk-tbt-night .leaflet-tile-pane {
        filter: invert(0.92) hue-rotate(180deg) brightness(0.92) contrast(0.95);
      }
      .nav-map-stage .leaflet-control-attribution {
        font-size: 9px;
      }
    `;
    document.head.appendChild(style);
  }

  function makeIcon(L, cls, label = '') {
    return L.divIcon({
      className: 'fk-lm-marker',
      html: label
        ? `<div style="display:flex;flex-direction:column;align-items:center;"><div class="${cls}"></div><span style="margin-top:2px;background:#0f172a;color:#fff;font-size:10px;font-weight:700;padding:1px 5px;border-radius:4px;white-space:nowrap;">${label}</span></div>`
        : `<div class="${cls}"></div>`,
      iconSize: [24, 24],
      iconAnchor: [12, 12],
    });
  }

  function mapOsrmManeuver(step) {
    const m = (step && step.maneuver) || {};
    const type = m.type || '';
    const mod = m.modifier || '';
    if (type === 'arrive') return 'arrive';
    if (mod.includes('slight right')) return 'slight-right';
    if (mod.includes('slight left')) return 'slight-left';
    if (mod.includes('right')) return 'right';
    if (mod.includes('left')) return 'left';
    return 'straight';
  }

  function formatOsrmStepText(step) {
    const m = (step && step.maneuver) || {};
    const name = (step && step.name) ? step.name.trim() : '';
    const type = m.type || 'continue';
    const mod = (m.modifier || '').replace('-', ' ');
    if (type === 'arrive') return 'Arrive at customer doorstep';
    if (type === 'depart') return name ? `Head on ${name}` : 'Start toward destination';
    if (type === 'roundabout' || type === 'rotary') return name ? `Take roundabout onto ${name}` : 'Take the roundabout';
    if (type === 'turn' && mod) return name ? `Turn ${mod} onto ${name}` : `Turn ${mod}`;
    if (name) return `Continue on ${name}`;
    return mod ? `Continue ${mod}` : 'Continue on route';
  }

  async function fetchOsrmRoute(lat1, lng1, lat2, lng2, useAlt = false) {
    try {
      const url = `https://router.project-osrm.org/route/v1/driving/${lng1},${lat1};${lng2},${lat2}?overview=full&geometries=geojson&steps=true&alternatives=true`;
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) return null;
      const data = await res.json();
      const routes = (data && data.routes) || [];
      if (!routes.length) return null;
      const chosenIdx = useAlt && routes.length > 1 ? 1 : 0;
      const route = routes[chosenIdx];
      const leg = (route.legs && route.legs[0]) || {};
      const steps = (leg.steps || []).map((st) => ({
        type: mapOsrmManeuver(st),
        text: formatOsrmStepText(st),
        street: st.name || '',
        distKm: Number(((st.distance || 0) / 1000).toFixed(3)),
      }));
      return {
        coords: route.geometry.coordinates.map(([lng, lat]) => [lat, lng]),
        distanceKm: Number((route.distance / 1000).toFixed(2)),
        etaMins: Math.max(1, Math.round(route.duration / 60)),
        steps,
        label: leg.summary || (chosenIdx === 1 ? 'Alternate road route' : 'Fastest road route'),
        isAlt: chosenIdx === 1,
        alternativesCount: routes.length,
      };
    } catch (_) {
      return null;
    }
  }

  function formatShortDistKm(km) {
    if (km == null || Number.isNaN(km)) return '--';
    if (km < 1) return `${Math.max(20, Math.round((km * 1000) / 10) * 10)} m`;
    return `${km.toFixed(1)} km`;
  }

  function formatEtaClock(minsAhead) {
    const d = new Date(Date.now() + minsAhead * 60000);
    return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
  }

  function escHtml(s) {
    return String(s || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  async function reverseGeocode(lat, lng) {
    try {
      const url = `https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}&addressdetails=1`;
      const res = await fetch(url, { headers: { 'Accept-Language': 'en' } });
      if (!res.ok) return null;
      const data = await res.json();
      const addr = data.address || {};
      const city = addr.city || addr.town || addr.village || addr.state_district || addr.county || '';
      const pin = (addr.postcode || '').replace(/\D/g, '').slice(0, 6);
      const lineParts = [addr.house_number, addr.road, addr.neighbourhood || addr.suburb].filter(Boolean);
      const line1 = lineParts.join(', ') || (data.display_name || '').split(',').slice(0, 3).join(', ');
      return { line1, city, pin, displayName: data.display_name || '' };
    } catch (_) {
      return null;
    }
  }

  function destroyMap(key) {
    if (activeMaps[key]) {
      try { activeMaps[key].map.remove(); } catch (_) {}
      delete activeMaps[key];
    }
  }

  function ensureMap(L, key, containerEl, center, zoom = 14) {
    if (activeMaps[key] && activeMaps[key].el === containerEl) {
      return activeMaps[key];
    }
    destroyMap(key);
    const map = L.map(containerEl, { zoomControl: true, attributionControl: true }).setView(center, zoom);
    L.tileLayer(TILE_URL, {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap',
    }).addTo(map);
    const layer = L.layerGroup().addTo(map);
    activeMaps[key] = { map, layer, el: containerEl };
    setTimeout(() => { try { map.invalidateSize(); } catch (_) {} }, 120);
    return activeMaps[key];
  }

  function apiFetch(path) {
    if (window.FK_API && typeof window.FK_API.api === 'function') {
      return window.FK_API.api('GET', path);
    }
    return Promise.reject(new Error('API bridge not ready'));
  }

  // ---------- 1. CUSTOMER: Address Pin Picker (Draggable + Reverse Geocode) ----------
  async function mountCustomerPinPicker() {
    const lineInp = document.getElementById('af-line1');
    if (!lineInp) { destroyMap('cust-pick'); return; }
    const fakeCard = document.querySelector('.gps-map-card');
    const hostCard = fakeCard || document.getElementById('fk-cust-pick-wrap');
    if (!hostCard) {
      const form = lineInp.closest('form');
      if (!form) return;
      const box = document.createElement('div');
      box.id = 'fk-cust-pick-wrap';
      box.className = 'fk-lm-box';
      box.innerHTML = `
        <div id="fk-cust-pick-canvas" class="fk-lm-canvas"></div>
        <div class="fk-lm-bar">
          <span id="fk-cust-pick-info" class="fk-lm-pill off">Tap map or Locate Me to pin doorstep</span>
          <button type="button" id="fk-cust-pick-btn" class="fk-lm-btn loc">📍 Locate Me</button>
        </div>`;
      const pinStatus = document.getElementById('pin-status');
      if (pinStatus) pinStatus.insertAdjacentElement('afterend', box);
      else form.insertBefore(box, form.querySelector('button[type="submit"]'));
    } else if (fakeCard && !fakeCard.dataset.fkLiveReplaced) {
      fakeCard.dataset.fkLiveReplaced = '1';
      fakeCard.className = 'fk-lm-box';
      fakeCard.innerHTML = `
        <div id="fk-cust-pick-canvas" class="fk-lm-canvas"></div>
        <div class="fk-lm-bar">
          <span id="fk-cust-pick-info" class="fk-lm-pill ok">Drag pin to adjust doorstep</span>
          <button type="button" id="fk-cust-pick-btn" class="fk-lm-btn loc">📍 Use My GPS</button>
        </div>`;
    }

    const canvas = document.getElementById('fk-cust-pick-canvas');
    if (!canvas || activeMaps['cust-pick']?.el === canvas) return;

    try {
      const L = await loadLeaflet();
      const st = window.state;
      const initLat = st?.locPermission?.granted && st?.mapPickPin?.lat ? Number(st.mapPickPin.lat) : INDIA_CENTER[0];
      const initLng = st?.locPermission?.granted && st?.mapPickPin?.lng ? Number(st.mapPickPin.lng) : INDIA_CENTER[1];
      const entry = ensureMap(L, 'cust-pick', canvas, [initLat, initLng], st?.locPermission?.granted ? 16 : 11);

      let marker = L.marker([initLat, initLng], { draggable: true }).addTo(entry.layer);
      const applyCoords = async (lat, lng, shouldGeocode = true) => {
        if (window.state) {
          window.state.locPermission = { granted: true, scope: 'fine', disclosed: true };
          window.state.mapPickPin = { lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) };
        }
        marker.setLatLng([lat, lng]);
        entry.map.setView([lat, lng], Math.max(entry.map.getZoom(), 16));
        const info = document.getElementById('fk-cust-pick-info');
        if (info) { info.className = 'fk-lm-pill ok'; info.textContent = `📍 ${lat.toFixed(5)}, ${lng.toFixed(5)}`; }
        if (shouldGeocode) {
          const geo = await reverseGeocode(lat, lng);
          if (geo) {
            const l1 = document.getElementById('af-line1');
            const ct = document.getElementById('af-city');
            const pn = document.getElementById('af-pin');
            if (l1 && geo.line1) l1.value = geo.line1;
            if (ct && geo.city) ct.value = geo.city;
            if (pn && /^\d{6}$/.test(geo.pin)) {
              pn.value = geo.pin;
              if (typeof window.checkPinLive === 'function') window.checkPinLive(geo.pin);
            }
            if (info) info.textContent = `📍 ${geo.city || 'Pinned'} ${geo.pin || ''}`.trim();
          }
        }
      };

      marker.on('dragend', () => {
        const p = marker.getLatLng();
        applyCoords(p.lat, p.lng, true);
      });
      entry.map.on('click', (e) => applyCoords(e.latlng.lat, e.latlng.lng, true));

      const btn = document.getElementById('fk-cust-pick-btn');
      if (btn) {
        btn.onclick = () => {
          if (!navigator.geolocation) {
            if (typeof window.toast === 'function') window.toast('GPS unavailable on this browser', 'warn');
            return;
          }
          btn.textContent = 'Locating…';
          navigator.geolocation.getCurrentPosition(
            (pos) => {
              btn.textContent = '📍 Use My GPS';
              applyCoords(pos.coords.latitude, pos.coords.longitude, true);
            },
            (err) => {
              btn.textContent = '📍 Use My GPS';
              if (typeof window.toast === 'function') window.toast('GPS error: ' + err.message, 'warn');
            },
            { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 }
          );
        };
      }
    } catch (err) {
      console.warn('[LiveMap]', err);
    }
  }

  // ---------- 2. CUSTOMER: Live Order Tracking Map ----------
  async function mountOrderTrackingMap(orderId) {
    const fakeCard = document.querySelector('.gps-map-card');
    const body = document.getElementById('app-body');
    if (!body || !orderId) return;

    let wrap = document.getElementById('fk-order-track-wrap');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.id = 'fk-order-track-wrap';
      wrap.className = 'fk-lm-box';
      wrap.style.margin = '0 0 12px';
      wrap.innerHTML = `
        <div id="fk-order-track-canvas" class="fk-lm-canvas tall"></div>
        <div class="fk-lm-bar">
          <span id="fk-order-track-status" class="fk-lm-pill wait">Checking live GPS…</span>
          <span id="fk-order-track-eta" style="font-weight:700;color:#0f172a;"></span>
        </div>`;
      if (fakeCard) fakeCard.replaceWith(wrap);
      else {
        const target = body.querySelector('.pad .m-card');
        if (target) target.insertAdjacentElement('afterend', wrap);
        else body.prepend(wrap);
      }
    }

    try {
      const data = await apiFetch(`/orders/${orderId}/tracking`);
      const statusEl = document.getElementById('fk-order-track-status');
      const etaEl = document.getElementById('fk-order-track-eta');
      const canvas = document.getElementById('fk-order-track-canvas');
      if (!canvas || !statusEl) return;

      if (!data.allowed) {
        statusEl.className = 'fk-lm-pill off';
        statusEl.textContent = data.reason || 'Live tracking inactive for this order stage.';
        if (etaEl) etaEl.textContent = '';
        canvas.style.display = 'none';
        return;
      }

      canvas.style.display = 'block';
      const L = await loadLeaflet();
      const hasRider = data.has_live_gps && data.current_lat != null && data.current_lng != null;
      const hasDest = data.destination_lat != null && data.destination_lng != null;
      const center = hasRider ? [data.current_lat, data.current_lng] : hasDest ? [data.destination_lat, data.destination_lng] : INDIA_CENTER;
      const entry = ensureMap(L, 'order-track', canvas, center, hasRider || hasDest ? 14 : 11);
      entry.layer.clearLayers();

      const bounds = [];
      if (hasRider) {
        L.marker([data.current_lat, data.current_lng], { icon: makeIcon(L, 'fk-dot-rider', data.partner_name || 'Rider') })
          .bindPopup(`<b>${data.partner_name || 'Delivery Partner'}</b><br/>Speed: ${data.speed_kmph ?? 0} km/h`)
          .addTo(entry.layer);
        bounds.push([data.current_lat, data.current_lng]);
      }
      if (hasDest) {
        L.marker([data.destination_lat, data.destination_lng], { icon: makeIcon(L, 'fk-dot-dest', 'Drop') })
          .bindPopup(`Delivery Location (${orderId})`)
          .addTo(entry.layer);
        bounds.push([data.destination_lat, data.destination_lng]);
      }

      if (hasRider && hasDest) {
        const route = await fetchOsrmRoute(data.current_lat, data.current_lng, data.destination_lat, data.destination_lng);
        if (route) {
          L.polyline(route.coords, { color: '#059669', weight: 5, opacity: 0.9 }).addTo(entry.layer);
          statusEl.className = 'fk-lm-pill ok';
          statusEl.textContent = `🟢 Live GPS · ${data.partner_name || 'Rider'}`;
          if (etaEl) etaEl.textContent = `${route.distanceKm} km · ~${route.etaMins} min`;
        } else {
          L.polyline([[data.current_lat, data.current_lng], [data.destination_lat, data.destination_lng]], { color: '#059669', weight: 4, dashArray: '6,8' }).addTo(entry.layer);
          statusEl.className = 'fk-lm-pill ok';
          statusEl.textContent = `🟢 Live GPS · ${data.partner_name || 'Rider'}`;
          if (etaEl && data.remaining_km != null) etaEl.textContent = `${data.remaining_km} km · ~${data.eta_mins} min`;
        }
      } else if (hasRider) {
        statusEl.className = 'fk-lm-pill ok';
        statusEl.textContent = `🟢 Live Rider GPS (${data.partner_name || 'Rider'})`;
        if (etaEl) etaEl.textContent = `${data.current_lat.toFixed(4)}, ${data.current_lng.toFixed(4)}`;
      } else {
        statusEl.className = 'fk-lm-pill wait';
        statusEl.textContent = 'Waiting for rider device GPS fix…';
        if (etaEl) etaEl.textContent = data.status;
      }

      if (bounds.length === 2) entry.map.fitBounds(bounds, { padding: [36, 36], maxZoom: 16 });
      else if (bounds.length === 1) entry.map.setView(bounds[0], 15);
    } catch (err) {
      console.warn('[LiveMap tracking]', err);
    }
  }

  // ---------- 3. DELIVERY PARTNER: Live Device GPS & Full-Screen Turn-by-Turn Map ----------
  async function mountPartnerTurnByTurnMap(order, useAltOverride) {
    const canvas = document.getElementById('fk-tbt-live-map');
    if (!canvas || !order) return;

    const useAlt = useAltOverride !== undefined
      ? !!useAltOverride
      : Boolean(window.state?.navUseAlt && window.state.navUseAlt[order.id]);

    canvas.classList.toggle('fk-tbt-night', Boolean(window.state?.navNight));

    try {
      const L = await loadLeaflet();
      const nav = await apiFetch(`/delivery/orders/${order.id}/navigation?alt=${useAlt ? 'true' : 'false'}`);
      const hasRider = Boolean(nav.has_live_gps && nav.current_lat != null && nav.current_lng != null);
      const hasDest = nav.destination_lat != null && nav.destination_lng != null;

      // Update both Google Maps buttons with the real backend URL
      const gmapsFab = document.getElementById('fk-tbt-gmaps-fab');
      const gmapsInline = document.getElementById('fk-tbt-gmaps-inline');
      if (nav.google_maps_url) {
        if (gmapsFab) gmapsFab.href = nav.google_maps_url;
        if (gmapsInline) gmapsInline.href = nav.google_maps_url;
      }

      const center = hasRider
        ? [nav.current_lat, nav.current_lng]
        : hasDest
          ? [nav.destination_lat, nav.destination_lng]
          : INDIA_CENTER;
      const entry = ensureMap(L, 'partner-tbt', canvas, center, hasRider || hasDest ? 15 : 11);
      entry.layer.clearLayers();
      const bounds = [];

      if (hasRider) {
        L.marker([nav.current_lat, nav.current_lng], { icon: makeIcon(L, 'fk-dot-rider', 'You') })
          .bindPopup(`<b>Live Device GPS</b><br/>Speed: ${nav.speed_kmph ?? 0} km/h<br/>Accuracy: ±${Math.round(nav.accuracy_m || 10)} m`)
          .addTo(entry.layer);
        if (nav.accuracy_m) {
          L.circle([nav.current_lat, nav.current_lng], {
            radius: Math.min(200, nav.accuracy_m),
            color: '#059669',
            weight: 1,
            fillOpacity: 0.14,
          }).addTo(entry.layer);
        }
        bounds.push([nav.current_lat, nav.current_lng]);
      }

      if (hasDest) {
        L.marker([nav.destination_lat, nav.destination_lng], { icon: makeIcon(L, 'fk-dot-dest', 'Drop') })
          .bindPopup(`<b>${escHtml(order.customerName)}</b><br/>${escHtml(order.addressSnapshot || ('PIN ' + order.pin))}`)
          .addTo(entry.layer);
        bounds.push([nav.destination_lat, nav.destination_lng]);
      }

      const distEl = document.querySelector('.nav-dist-big');
      const streetEl = document.querySelector('.nav-street-main');
      const routeLabelEl = document.getElementById('fk-tbt-route-label');
      const etaEl = document.querySelector('.nav-eta-main');
      const subEl = document.querySelector('.nav-eta-sub');
      const speedEl = document.querySelector('.nav-speed-pill strong');
      const pillEl = document.getElementById('fk-tbt-gps-pill');
      const arrivedSlot = document.getElementById('fk-tbt-arrived-slot');
      const bannerEl = document.querySelector('.nav-top-banner');

      if (speedEl) speedEl.textContent = hasRider ? String(Math.round(nav.speed_kmph || 0)) : '0';

      let route = null;
      if (hasRider && hasDest) {
        route = await fetchOsrmRoute(nav.current_lat, nav.current_lng, nav.destination_lat, nav.destination_lng, useAlt);
        if (route) {
          L.polyline(route.coords, {
            color: window.state?.navTraffic ? '#059669' : '#2563eb',
            weight: 6,
            opacity: 0.92,
          }).addTo(entry.layer);
        } else {
          L.polyline([[nav.current_lat, nav.current_lng], [nav.destination_lat, nav.destination_lng]], {
            color: '#2563eb',
            weight: 4,
            dashArray: '6,8',
          }).addTo(entry.layer);
        }
      }

      const remainingKm = route ? route.distanceKm : nav.remaining_km;
      const etaMins = route ? route.etaMins : nav.eta_mins;
      const arrived = Boolean(hasRider && hasDest && (nav.arrived || (remainingKm != null && remainingKm <= 0.15)));

      partnerRouteCache[order.id] = {
        steps: route ? route.steps : [],
        label: route ? route.label : nav.route_label,
        distanceKm: remainingKm,
        etaMins,
        googleMapsUrl: nav.google_maps_url,
      };

      if (bannerEl) {
        bannerEl.classList.remove('rerouting');
        bannerEl.classList.toggle('arrived', arrived);
      }

      if (arrived) {
        if (distEl) distEl.textContent = 'Arrived!';
        if (streetEl) streetEl.textContent = `${order.customerName} · ${order.landmark || 'Doorstep drop'}`;
        if (etaEl) etaEl.innerHTML = '0 min <span style="font-size:13px;font-weight:700;color:var(--muted);">(<150 m)</span>';
        if (subEl) subEl.textContent = `Arrival Now · ${order.customerName} · PIN ${order.pin}`;
        if (arrivedSlot) {
          const isCOD = order.paymentMethod === 'COD' && !order.codCollected;
          arrivedSlot.innerHTML = `
            <div class="nav-arrived-banner">
              <div style="min-width:0;">
                <div class="fw-800" style="font-size:13px;">You have arrived!</div>
                <div style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escHtml(order.addressSnapshot || '')}</div>
              </div>
              ${isCOD
                ? `<button class="btn btn-amber btn-sm" onclick="releaseWakeLock();go('cod-confirm',{orderId:'${order.id}'})">Collect Cash</button>`
                : `<button class="btn btn-primary btn-sm" onclick="releaseWakeLock();go('delivery-status',{orderId:'${order.id}'})">Deliver</button>`}
            </div>`;
        }
      } else if (hasRider && hasDest && remainingKm != null) {
        if (arrivedSlot) arrivedSlot.innerHTML = '';
        const firstStep = route && route.steps && route.steps[0];
        if (distEl) distEl.textContent = firstStep ? formatShortDistKm(firstStep.distKm || remainingKm) : formatShortDistKm(remainingKm);
        if (streetEl) streetEl.textContent = firstStep ? firstStep.text : 'Follow live route to customer';
        if (etaEl) etaEl.innerHTML = `${etaMins} min <span style="font-size:13px;font-weight:700;color:var(--muted);">(${remainingKm.toFixed(2)} km)</span>`;
        if (subEl) subEl.textContent = `Arrival ~${formatEtaClock(etaMins)} · ${order.customerName} · PIN ${order.pin}`;
        if (routeLabelEl) routeLabelEl.textContent = (route && route.label) || nav.route_label || 'Live road route (OSRM)';
      } else if (hasRider) {
        if (arrivedSlot) arrivedSlot.innerHTML = '';
        if (distEl) distEl.textContent = 'GPS Live';
        if (streetEl) streetEl.textContent = 'Destination pin unavailable — open Google Maps';
        if (etaEl) etaEl.innerHTML = '-- min <span style="font-size:13px;font-weight:700;color:var(--muted);">(-- km)</span>';
      } else {
        if (arrivedSlot) arrivedSlot.innerHTML = '';
        if (distEl) distEl.textContent = 'Live GPS';
        if (streetEl) streetEl.textContent = 'Allow Location permission to begin live routing…';
        if (etaEl) etaEl.innerHTML = '-- min <span style="font-size:13px;font-weight:700;color:var(--muted);">(-- km)</span>';
        if (routeLabelEl) routeLabelEl.textContent = 'Waiting for rider device GPS fix…';
      }

      if (pillEl) {
        if (hasRider) {
          pillEl.style.color = '#166534';
          pillEl.textContent = `🟢 Live GPS ±${Math.round(nav.accuracy_m || 10)}m · ${nav.recorded_at ? 'Updated' : 'Active'}`;
        } else {
          pillEl.style.color = '#92400e';
          pillEl.textContent = 'Waiting for device GPS fix…';
        }
      }

      if (window.state?.navFollow && hasRider) {
        entry.map.setView([nav.current_lat, nav.current_lng], 16);
      } else if (bounds.length === 2) {
        entry.map.fitBounds(bounds, { padding: [42, 42], maxZoom: 16 });
      } else if (bounds.length === 1) {
        entry.map.setView(bounds[0], 15);
      }
      setTimeout(() => { try { entry.map.invalidateSize(); } catch (_) {} }, 120);
    } catch (err) {
      console.warn('[LiveMap partner TBT]', err);
    }
  }

  async function mountPartnerLiveMap() {
    const body = document.getElementById('app-body');
    if (!body) return;
    const oid = window.state?.selectedOrderId;
    const order = (window.state?.orders || []).find((o) => o.id === oid);

    // 3a. Full-screen Start Navigation screen (.nav-map-stage / #fk-tbt-live-map)
    if (document.getElementById('fk-tbt-live-map') && order && ['Assigned', 'Out for Delivery'].includes(order.status)) {
      await mountPartnerTurnByTurnMap(order);
      return;
    }

    // 3b. Inline GPS card on Delivery Status / GPS overview screen
    const fakeCard = document.querySelector('.gps-map-card');
    if (!fakeCard && !document.getElementById('fk-partner-map-wrap')) return;
    if (!order || !['Assigned', 'Out for Delivery'].includes(order.status)) return;

    let wrap = document.getElementById('fk-partner-map-wrap');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.id = 'fk-partner-map-wrap';
      wrap.className = 'fk-lm-box';
      wrap.style.margin = '0 0 12px';
      wrap.innerHTML = `
        <div id="fk-partner-map-canvas" class="fk-lm-canvas tall"></div>
        <div class="fk-lm-bar">
          <span id="fk-partner-gps-status" class="fk-lm-pill wait">Reading device GPS…</span>
          <a id="fk-partner-gmaps-link" class="fk-lm-btn gmap" target="_blank" rel="noopener">🧭 Google Maps</a>
        </div>`;
      if (fakeCard) fakeCard.replaceWith(wrap);
    }

    const canvas = document.getElementById('fk-partner-map-canvas');
    if (!canvas) return;
    try {
      const L = await loadLeaflet();
      const tracking = await apiFetch(`/orders/${order.id}/tracking`);
      const hasRider = tracking.has_live_gps && tracking.current_lat != null;
      const hasDest = tracking.destination_lat != null && tracking.destination_lng != null;
      const gmaps = document.getElementById('fk-partner-gmaps-link');
      const statusEl = document.getElementById('fk-partner-gps-status');

      if (gmaps) {
        const destQ = hasDest ? `${tracking.destination_lat},${tracking.destination_lng}` : encodeURIComponent(order.addressSnapshot || order.pin);
        const origQ = hasRider ? `&origin=${tracking.current_lat},${tracking.current_lng}` : '';
        gmaps.href = `https://www.google.com/maps/dir/?api=1${origQ}&destination=${destQ}&travelmode=two-wheeler`;
      }

      const center = hasRider ? [tracking.current_lat, tracking.current_lng] : hasDest ? [tracking.destination_lat, tracking.destination_lng] : INDIA_CENTER;
      const entry = ensureMap(L, 'partner-nav', canvas, center, hasRider || hasDest ? 15 : 11);
      entry.layer.clearLayers();
      const bounds = [];

      if (hasRider) {
        L.marker([tracking.current_lat, tracking.current_lng], { icon: makeIcon(L, 'fk-dot-rider', 'You') }).addTo(entry.layer);
        if (tracking.accuracy_m) {
          L.circle([tracking.current_lat, tracking.current_lng], { radius: Math.min(200, tracking.accuracy_m), color: '#059669', weight: 1, fillOpacity: 0.12 }).addTo(entry.layer);
        }
        bounds.push([tracking.current_lat, tracking.current_lng]);
        statusEl.className = 'fk-lm-pill ok';
        statusEl.textContent = `🟢 Live GPS ±${Math.round(tracking.accuracy_m || 10)}m`;
      } else {
        statusEl.className = 'fk-lm-pill wait';
        statusEl.textContent = 'Allow Location permission to broadcast live GPS';
      }

      if (hasDest) {
        L.marker([tracking.destination_lat, tracking.destination_lng], { icon: makeIcon(L, 'fk-dot-dest', 'Drop') }).addTo(entry.layer);
        bounds.push([tracking.destination_lat, tracking.destination_lng]);
      }

      if (hasRider && hasDest) {
        const route = await fetchOsrmRoute(tracking.current_lat, tracking.current_lng, tracking.destination_lat, tracking.destination_lng);
        if (route) {
          L.polyline(route.coords, { color: '#2563eb', weight: 5 }).addTo(entry.layer);
          statusEl.textContent = `🟢 ${route.distanceKm} km · ~${route.etaMins} min`;
        }
      }
      if (bounds.length === 2) entry.map.fitBounds(bounds, { padding: [36, 36], maxZoom: 16 });
    } catch (err) {
      console.warn('[LiveMap partner]', err);
    }
  }

  // ---------- 4. ADMIN & MANAGER: Live Fleet GPS Map ----------
  async function mountFleetMap() {
    const fakeCard = document.querySelector('.gps-map-card');
    if (!fakeCard && !document.getElementById('fk-fleet-map-wrap')) return;

    let wrap = document.getElementById('fk-fleet-map-wrap');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.id = 'fk-fleet-map-wrap';
      wrap.className = 'fk-lm-box';
      wrap.innerHTML = `
        <div id="fk-fleet-map-canvas" class="fk-lm-canvas fleet"></div>
        <div class="fk-lm-bar">
          <span id="fk-fleet-status" class="fk-lm-pill wait">Loading live fleet…</span>
          <span id="fk-fleet-meta" style="font-size:11px;color:#475569;"></span>
        </div>`;
      if (fakeCard) fakeCard.replaceWith(wrap);
    }

    const canvas = document.getElementById('fk-fleet-map-canvas');
    if (!canvas) return;
    try {
      const L = await loadLeaflet();
      const fleet = await apiFetch('/gps/fleet');
      const riders = fleet.riders || [];
      const liveRiders = riders.filter((r) => !r.masked && r.has_live_gps && r.lat != null && r.lng != null);
      const maskedCount = riders.filter((r) => r.masked).length;
      const noFixCount = riders.filter((r) => !r.masked && !r.has_live_gps).length;

      const center = liveRiders.length ? [liveRiders[0].lat, liveRiders[0].lng] : INDIA_CENTER;
      const entry = ensureMap(L, 'fleet', canvas, center, liveRiders.length ? 13 : 11);
      entry.layer.clearLayers();
      const bounds = [];

      liveRiders.forEach((r) => {
        L.marker([r.lat, r.lng], { icon: makeIcon(L, 'fk-dot-rider', r.full_name) })
          .bindPopup(`<b>${r.full_name}</b> (${r.partner_id})<br/>${r.vehicle_info || ''}<br/>Speed: ${r.speed_kmph ?? 0} km/h<br/>Order: ${r.active_order_id || 'Standby'}`)
          .addTo(entry.layer);
        bounds.push([r.lat, r.lng]);

        if (Array.isArray(r.trail) && r.trail.length > 1) {
          const pts = r.trail.map((p) => [p.lat, p.lng]);
          L.polyline(pts, { color: '#2563eb', weight: 4, opacity: 0.8 }).addTo(entry.layer);
        }
      });

      if (bounds.length >= 2) entry.map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
      else if (bounds.length === 1) entry.map.setView(bounds[0], 14);

      const stEl = document.getElementById('fk-fleet-status');
      const metaEl = document.getElementById('fk-fleet-meta');
      if (stEl) {
        stEl.className = liveRiders.length ? 'fk-lm-pill ok' : 'fk-lm-pill off';
        stEl.textContent = liveRiders.length
          ? `🟢 ${liveRiders.length} Live Rider${liveRiders.length > 1 ? 's' : ''}`
          : 'No active live GPS broadcasts yet';
      }
      if (metaEl) {
        metaEl.textContent = `Awaiting GPS fix: ${noFixCount} · Masked (off-duty): ${maskedCount}`;
      }
    } catch (err) {
      console.warn('[LiveMap fleet]', err);
    }
  }

  function scanAndMount() {
    if (document.getElementById('fk-auth-gate')) return;
    if (PORTAL === 'customer') {
      const hTitle = document.querySelector('.app-header .h-title')?.textContent || '';
      if (/Add Address|Edit Address|Address/i.test(hTitle) && document.getElementById('af-line1')) {
        mountCustomerPinPicker();
      } else if (/Order Details|Track Order/i.test(hTitle) && window.state?.selectedOrderId) {
        if (lastOrderTrackingId !== window.state.selectedOrderId) {
          lastOrderTrackingId = window.state.selectedOrderId;
          destroyMap('order-track');
        }
        mountOrderTrackingMap(window.state.selectedOrderId);
      }
    } else if (PORTAL === 'partner') {
      mountPartnerLiveMap();
    } else if (PORTAL === 'admin' || PORTAL === 'manager') {
      if (document.querySelector('.gps-map-card') || document.getElementById('fk-fleet-map-wrap')) {
        mountFleetMap();
      }
    }
  }

  function boot() {
    injectMapStyles();
    setTimeout(scanAndMount, 250);
    const obs = new MutationObserver(() => {
      clearTimeout(obs._t);
      obs._t = setTimeout(scanAndMount, 140);
    });
    obs.observe(document.body, { childList: true, subtree: true });

    // Real-time live refresh every 6 seconds while a live map is visible
    pollTimer = setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      if (PORTAL === 'customer' && document.getElementById('fk-order-track-canvas') && window.state?.selectedOrderId) {
        mountOrderTrackingMap(window.state.selectedOrderId);
      } else if (PORTAL === 'partner' && (document.getElementById('fk-tbt-live-map') || document.getElementById('fk-partner-map-canvas'))) {
        mountPartnerLiveMap();
      } else if ((PORTAL === 'admin' || PORTAL === 'manager') && document.getElementById('fk-fleet-map-canvas')) {
        mountFleetMap();
      }
    }, 6000);
  }

  window.FK_LIVE_MAP = {
    reroutePartnerNav(orderId, useAlt) {
      const order = (window.state?.orders || []).find((o) => o.id === orderId);
      if (order) mountPartnerTurnByTurnMap(order, useAlt);
    },
    getLastPartnerSteps(orderId) {
      return partnerRouteCache[orderId] || null;
    },
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
