/**
 * FreshKart Native Mobile PWA Enhancer
 * Turns Customer App & Delivery Partner App into installable, edge-to-edge,
 * native-feeling Android/iOS mobile apps while keeping desktop preview intact.
 */
(() => {
  'use strict';

  const scriptEl = document.currentScript || document.querySelector('script[data-pwa-app]');
  const APP = (scriptEl && scriptEl.getAttribute('data-pwa-app')) || 'customer';
  const IS_PARTNER = APP === 'partner';
  const THEME = IS_PARTNER ? '#0f172a' : '#059669';
  const APP_NAME = IS_PARTNER ? 'FK Rider' : 'FreshKart';
  const ICON_SRC = IS_PARTNER ? '/apps/icons/partner-192.png' : '/apps/icons/customer-192.png';

  const isStandalone = () =>
    window.matchMedia('(display-mode: standalone)').matches ||
    window.navigator.standalone === true ||
    new URLSearchParams(location.search).get('pwa') === '1';

  const isMobileViewport = () => window.matchMedia('(max-width: 780px)').matches;

  function applyNativeShell() {
    const native = isStandalone() || isMobileViewport();
    document.body.classList.toggle('native-shell', native);
    document.body.classList.toggle('pwa-standalone', isStandalone());
  }

  function injectNativeCss() {
    if (document.getElementById('fk-pwa-native-css')) return;
    const style = document.createElement('style');
    style.id = 'fk-pwa-native-css';
    style.textContent = `
      html, body {
        overscroll-behavior-y: none;
        -webkit-tap-highlight-color: transparent;
        -webkit-text-size-adjust: 100%;
      }
      button, a, .bottom-nav, .bnav, .nav-item, .top-bar, .app-bar {
        -webkit-user-select: none;
        user-select: none;
        touch-action: manipulation;
      }
      body.native-shell {
        background: ${IS_PARTNER ? '#0f172a' : '#059669'} !important;
        margin: 0 !important;
        padding: 0 !important;
        height: 100dvh !important;
        overflow: hidden !important;
      }
      body.native-shell .stage {
        padding: 0 !important;
        gap: 0 !important;
        height: 100dvh !important;
        min-height: 100dvh !important;
        width: 100vw !important;
      }
      body.native-shell .phone-frame {
        width: 100vw !important;
        max-width: 100vw !important;
        height: 100dvh !important;
        max-height: 100dvh !important;
        border-radius: 0 !important;
        padding: 0 !important;
        box-shadow: none !important;
        border: 0 !important;
        background: ${IS_PARTNER ? '#f3f5f8' : '#f4f7f5'} !important;
      }
      body.native-shell .phone-screen {
        border-radius: 0 !important;
        height: 100dvh !important;
        padding-top: env(safe-area-inset-top, 0px) !important;
        background: ${IS_PARTNER ? '#f3f5f8' : '#f4f7f5'} !important;
      }
      body.native-shell .bottom-nav,
      body.native-shell .bnav,
      body.native-shell .sticky-cta {
        padding-bottom: max(8px, env(safe-area-inset-bottom, 0px)) !important;
      }
      /* Hide bulky API debug pill on real phones / installed PWA so it never blocks tabs */
      body.native-shell #fk-api-pill {
        left: auto !important;
        right: 10px !important;
        bottom: auto !important;
        top: calc(env(safe-area-inset-top, 0px) + 6px) !important;
        padding: 3px 6px !important;
        font-size: 9.5px !important;
        border-radius: 999px !important;
        opacity: 0.78;
        box-shadow: 0 2px 8px rgba(0,0,0,0.12) !important;
      }
      /* Native Install Banner */
      #fk-pwa-install {
        position: fixed;
        left: 12px;
        right: 12px;
        bottom: calc(env(safe-area-inset-bottom, 0px) + 76px);
        z-index: 100000;
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 10px 12px;
        background: ${IS_PARTNER ? '#0f172a' : '#064e3b'};
        color: #fff;
        border-radius: 14px;
        box-shadow: 0 12px 30px rgba(0,0,0,0.28);
        font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
        animation: fkSlideUp 0.25s ease-out;
      }
      @keyframes fkSlideUp {
        from { transform: translateY(18px); opacity: 0; }
        to { transform: translateY(0); opacity: 1; }
      }
      #fk-pwa-offline {
        position: fixed;
        top: env(safe-area-inset-top, 0px);
        left: 0;
        right: 0;
        z-index: 100001;
        background: #b91c1c;
        color: #fff;
        font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
        font-size: 12px;
        font-weight: 700;
        text-align: center;
        padding: 6px 12px;
        display: none;
      }
    `;
    document.head.appendChild(style);
  }

  function registerServiceWorker() {
    if (!('serviceWorker' in navigator)) return;
    window.addEventListener('load', () => {
      navigator.serviceWorker
        .register('/apps/sw.js', { scope: '/apps/' })
        .catch((err) => console.warn('[PWA] SW registration failed:', err));
    });
  }

  let deferredPrompt = null;
  function setupInstallBanner() {
    if (isStandalone()) return;
    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault();
      deferredPrompt = e;
      if (sessionStorage.getItem('fk_pwa_dismissed_' + APP)) return;
      showInstallBanner();
    });
    window.addEventListener('appinstalled', () => {
      deferredPrompt = null;
      const el = document.getElementById('fk-pwa-install');
      if (el) el.remove();
      applyNativeShell();
    });
  }

  function showInstallBanner() {
    if (document.getElementById('fk-pwa-install')) return;
    const bar = document.createElement('div');
    bar.id = 'fk-pwa-install';
    bar.innerHTML = `
      <img src="${ICON_SRC}" alt="${APP_NAME}" style="width:40px;height:40px;border-radius:10px;flex-shrink:0;" />
      <div style="flex:1;min-width:0;">
        <div style="font-size:13px;font-weight:800;line-height:1.2;">Install ${APP_NAME} App</div>
        <div style="font-size:11px;opacity:0.85;margin-top:2px;">Full-screen home screen app with fast GPS</div>
      </div>
      <button id="fk-pwa-btn-install" style="border:0;background:#10b981;color:#fff;font-weight:700;font-size:12px;padding:7px 12px;border-radius:9px;cursor:pointer;">Install</button>
      <button id="fk-pwa-btn-close" aria-label="Close" style="border:0;background:transparent;color:#cbd5e1;font-size:16px;padding:2px 5px;cursor:pointer;">✕</button>
    `;
    document.body.appendChild(bar);
    document.getElementById('fk-pwa-btn-install').onclick = async () => {
      if (!deferredPrompt) return;
      deferredPrompt.prompt();
      await deferredPrompt.userChoice;
      deferredPrompt = null;
      bar.remove();
    };
    document.getElementById('fk-pwa-btn-close').onclick = () => {
      sessionStorage.setItem('fk_pwa_dismissed_' + APP, '1');
      bar.remove();
    };
  }

  function setupOfflineBanner() {
    const el = document.createElement('div');
    el.id = 'fk-pwa-offline';
    el.textContent = 'No internet connection — showing saved view';
    document.body.appendChild(el);
    const update = () => { el.style.display = navigator.onLine ? 'none' : 'block'; };
    window.addEventListener('online', update);
    window.addEventListener('offline', update);
    update();
  }

  function setupAndroidBackButton() {
    if (!isStandalone() && !isMobileViewport()) return;
    // Trap hardware/gesture back so it navigates inside the app instead of closing immediately
    try {
      history.pushState({ fkPwaGuard: true }, '', location.href);
      window.addEventListener('popstate', () => {
        if (typeof window.handleAndroidBack === 'function') {
          window.handleAndroidBack();
          history.pushState({ fkPwaGuard: true }, '', location.href);
        }
      });
    } catch (_) {}
  }

  function init() {
    injectNativeCss();
    applyNativeShell();
    window.addEventListener('resize', applyNativeShell);
    registerServiceWorker();
    setupInstallBanner();
    setupOfflineBanner();
    setupAndroidBackButton();
    // Apply theme-color dynamically if missing
    if (!document.querySelector('meta[name="theme-color"]')) {
      const m = document.createElement('meta');
      m.name = 'theme-color';
      m.content = THEME;
      document.head.appendChild(m);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
