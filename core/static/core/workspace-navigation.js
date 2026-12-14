document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('workspace-content');
  const main = document.getElementById('main-content');
  const status = document.getElementById('page-loading-status');
  const progress = document.querySelector('[data-workspace-progress]');
  const shell = document.body.dataset.workspaceShell;
  const requests = window.orionexRequests;
  const routes = Object.entries(JSON.parse(document.getElementById('workspace-routes').textContent))
    .map(([route, section]) => [route.split('/'), `/${section}`]);
  const actions = JSON.parse(document.getElementById('workspace-actions').textContent).map((route) => route.split('/'));
  const links = document.querySelectorAll(':is(#public-navigation, .workspace-sidebar, .mobile-bottom-nav, .workspace-profile-menu) a[href]');
  const menus = document.querySelectorAll('#public-navigation details, .workspace-profile-menu');
  const motion = window.orionexMotion;
  const positions = new Map();
  const drafts = new Map();
  let current = new URL(location.href);
  let nextEntry = 0;
  let entry = nextEntry++;
  let pending;
  let pendingDestination;
  let page;
  let revision = 0;
  let logoutPending = false;
  let terminated = false;

  function mount(mode = 'initial') {
    const composer = root.querySelector('[data-conversation-composer]');
    if (composer && drafts.has(composer.dataset.conversationComposer)) {
      composer.elements.body.value = drafts.get(composer.dataset.conversationComposer);
    }
    page = new AbortController();
    document.dispatchEvent(new CustomEvent('workspace:mount', { detail: { root, signal: page.signal, mode } }));
  }

  function sectionFor(url) {
    if (url.origin !== location.origin) return;
    return routes.find(([pattern]) => matchesRoute(pattern, url))?.[1];
  }

  function matchesRoute(pattern, url) {
    const parts = url.pathname.slice(1).split('/');
    return pattern.length === parts.length && pattern.every((part, index) =>
      part.startsWith('<int:') ? /^\d+$/.test(parts[index]) : part === parts[index]
    );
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
    motion.moveIndicator();
  }

  function syncShell(incoming) {
    const state = JSON.parse(incoming.getElementById('workspace-snapshot').textContent);
    window.orionexSync.applyCounts(state.counts);
    for (const label of document.querySelectorAll('.workspace-profile-menu summary > span, .workspace-sidebar-account b')) {
      if (label.textContent !== state.name) label.textContent = state.name;
    }
    const avatar = document.querySelector('.workspace-avatar');
    if (avatar) avatar.textContent = Array.from(state.name)[0]?.toUpperCase() || '';
  }

  function savePosition() {
    positions.delete(entry);
    positions.set(entry, { top: window.scrollY, left: window.scrollX });
    if (positions.size > 100) positions.delete(positions.keys().next().value);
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

  function setLoading(state) {
    const loading = state !== 'idle';
    document.body.classList.toggle('navigation-loading', state === 'page');
    root.inert = state === 'page';
    progress.hidden = !loading;
    main.setAttribute('aria-busy', String(loading));
    status.textContent = loading ? requests.t('Loading page', 'Chargement…') : '';
  }

  function renderDocument(html, url, mode, { popEntry, form, source, signal } = {}) {
    const incoming = new DOMParser().parseFromString(html, 'text/html');
    const content = incoming.getElementById(root.id);
    if (incoming.body.dataset.workspaceShell !== shell || !content) {
      throw new Error('Workspace shell changed');
    }
    requests.validateMarkup(content);
    const toast = incoming.querySelector('.toast-region');
    if (toast) requests.validateMarkup(toast);

    const shared = source && content.querySelector(`[data-workspace-shared="${CSS.escape(source.dataset.workspaceShared)}"]`);
    return motion.replace(root, () => mountDocument(incoming, content, url, mode, { popEntry, form }), {
      animateContent: ['push', 'pop', 'search'].includes(mode), source: shared ? source : undefined, signal,
    });
  }

  function mountDocument(incoming, content, url, mode, { popEntry, form }) {
    const scroll = mode === 'form' && url.pathname === current.pathname ? { top: window.scrollY, left: window.scrollX } : undefined;
    const addEntry = ['push', 'form', 'search'].includes(mode) && url.href !== current.href;
    const newEntry = mode === 'pop' ? popEntry : addEntry ? nextEntry++ : entry;
    if (addEntry || url.href !== location.href || history.state?.orionexEntry !== newEntry) {
      history[addEntry ? 'pushState' : 'replaceState']({ orionexEntry: newEntry }, '', url);
    }
    entry = newEntry;
    current = url;

    page.abort();
    // The browser alone owns selected files. Keep a valid selection on bound upload forms.
    if (form?.enctype === 'multipart/form-data') {
      const nextForm = content.querySelector('form[enctype="multipart/form-data"]');
      for (const field of form.querySelectorAll('input[type="file"]')) {
        const next = nextForm?.elements.namedItem(field.name);
        if (!field.files.length || !next || next.getAttribute('aria-invalid') === 'true') continue;
        for (const name of ['aria-describedby', 'aria-invalid']) {
          field.removeAttribute(name);
          if (next.hasAttribute(name)) field.setAttribute(name, next.getAttribute(name));
        }
        next.replaceWith(field);
      }
    }
    document.body.classList.toggle('mission-control', incoming.body.classList.contains('mission-control'));
    const toast = main.previousElementSibling;
    if (toast?.matches('.toast-region')) toast.remove();
    const newToast = incoming.querySelector('.toast-region');
    if (newToast) main.before(newToast);
    root.replaceChildren(...content.childNodes);
    syncShell(incoming);
    activate(url);
    document.title = incoming.title;
    document.dispatchEvent(new CustomEvent('workspace:title', {
      detail: { title: incoming.title, translatable: !incoming.querySelector('title[translate="no"]') },
    }));
    mount(mode);
    if (mode !== 'refresh') {
      const error = mode === 'form' && root.querySelector('[aria-invalid="true"], .form-error-summary');
      (error || main).focus({ preventScroll: true });
      restoreScroll(url, mode === 'pop' ? positions.get(entry) : scroll);
      error?.scrollIntoView?.({ block: 'nearest', behavior: 'instant' });
    }
  }

  async function navigate(destination, mode, { popEntry, form, source } = {}) {
    if (terminated || logoutPending || (mode === 'push' && pendingDestination === destination.href)) return;
    const pageNavigation = ['push', 'pop', 'search'].includes(mode);
    if (pageNavigation) revision++;
    pending?.abort();
    motion.stop();
    const request = new AbortController();
    pending = request;
    pendingDestination = destination.href;
    document.dispatchEvent(new Event('workspace:route-start'));
    let timer;
    if (pageNavigation) {
      savePosition();
      activate(destination);
      document.dispatchEvent(new Event('workspace:navigate'));
      setLoading('page');
    } else {
      // Keep the current content visible during form updates and background refreshes.
      setLoading('idle');
      timer = window.setTimeout(() => setLoading('progress'), 160);
    }
    let fallback = destination;

    try {
      const response = await requests.request(destination, { signal: request.signal, headers: { 'X-Orionex-Fragment': '1' } });
      if (request.signal.aborted) return;
      if (!response.ok && form) {
        root.inert = false;
        requests.notice(form, requests.responseError(response));
        activate(current);
        return;
      }
      const url = new URL(response.url);
      url.hash = destination.hash;
      fallback = url;
      if (!response.ok || !sectionFor(url) || !response.headers.get('Content-Type')?.includes('text/html')) {
        throw new Error('Document navigation required');
      }
      const html = await response.text();
      if (request.signal.aborted) return;
      await renderDocument(html, url, mode, { popEntry, form, source, signal: request.signal });
    } catch {
      if (request.signal.aborted) return;
      if (form) {
        root.inert = false;
        activate(current);
        requests.notice(form, requests.t(
          'The updated page could not be loaded. Check your connection and refresh this page.',
          'La page actualisée n’a pas pu être chargée. Vérifiez votre connexion puis actualisez cette page.'
        ));
      } else if (mode === 'pop' || mode === 'refresh') location.replace(fallback);
      else location.assign(fallback);
    } finally {
      window.clearTimeout(timer);
      if (pending === request) {
        pending = undefined;
        pendingDestination = undefined;
        setLoading('idle');
        document.dispatchEvent(new Event('workspace:route-end'));
      }
    }
  }

  history.scrollRestoration = 'manual';
  history.replaceState({ orionexEntry: entry }, '', current);
  activate(current);
  mount();

  function cancelNavigation() {
    pending?.abort();
    pending = undefined;
    pendingDestination = undefined;
    motion.stop();
    document.dispatchEvent(new Event('workspace:route-end'));
    setLoading('idle');
  }

  function suspend() {
    drafts.clear();
    document.dispatchEvent(new Event('workspace:suspend'));
    document.body.dataset.workspaceHidden = '';
    cancelNavigation();
    abortForms();
    motion.suspend();
    page.abort();
  }

  function finishSession(destination, broadcast) {
    if (terminated) return;
    terminated = true;
    suspend();
    positions.clear();
    document.body.replaceChildren();
    requests.clearPass();
    if (broadcast) requests.notifySignOut();
    location.replace(destination);
  }

  const abortForms = window.bindWorkspaceForms(root, {
    supports: (url, method) => Boolean(sectionFor(url)) || (method === 'POST' && actions.some((route) => matchesRoute(route, url))),
    revision: () => revision,
    pageSignal: () => page.signal,
    leaving: () => terminated || logoutPending,
    search: (url, form) => navigate(url, 'search', { form }),
    follow: (url, form) => navigate(url, 'form', { form }),
    submitted: (form, data) => {
      const key = form.dataset.conversationComposer;
      if (key && drafts.get(key) === data.get('body')) drafts.delete(key);
    },
    render: (html, url, form) => renderDocument(html, url, 'form', { form }),
    beginLogout: () => { logoutPending = true; cancelNavigation(); },
    endLogout: () => { logoutPending = false; },
    signOut: (url) => finishSession(url, true),
  });

  document.addEventListener('workspace:expired', () => finishSession('/login/?expired=1', true));
  root.addEventListener('input', ({ target }) => {
    const key = target.form?.dataset.conversationComposer;
    if (!key || target.name !== 'body') return;
    drafts.delete(key);
    if (target.value) drafts.set(key, target.value);
    if (drafts.size > 25) drafts.delete(drafts.keys().next().value);
  });
  document.addEventListener('workspace:identity-changed', () => {
    if (terminated) return;
    terminated = true;
    suspend();
    positions.clear();
    document.body.replaceChildren();
    requests.clearPass();
    location.reload();
  });
  window.addEventListener('storage', (event) => {
    if (event.key === requests.signOutKey) finishSession('/login/', false);
  });

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[href]');
    if (!link || (link.target && link.target !== '_self') || link.hasAttribute('download')) return;
    const destination = new URL(link.href);
    if (!sectionFor(destination) || destination.searchParams.get('format') === 'csv') return;
    if (destination.pathname === current.pathname && destination.search === current.search && destination.href.includes('#')) return;
    event.preventDefault();
    navigate(destination, 'push', { source: link.closest('[data-workspace-shared]') || link.querySelector('[data-workspace-shared]') });
  });

  window.addEventListener('popstate', (event) => {
    const destination = new URL(location.href);
    const popEntry = event.state?.orionexEntry ?? nextEntry++;
    if (destination.pathname === current.pathname && destination.search === current.search) {
      cancelNavigation();
      activate(destination);
      savePosition();
      if (event.state?.orionexEntry !== popEntry) history.replaceState({ orionexEntry: popEntry }, '', destination);
      entry = popEntry;
      current = destination;
      restoreScroll(destination, positions.get(entry));
      return;
    }
    navigate(destination, 'pop', { popEntry });
  });

  document.addEventListener('workspace:refresh', () => {
    if (!pending) navigate(current, 'refresh');
  });

  // Mask the document before it can enter the back/forward cache.
  window.addEventListener('pagehide', suspend);
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) location.reload();
  });
});
