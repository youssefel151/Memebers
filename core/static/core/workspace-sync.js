window.orionexSync = (() => {
  const requests = window.orionexRequests;
  const selectors = {
    notifications: '#public-navigation a[href="/notifications/"], .workspace-sidebar a[href="/notifications/"], .notification-nav-button',
    messages: '#public-navigation a[href="/messages/"], .workspace-sidebar a[href="/messages/"], .mobile-bottom-nav a[href="/messages/"]',
    applications: '#public-navigation a[href="/applications/"], .workspace-sidebar a[href="/applications/"]',
  };
  const previous = new Map();
  const cachedLinks = new Map();

  function applyCounts(counts, animate = false, root = document) {
    for (const [type, count] of Object.entries(counts)) {
      if (!Number.isSafeInteger(count) || count < 0) continue;
      const text = String(count);
      root.querySelectorAll(`[data-sync-count="${CSS.escape(type)}"]`).forEach((node) => {
        if (node.dataset.syncValue === text) return;
        node.dataset.syncValue = text;
        const value = node.dataset.syncSuffix ? `${text} ${node.dataset.syncSuffix}` : text;
        if (node.textContent !== value) node.textContent = value;
      });
      if (type === 'notifications') {
        root.querySelectorAll('[data-sync-mark-all]').forEach((node) => { node.hidden = count === 0; });
        root.querySelectorAll('[data-sync-notification-pulse]').forEach((node) => {
          node.hidden = count === 0;
          const label = node.lastElementChild;
          if (label.dataset.syncValue !== text) {
            label.dataset.syncValue = text;
            label.textContent = `${count} unread`;
          }
        });
      }
      if (!selectors[type]) continue;
      const increased = animate && previous.has(type) && count > previous.get(type);
      if (previous.get(type) === count) continue;
      previous.set(type, count);
      if (!cachedLinks.has(type)) cachedLinks.set(type, document.querySelectorAll(selectors[type]));
      for (const link of cachedLinks.get(type)) {
        const bell = link.matches('.notification-nav-button');
        const mobile = link.closest('.mobile-bottom-nav');
        let badge = link.querySelector('.badge, .workspace-nav-badge, .mobile-nav-badge, .notification-nav-count');
        if (bell) link.setAttribute('aria-label', count ? `Notifications, ${count} unread` : 'Notifications');
        if (!count) {
          badge?.remove();
          continue;
        }
        if (!badge) {
          badge = document.createElement(mobile ? 'i' : 'span');
          badge.className = bell ? 'notification-nav-count' : mobile ? 'mobile-nav-badge'
            : link.closest('.workspace-sidebar') ? 'workspace-nav-badge' : 'badge';
          link.append(badge);
        }
        badge.textContent = bell && count > 9 ? '9+' : text;
        if (increased && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
          badge.getAnimations?.().forEach((effect) => effect.cancel());
          badge.animate?.([{ scale: .82 }, { scale: 1 }], { duration: 150, easing: 'ease-out' });
        }
      }
    }
  }

  function parse(html) {
    if (typeof html !== 'string') throw new Error('Missing synchronization content');
    const template = document.createElement('template');
    template.innerHTML = html;
    return requests.validateMarkup(template.content);
  }

  function addCsrf(fragment, root) {
    const token = root.querySelector('input[name="csrfmiddlewaretoken"]');
    if (!token) return;
    for (const form of fragment.querySelectorAll('form[method="post"]')) {
      if (!form.querySelector('input[name="csrfmiddlewaretoken"]')) form.prepend(token.cloneNode());
    }
  }

  function updateRows(region, fragment) {
    const old = new Map(Array.from(region.children, (node) => [node.dataset.syncKey, node]));
    let cursor = region.firstElementChild;
    for (const row of fragment.children) {
      let node = old.get(row.dataset.syncKey);
      if (node && node.dataset.syncRevision !== row.dataset.syncRevision) {
        const replacement = row.cloneNode(true);
        node.replaceWith(replacement);
        if (cursor === node) cursor = replacement;
        node = replacement;
      }
      if (!node) {
        node = row.cloneNode(true);
        region.insertBefore(node, cursor?.parentElement === region ? cursor : null);
      } else if (node !== cursor) {
        if (!node.matches(':focus-within')) region.insertBefore(node, cursor);
      }
      cursor = node.nextElementSibling;
      old.delete(row.dataset.syncKey);
    }
    for (const node of old.values()) if (!node.matches(':focus-within')) node.remove();
  }

  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('workspace-content');
    const shell = document.body.dataset.workspaceShell;
    const menu = document.querySelector('[data-sync-menu]');
    const status = document.querySelector('[data-sync-connection]');
    const intervals = { summary: 25000, conversation: 4500, inbox: 15000, notifications: 20000,
      'notification-menu': 20000, event: 30000, activities: 40000, dashboard: 55000 };
    const jobs = new Map();
    let pageSignal;
    let timer;
    let active;
    let foreground = false;
    let navigating = false;
    let receipt;
    let stopped = false;
    let failures = 0;
    let retryAt = 0;
    let unreadThrough = 0;

    const allowed = () => !stopped && !foreground && !navigating && !document.hidden && navigator.onLine !== false;
    const networkFactor = () => navigator.connection?.saveData || ['slow-2g', '2g'].includes(navigator.connection?.effectiveType) ? 2 : 1;
    const delay = (job) => {
      const interval = job.topic === 'conversation' && job.unchanged >= 3 ? 9000 : intervals[job.topic];
      return interval * networkFactor() * (.9 + Math.random() * .2);
    };
    const now = () => performance.now();

    // The first successful sync replaces the placeholder. Keep cached rows during refreshes.
    function notificationLoading(loading) {
      const placeholder = menu?.querySelector('.notification-preview-status');
      if (!placeholder) return;
      placeholder.querySelector('.notification-loading').hidden = !loading;
      placeholder.querySelector('.notification-error').hidden = loading;
    }

    function connection() {
      if (navigator.onLine === false) notificationLoading(false);
      status.hidden = navigator.onLine !== false && failures < 2;
      const text = navigator.onLine === false ? requests.t('Offline', 'Hors ligne')
        : requests.t('Reconnecting…', 'Reconnexion…');
      if (!status.hidden && status.dataset.source !== text) {
        status.dataset.source = text;
        status.textContent = text;
      }
    }

    function schedule() {
      clearTimeout(timer);
      if (!allowed() || active || receipt || !jobs.size) return;
      const next = Math.min(...Array.from(jobs.values(), (job) => job.due));
      timer = setTimeout(run, Math.max(0, next - now(), retryAt - now()));
    }

    function cancel() {
      clearTimeout(timer);
      active?.controller.abort();
      receipt?.abort();
    }

    function subscribe(topic, region, immediate = false) {
      const job = { topic, region, due: 0, etag: '', unchanged: 0 };
      job.due = immediate ? now() : now() + delay(job);
      jobs.set(topic, job);
    }

    function refresh(topic) {
      const job = jobs.get(topic);
      if (job) job.due = now();
      schedule();
    }

    function cursorFor(region) {
      let cursor = 0;
      let count = 0;
      for (const row of region.children) {
        const id = Number(row.dataset.syncKey);
        if (Number.isSafeInteger(id) && id > 0) { cursor = Math.max(cursor, id); count++; }
      }
      return { cursor, count };
    }

    async function markRead(job, signal = pageSignal) {
      const form = root.querySelector('form:not([data-background-post])');
      if (receipt || !unreadThrough || !form || !allowed() || signal?.aborted) return;
      const controller = new AbortController();
      receipt = controller;
      const abort = () => controller.abort();
      signal?.addEventListener('abort', abort, { once: true });
      const through = unreadThrough;
      const body = new FormData();
      body.set('csrfmiddlewaretoken', new FormData(form).get('csrfmiddlewaretoken'));
      body.set('action', 'mark_read');
      body.set('through', String(through));
      try {
        const response = await requests.request(location.pathname, { method: 'POST', body, signal: controller.signal, background: true });
        if (response.status === 204 && !controller.signal.aborted && jobs.get(job.topic) === job) {
          if (unreadThrough === through) unreadThrough = 0;
          refresh('summary');
        }
      } catch { /* A read receipt can wait until the reader next views the conversation. */ }
      finally { signal?.removeEventListener('abort', abort); receipt = undefined; schedule(); }
    }

    async function apply(job, data, signal) {
      const region = job.region;
      if (data.counts) applyCounts(data.counts, true);
      if (!region) return true;
      if (data.gone && job.topic === 'event') {
        const notice = document.createElement('p');
        notice.className = 'notice';
        notice.textContent = requests.t('This event is no longer available.', 'Cet événement n’est plus disponible.');
        region.replaceChildren(notice);
        return true;
      }
      const fragment = parse(data.html);
      if (job.topic === 'conversation') {
        if (!data.html && !unreadThrough) return true;
        const viewport = window.visualViewport;
        const visibleBottom = viewport ? viewport.height + viewport.offsetTop : innerHeight;
        const nearEnd = region.getBoundingClientRect().bottom < visibleBottom + 60;
        const wasAtComposer = root.querySelector('.conversation-composer')?.contains(document.activeElement);
        const top = window.scrollY;
        if (data.reset) region.replaceChildren(fragment);
        else if (data.html) {
          region.querySelector('[data-sync-key="empty"]')?.remove();
          const keys = new Set(Array.from(region.children, (row) => row.dataset.syncKey));
          for (const row of fragment.children) if (!keys.has(row.dataset.syncKey)) region.append(row.cloneNode(true));
        }
        if (data.reset) unreadThrough = 0;
        if (!nearEnd && !wasAtComposer && window.scrollY !== top) window.scrollTo({ top, left: window.scrollX, behavior: 'instant' });
        if (Number.isSafeInteger(data.unread)) unreadThrough = Math.max(unreadThrough, data.unread);
        const indicator = root.querySelector('[data-sync-new-messages]');
        if (indicator) indicator.hidden = !unreadThrough || nearEnd;
        if (nearEnd && unreadThrough) await markRead(job, signal);
        return true;
      }
      if (['notifications', 'inbox', 'notification-menu'].includes(job.topic)) {
        if (region.matches(':focus-within') || document.querySelector('dialog[open]')) return false;
        const top = window.scrollY;
        addCsrf(fragment, root);
        updateRows(region, fragment);
        if (window.scrollY !== top) window.scrollTo({ top, left: window.scrollX, behavior: 'instant' });
      } else {
        if (region.matches(':focus-within') || document.querySelector('dialog[open]')) return false;
        const top = window.scrollY;
        addCsrf(fragment, root);
        region.replaceChildren(fragment);
        if (window.scrollY !== top) window.scrollTo({ top, left: window.scrollX, behavior: 'instant' });
        if (typeof data.title === 'string') document.dispatchEvent(new CustomEvent('workspace:title', {
          detail: { title: `${data.title} · Orionex`, translatable: false },
        }));
      }
      return true;
    }

    async function run() {
      if (!allowed() || active || receipt) return;
      const job = [...jobs.values()].sort((a, b) => a.due - b.due)[0];
      if (!job || Math.max(job.due, retryAt) > now()) { schedule(); return; }
      if (job.topic === 'notification-menu') notificationLoading(true);
      const scheduled = job.due = now() + delay(job);
      const controller = new AbortController();
      const request = { controller, job };
      active = request;
      const query = new URLSearchParams({ topic: job.topic });
      if (job.region?.dataset.syncId) query.set('id', job.region.dataset.syncId);
      if (job.topic === 'conversation') for (const [key, value] of Object.entries(cursorFor(job.region))) query.set(key, value);
      if (job.topic === 'activities') query.set('page', new URL(location.href).searchParams.get('page') || '1');
      const headers = { 'X-Orionex-Shell': shell };
      if (job.etag) headers['If-None-Match'] = job.etag;
      let timedOut = false;
      let retryHint = 0;
      const timeout = setTimeout(() => { timedOut = true; controller.abort(); }, 8500);
      try {
        const response = await requests.request(`/workspace/sync/?${query}`, { signal: controller.signal, headers, background: true });
        if (controller.signal.aborted || jobs.get(job.topic) !== job) return;
        if (response.status === 409) {
          document.dispatchEvent(new Event('workspace:identity-changed'));
          return;
        }
        if (response.status === 403 || response.status === 404) {
          if (job.topic === 'notification-menu') notificationLoading(false);
          jobs.delete(job.topic);
          return;
        }
        if (response.status !== 304) {
          const seconds = Number(response.headers.get('Retry-After'));
          if (Number.isFinite(seconds) && seconds > 0) retryHint = seconds * 1000;
          if (!response.ok || !response.headers.get('Content-Type')?.includes('application/json')) throw new Error('Invalid synchronization response');
          const payload = await response.json();
          if (controller.signal.aborted || jobs.get(job.topic) !== job) return;
          if (payload.shell !== shell || payload.topic !== job.topic || !payload.data) throw new Error('Unexpected synchronization response');
          if (await apply(job, payload.data, controller.signal)) job.etag = response.headers.get('ETag') || '';
          if (job.topic === 'conversation') job.unchanged = payload.data.html ? 0 : job.unchanged + 1;
        } else if (job.topic === 'conversation') {
          job.unchanged++;
        }
        if (job.topic === 'conversation' && job.due === scheduled) job.due = now() + delay(job);
        failures = 0;
        retryAt = 0;
      } catch {
        if (timedOut || !controller.signal.aborted) {
          if (job.topic === 'notification-menu' && jobs.get(job.topic) === job) notificationLoading(false);
          failures++;
          const backoff = Math.min(120000, 2500 * 2 ** Math.min(failures - 1, 6) * (.9 + Math.random() * .2));
          retryAt = now() + Math.max(retryHint, backoff);
          job.due = retryAt;
        }
      } finally {
        clearTimeout(timeout);
        if (active === request) active = undefined;
        connection();
        schedule();
      }
    }

    const initial = document.getElementById('workspace-snapshot');
    if (initial) applyCounts(JSON.parse(initial.textContent).counts);
    subscribe('summary');
    document.addEventListener('workspace:mount', ({ detail: { signal } }) => {
      pageSignal = signal;
      unreadThrough = 0;
      for (const topic of jobs.keys()) {
        if (topic !== 'summary' && topic !== 'notification-menu') jobs.delete(topic);
      }
      const region = root.querySelector('[data-sync-region]');
      if (region) subscribe(region.dataset.syncRegion, region);
      else if (root.querySelector('[data-sync-count="upcoming"], [data-sync-count="guests"], [data-sync-count="members"]')) subscribe('dashboard');
      schedule();
    });
    menu?.addEventListener('toggle', () => {
      if (menu.open) {
        notificationLoading(navigator.onLine !== false);
        subscribe('notification-menu', menu.querySelector('[data-sync-region]'), true);
      } else {
        jobs.delete('notification-menu');
        if (active?.job.topic === 'notification-menu') cancel();
      }
      schedule();
    });
    root.addEventListener('click', (event) => {
      if (!event.target.closest('[data-sync-new-messages]')) return;
      const job = jobs.get('conversation');
      if (!job) return;
      job.region.lastElementChild?.scrollIntoView({ block: 'nearest' });
      event.target.closest('[data-sync-new-messages]').hidden = true;
      if (!active) void markRead(job);
      else refresh('conversation');
    });
    document.addEventListener('workspace:foreground-start', () => { foreground = true; cancel(); });
    document.addEventListener('workspace:foreground-end', () => { foreground = false; schedule(); });
    document.addEventListener('workspace:route-start', () => { navigating = true; cancel(); });
    document.addEventListener('workspace:route-end', () => { navigating = false; schedule(); });
    document.addEventListener('workspace:mutated', ({ detail }) => {
      if (typeof detail !== 'string' || !/^\/(notifications|messages|events|guests|members|applications|announcements)\//.test(detail)) return;
      refresh('summary');
      if (menu?.open) refresh('notification-menu');
      const conversation = jobs.get('conversation');
      if (conversation && detail === location.pathname) {
        conversation.unchanged = 0;
        refresh('conversation');
      }
    });
    function resume() {
      if (allowed()) {
        retryAt = 0;
        let spacing = 0;
        for (const job of jobs.values()) {
          job.unchanged = 0;
          job.due = now() + spacing;
          spacing += 600;
        }
      } else cancel();
      connection();
      schedule();
    }
    document.addEventListener('visibilitychange', resume);
    window.addEventListener('online', resume);
    window.addEventListener('offline', resume);
    document.addEventListener('workspace:suspend', () => {
      stopped = true;
      cancel();
      jobs.clear();
      previous.clear();
      cachedLinks.clear();
    });
    connection();
    schedule();
  });

  return { applyCounts };
})();
