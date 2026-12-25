/**
 * FreshKart Zepto-Grade Quick-Commerce UI Enhancer
 * Adds real product photos, hero promo carousel, express delivery bar,
 * quick search chips, wishlist hearts, floating cart capsule, promo coupons,
 * and Admin/Manager photo thumbnails cleanly on top of all 4 portals.
 */
(() => {
  'use strict';

  const scriptEl = document.currentScript || document.querySelector('script[data-zk-portal]');
  const PORTAL = (scriptEl && scriptEl.getAttribute('data-zk-portal')) || 'customer';
  document.body.setAttribute('data-zk-portal', PORTAL);

  const WISH_KEY = 'fk_wishlist_v1';
  const COUPON_KEY = 'fk_coupon_v1';
  let heroIdx = 0;
  let heroTimer = null;

  const loadWish = () => {
    try { return new Set(JSON.parse(localStorage.getItem(WISH_KEY) || '[]')); }
    catch (_) { return new Set(); }
  };
  const saveWish = (set) => {
    try { localStorage.setItem(WISH_KEY, JSON.stringify([...set])); } catch (_) {}
  };

  window.toggleWishlist = (pid, ev) => {
    if (ev) ev.stopPropagation();
    const set = loadWish();
    if (set.has(pid)) {
      set.delete(pid);
      if (typeof window.toast === 'function') window.toast('Removed from Favorites', 'normal');
    } else {
      set.add(pid);
      if (typeof window.toast === 'function') window.toast('Saved to Favorites ♥', 'success');
    }
    saveWish(set);
    decorateCustomerDom();
  };

  const HERO_SLIDES = [
    {
      tag: '⚡ EXPRESS FRESH',
      title: 'Farm-Fresh Veggies\nUp to 25% OFF',
      sub: 'Daily harvest delivered straight to your doorstep',
      bg: '/apps/images/banner-produce.jpg',
      cat: 'Vegetables & Fruits',
    },
    {
      tag: '🌅 MORNING DROP',
      title: 'Milk, Eggs & Bread\nFresh Every Morning',
      sub: 'Chilled dairy & bakery starting at ₹30',
      bg: 'https://images.unsplash.com/photo-1563636619-e9143da7973b?auto=format&fit=crop&w=900&q=80',
      cat: 'Dairy & Bakery',
    },
    {
      tag: '🌶️ KITCHEN PANTRY',
      title: 'Rice, Oils & Spices\nReal Mandi Prices',
      sub: 'Use code FRESH50 for ₹50 off on ₹499+',
      bg: 'https://images.unsplash.com/photo-1596040033229-a9821ebd058d?auto=format&fit=crop&w=900&q=80',
      cat: 'Spices & Masalas',
    },
  ];

  const QUICK_CHIPS = ['Tomato', 'Onion', 'Milk', 'Rice', 'Oil', 'Apple', 'Eggs', 'Coffee', 'Ghee', 'Almonds'];

  function findProductById(pid) {
    return (window.state?.products || []).find((p) => p.id === pid) || null;
  }

  function findProductByCard(el) {
    const html = el.innerHTML || '';
    const m = html.match(/addToCart\(['"](PRD-\d+)['"]\)|updateQty\(['"](PRD-\d+)['"]|productId:['"](PRD-\d+)['"]/);
    const pid = m ? (m[1] || m[2] || m[3]) : null;
    if (pid) return findProductById(pid);
    // Fallback by product name text
    const nameEl = el.querySelector('.p-name');
    if (!nameEl) return null;
    const nm = nameEl.textContent.trim();
    return (window.state?.products || []).find((p) => p.name === nm) || null;
  }

  function buildHeroHtml() {
    return `
      <div class="fk-express-strip" id="fk-express-bar">
        <span>⚡ <b>FreshKart Express</b> · 60+ Real Groceries</span>
        <span class="fk-express-eta">10–15 MINS</span>
      </div>
      <div class="fk-hero-wrap" id="fk-hero-carousel">
        <div class="fk-hero-track" id="fk-hero-track" style="transform:translateX(-${heroIdx * 100}%);">
          ${HERO_SLIDES.map((s) => `
            <div class="fk-hero-slide" style="background-image:url('${s.bg}');" data-cat="${s.cat}">
              <div class="fk-hero-copy">
                <div class="fk-hero-tag">${s.tag}</div>
                <div class="fk-hero-title">${s.title.replace(/\n/g, '<br/>')}</div>
                <div class="fk-hero-sub">${s.sub}</div>
              </div>
            </div>
          `).join('')}
        </div>
        <div class="fk-hero-dots">
          ${HERO_SLIDES.map((_, i) => `<button type="button" class="fk-hero-dot ${i === heroIdx ? 'active' : ''}" data-dot="${i}" aria-label="Slide ${i + 1}"></button>`).join('')}
        </div>
      </div>
      <div class="fk-quick-chips" id="fk-quick-chips">
        ${QUICK_CHIPS.map((q) => `<button type="button" class="fk-qchip" data-q="${q}">🔍 ${q}</button>`).join('')}
      </div>
    `;
  }

  function startHeroAutoplay() {
    if (heroTimer) return;
    heroTimer = setInterval(() => {
      const track = document.getElementById('fk-hero-track');
      if (!track) return;
      heroIdx = (heroIdx + 1) % HERO_SLIDES.length;
      track.style.transform = `translateX(-${heroIdx * 100}%)`;
      document.querySelectorAll('.fk-hero-dot').forEach((d, i) => d.classList.toggle('active', i === heroIdx));
    }, 4200);
  }

  function updateFloatingCart() {
    const existing = document.getElementById('fk-float-cart');
    const st = window.state;
    const body = document.getElementById('app-body');
    const onCartOrCheckout =
      document.querySelector('.sticky-cta:not(.hidden)') !== null ||
      (document.querySelector('.app-header .h-title')?.textContent || '').match(/Cart|Checkout|Payment|Confirm/i);

    const items = (st?.cart || []).filter((c) => {
      const p = findProductById(c.productId);
      return p && p.inStock && c.qty > 0;
    });
    if (!items.length || !body || onCartOrCheckout || document.getElementById('fk-auth-gate')) {
      if (existing) existing.remove();
      return;
    }
    const count = items.reduce((s, c) => s + Number(c.qty), 0);
    const total = items.reduce((s, c) => s + Number(c.qty) * Number(findProductById(c.productId).price), 0);
    const el = existing || document.createElement('div');
    el.id = 'fk-float-cart';
    el.innerHTML = `
      <div>
        <div style="font-size:11px;opacity:0.9;font-weight:600;">${count} item${count > 1 ? 's' : ''} in bag</div>
        <div style="font-size:15px;font-weight:800;">₹${total.toFixed(0)}</div>
      </div>
      <div style="font-size:13.5px;font-weight:800;display:flex;align-items:center;gap:4px;">View Cart →</div>
    `;
    el.onclick = () => { if (typeof window.go === 'function') window.go('cart'); };
    if (!existing) document.body.appendChild(el);
  }

  function decorateCustomerDom() {
    const wish = loadWish();

    // 1. Replace emojis with real product photography on all .p-card elements
    document.querySelectorAll('.p-card').forEach((card) => {
      const prod = findProductByCard(card);
      if (!prod) return;
      const imgBox = card.querySelector('.p-img');
      if (imgBox && prod.imageUrl && !imgBox.querySelector('img.fk-prod-photo')) {
        const disc = imgBox.querySelector('.p-disc');
        const img = document.createElement('img');
        img.className = 'fk-prod-photo';
        img.src = prod.imageUrl;
        img.alt = prod.name;
        img.loading = 'lazy';
        img.onerror = () => { img.remove(); };
        imgBox.innerHTML = '';
        imgBox.appendChild(img);
        if (disc) imgBox.appendChild(disc);
      }
      if (imgBox && !imgBox.querySelector('.fk-wish-btn')) {
        const wb = document.createElement('button');
        wb.type = 'button';
        wb.className = 'fk-wish-btn' + (wish.has(prod.id) ? ' active' : '');
        wb.innerHTML = wish.has(prod.id) ? '♥' : '♡';
        wb.setAttribute('aria-label', 'Favorite');
        wb.onclick = (e) => window.toggleWishlist(prod.id, e);
        imgBox.appendChild(wb);
      }
    });

    // 2. Inject Hero Carousel + Express Bar + Quick Search Chips on Home Screen
    const body = document.getElementById('app-body');
    const isHome = Boolean(body && body.querySelector('.p-grid') && !document.querySelector('.app-header .back-btn') && !body.querySelector('input[type="password"]'));
    const headerSub = document.querySelector('.app-header .h-title')?.textContent || '';
    const looksLikeHome = body && !headerSub.match(/Categor|Cart|Checkout|Payment|Order|Profile|Address|Notification/i) && !document.getElementById('fk-auth-gate') && body.querySelector('.p-grid');

    if (looksLikeHome && !document.getElementById('fk-hero-carousel')) {
      const host = document.createElement('div');
      host.style.cssText = 'display:flex;flex-direction:column;gap:10px;padding:10px 14px 4px;';
      host.innerHTML = buildHeroHtml();
      const firstChild = body.firstElementChild;
      if (firstChild) firstChild.insertAdjacentElement('afterend', host);
      else body.prepend(host);

      host.querySelectorAll('.fk-hero-slide').forEach((sl) => {
        sl.onclick = () => {
          const cat = sl.getAttribute('data-cat');
          if (window.state?.filters) window.state.filters.cat = cat;
          if (typeof window.go === 'function') window.go('products');
        };
      });
      host.querySelectorAll('.fk-hero-dot').forEach((dot) => {
        dot.onclick = (e) => {
          e.stopPropagation();
          heroIdx = Number(dot.getAttribute('data-dot'));
          const track = document.getElementById('fk-hero-track');
          if (track) track.style.transform = `translateX(-${heroIdx * 100}%)`;
          document.querySelectorAll('.fk-hero-dot').forEach((d, i) => d.classList.toggle('active', i === heroIdx));
        };
      });
      host.querySelectorAll('.fk-qchip').forEach((chip) => {
        chip.onclick = () => {
          const q = chip.getAttribute('data-q');
          if (window.state?.filters) {
            window.state.filters.cat = 'All';
            window.state.filters.search = q;
          }
          if (typeof window.go === 'function') window.go('products');
        };
      });
      startHeroAutoplay();
    }

    // 3. Inject Coupon Code Box on Cart Screen
    if (body && /Cart/i.test(headerSub) && (window.state?.cart?.length || 0) > 0 && !document.getElementById('fk-coupon-ui')) {
      const applied = localStorage.getItem(COUPON_KEY) || '';
      const box = document.createElement('div');
      box.id = 'fk-coupon-ui';
      box.className = 'fk-coupon-box';
      box.style.margin = '0 14px 12px';
      box.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <div style="font-size:12px;font-weight:800;color:#4c1d95;">🎟️ Promo Coupons</div>
          ${applied ? `<span style="font-size:10.5px;font-weight:800;color:#059669;">Applied: ${applied}</span>` : `<span style="font-size:10.5px;color:#64748b;">FRESH50 · FIRSTFREE</span>`}
        </div>
        <div style="display:flex;gap:6px;margin-top:8px;">
          <input id="fk-cpn-inp" value="${applied}" placeholder="Enter FRESH50 or FIRSTFREE" style="flex:1;border:1px solid #cbd5e1;border-radius:9px;padding:7px 10px;font-size:12px;text-transform:uppercase;" />
          <button type="button" id="fk-cpn-btn" style="border:0;border-radius:9px;padding:7px 12px;background:#6d28d9;color:#fff;font-size:12px;font-weight:800;cursor:pointer;">${applied ? 'Clear' : 'Apply'}</button>
        </div>
      `;
      body.appendChild(box);
      document.getElementById('fk-cpn-btn').onclick = () => {
        if (applied) {
          localStorage.removeItem(COUPON_KEY);
          if (typeof window.toast === 'function') window.toast('Coupon removed', 'normal');
        } else {
          const code = (document.getElementById('fk-cpn-inp').value || '').trim().toUpperCase();
          if (code === 'FRESH50' || code === 'FIRSTFREE') {
            localStorage.setItem(COUPON_KEY, code);
            if (typeof window.toast === 'function') window.toast(`Coupon ${code} saved for checkout!`, 'success');
          } else {
            if (typeof window.toast === 'function') window.toast('Try FRESH50 or FIRSTFREE', 'warn');
          }
        }
        box.remove();
        decorateCustomerDom();
      };
    }

    // 4. Replace Product Detail hero emoji with real large photo
    const pdHero = body && /Product Details/i.test(headerSub) ? body.querySelector('.pd-hero') : null;
    if (pdHero && !pdHero.querySelector('img.fk-prod-detail-photo')) {
      const prod = findProductById(window.state?.selectedProductId);
      if (prod && prod.imageUrl) {
        pdHero.style.padding = '12px';
        pdHero.innerHTML = `<img class="fk-prod-detail-photo" src="${prod.imageUrl}" alt="${prod.name}" />`;
      }
    }

    updateFloatingCart();
  }

  function decorateStaffTables() {
    const prods = window.state?.products || [];
    if (!prods.length) return;
    document.querySelectorAll('table tbody tr').forEach((tr) => {
      if (tr.querySelector('img.fk-tbl-thumb')) return;
      const txt = tr.textContent || '';
      const prod = prods.find((p) => p.sku && txt.includes(p.sku));
      if (prod && prod.imageUrl) {
        const td = tr.querySelector('td');
        if (td) {
          const img = document.createElement('img');
          img.className = 'fk-tbl-thumb';
          img.src = prod.imageUrl;
          img.alt = prod.name;
          img.loading = 'lazy';
          img.onerror = () => img.remove();
          td.prepend(img);
        }
      }
    });
  }

  function hookRender() {
    const run = () => {
      try {
        if (PORTAL === 'customer') decorateCustomerDom();
        else if (PORTAL === 'admin' || PORTAL === 'manager') decorateStaffTables();
      } catch (e) {
        console.warn('[ZeptoUI]', e);
      }
    };
    const origRender = window.render;
    if (typeof origRender === 'function' && !origRender.__zkHooked) {
      const wrapped = function () {
        const res = origRender.apply(this, arguments);
        setTimeout(run, 16);
        return res;
      };
      wrapped.__zkHooked = true;
      window.render = wrapped;
    }
    setTimeout(run, 80);
    // Light observer for dynamic table/view swaps
    const obs = new MutationObserver(() => {
      clearTimeout(obs._t);
      obs._t = setTimeout(run, 60);
    });
    obs.observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', hookRender);
  else hookRender();
})();
