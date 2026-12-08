document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('workspace-content');
  const main = document.getElementById('main-content');
  const status = document.getElementById('page-loading-status');
  const progress = main.querySelector('[data-workspace-progress]');
  const shell = document.body.dataset.workspaceShell;
  const routes = Object.entries(JSON.parse(document.getElementById('workspace-routes').textContent))
    .map(([route, section]) => [route.split('/'), `/${section}`]);
  const links = document.querySelectorAll(':is(#public-navigation, .workspace-sidebar, .mobile-bottom-nav, .workspace-profile-menu) a[href]');
  const menus = document.querySelectorAll('#public-navigation details, .workspace-profile-menu');
  const badgeSelector = '.badge, .workspace-nav-badge, .mobile-nav-badge, .notification-nav-count';
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const positions = new Map();
  let current = new URL(location.href);
  let nextEntry = 0;
  let entry = nextEntry++;
  let pending;
  let page;
  let animation;

  function mount() {
    page = new AbortController();
    document.dispatchEvent(new CustomEvent('workspace:mount', { detail: { root, signal: page.signal } }));
  }

  function sectionFor(url) {
    if (url.origin !== location.origin) return;
    const parts = url.pathname.slice(1).split('/');
    return routes.find(([pattern]) => pattern.length === parts.length && pattern.every((part, index) =>
      part.startsWith('<int:') ? /^\d+$/.test(parts[index]) : part === parts[index]
    ))?.[1];
  }

  function activate(url) {
    const section = sectionFor(url);
    for (const link of links) {
      const active = link.getAttribute('href') === section;
      link.classList.toggle('active', active);
      if (active) link.setAttribute('aria-current', link.pathname === url.pathname ? 'page' : 'location');
      else link.removeAttribute('aria-current');
    }
    menus.forEach((menu) => menu.classList.toggle('active', Boolean(menu.querySelector('a.active'))));
  }

  function syncBadges(incoming) {
    for (const selector of [
      '#public-navigation a[href="/messages/"], .workspace-sidebar a[href="/messages/"], .mobile-bottom-nav a[href="/messages/"]',
      '#public-navigation a[href="/notifications/"], .workspace-sidebar a[href="/notifications/"], .notification-nav-button',
      '#public-navigation a[href="/applications/"], .workspace-sidebar a[href="/applications/"]',
    ]) {
      const copies = incoming.querySelectorAll(selector);
      document.querySelectorAll(selector).forEach((link, index) => {
        const before = link.querySelector(badgeSelector);
        const after = copies[index]?.querySelector(badgeSelector);
        if (after) {
          if (before) before.textContent = after.textContent;
          else {
            const parent = link.closest('.mobile-bottom-nav') ? link.querySelector(':scope > span:last-child') : link;
            parent.append(after);
          }
        } else before?.remove();
        if (link.matches('.notification-nav-button') && copies[index]) {
          link.setAttribute('aria-label', copies[index].getAttribute('aria-label'));
        }
      });
    }
  }

  function restoreScroll(url, saved) {
    if (saved) {
      window.scrollTo({ ...saved, behavior: 'instant' });
      return;
    }
    let target;
    try { target = document.getElementById(decodeURIComponent(url.hash.slice(1))); } catch { /* Invalid fragment. */ }
    if (target) target.scrollIntoView({ behavior: 'instant' });
    else window.scrollTo({ top: 0, left: 0, behavior: 'instant' });
  }

  function setLoading(loading) {
    progress.hidden = !loading;
    main.setAttribute('aria-busy', String(loading));
    status.textContent = loading ? (document.documentElement.lang === 'fr' ? 'Chargement…' : 'Loading page') : '';
  }

  async function navigate(destination, mode, popEntry) {
    pending?.abort();
    const request = new AbortController();
    pending = request;
    if (mode !== 'refresh') {
      positions.set(entry, { top: window.scrollY, left: window.scrollX });
      activate(destination);
      document.dispatchEvent(new Event('workspace:navigate'));
    }
    const timer = window.setTimeout(() => setLoading(true), 160);
    let fallback = destination;

    try {
      const response = await fetch(destination, { signal: request.signal, cache: 'no-store', mode: 'same-origin' });
      if (request.signal.aborted) return;
      const url = new URL(response.url);
      url.hash = destination.hash;
      fallback = url;
      if (!response.ok || !sectionFor(url) || !response.headers.get('Content-Type')?.includes('text/html')) {
        throw new Error('Document navigation required');
      }
      const html = await response.text();
      if (request.signal.aborted) return;
      const incoming = new DOMParser().parseFromString(html, 'text/html');
      const content = incoming.getElementById(root.id);
      if (incoming.body.dataset.workspaceShell !== shell || !content || content.querySelector('script')) {
        throw new Error('Workspace shell changed');
      }

      const sameEntry = mode !== 'push' || url.href === current.href;
      const newEntry = mode === 'pop' ? popEntry : sameEntry ? entry : nextEntry++;
      if (!sameEntry || url.href !== location.href || history.state?.orionexEntry !== newEntry) {
        history[sameEntry ? 'replaceState' : 'pushState']({ orionexEntry: newEntry }, '', url);
      }
      entry = newEntry;
      current = url;

      animation?.cancel();
      page.abort();
      document.body.classList.toggle('mission-control', incoming.body.classList.contains('mission-control'));
      const toast = main.previousElementSibling;
      if (toast?.matches('.toast-region')) toast.remove();
      const newToast = incoming.querySelector('.toast-region');
      if (newToast) main.before(newToast);
      root.replaceChildren(...content.childNodes);
      syncBadges(incoming);
      activate(url);
      document.title = incoming.title;
      document.dispatchEvent(new CustomEvent('workspace:title', { detail: incoming.title }));
      mount();

      if (!motion.matches && mode !== 'refresh') {
        animation = root.animate([{ opacity: .78, transform: 'translateY(4px)' }, { opacity: 1, transform: 'none' }],
          { duration: 180, easing: 'ease-out' });
      }
      if (mode !== 'refresh') {
        main.focus({ preventScroll: true });
        restoreScroll(url, mode === 'pop' ? positions.get(entry) : undefined);
      }
    } catch {
      if (request.signal.aborted) return;
      if (mode === 'pop' || mode === 'refresh') location.replace(fallback);
      else location.assign(fallback);
    } finally {
      window.clearTimeout(timer);
      if (pending === request) {
        pending = undefined;
        setLoading(false);
      }
    }
  }

  history.scrollRestoration = 'manual';
  history.replaceState({ orionexEntry: entry }, '', current);
  activate(current);
  mount();

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[href]');
    if (!link || (link.target && link.target !== '_self') || link.hasAttribute('download')) return;
    const destination = new URL(link.href);
    if (!sectionFor(destination)) return;
    if (destination.pathname === current.pathname && destination.search === current.search && destination.hash) return;
    event.preventDefault();
    navigate(destination, 'push');
  });

  window.addEventListener('popstate', (event) => {
    const destination = new URL(location.href);
    const popEntry = event.state?.orionexEntry ?? nextEntry++;
    if (destination.pathname === current.pathname && destination.search === current.search) {
      pending?.abort();
      pending = undefined;
      setLoading(false);
      activate(destination);
      positions.set(entry, { top: window.scrollY, left: window.scrollX });
      if (event.state?.orionexEntry !== popEntry) history.replaceState({ orionexEntry: popEntry }, '', destination);
      entry = popEntry;
      current = destination;
      restoreScroll(destination, positions.get(entry));
      return;
    }
    navigate(destination, 'pop', popEntry);
  });

  document.addEventListener('workspace:refresh', () => {
    if (!pending) navigate(current, 'refresh');
  });

  // Cancel in-flight swaps when leaving via a native form, external link, or reload.
  window.addEventListener('pagehide', () => {
    pending?.abort();
    pending = undefined;
    setLoading(false);
  });
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) location.reload();
  });
});
