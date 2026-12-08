window.orionexRequests = (() => {
  const expired = 'workspace:expired';
  const signOutKey = 'orionex-sign-out';
  const t = (english, french) => document.documentElement.lang === 'fr' ? french : english;

  function localURL(value) {
    const url = new URL(value, location.href);
    if (url.origin !== location.origin || url.username || url.password) throw new Error('Invalid destination');
    return url;
  }

  async function request(destination, options = {}) {
    const headers = new Headers(options.headers);
    headers.set('X-Orionex-Request', 'workspace');
    const response = await fetch(localURL(destination), {
      ...options, headers, mode: 'same-origin', credentials: 'same-origin', cache: 'no-store',
      redirect: options.method === 'POST' ? 'error' : 'follow',
    });
    if (response.status === 401 && !options.signal?.aborted) document.dispatchEvent(new Event(expired));
    return response;
  }

  async function redirectFrom(response) {
    if (!response.ok || !response.headers.get('Content-Type')?.includes('application/json')) return;
    const data = await response.json();
    if (typeof data.location !== 'string' || !data.location) throw new Error('Missing destination');
    return localURL(data.location);
  }

  function submission(event) {
    const form = event.target;
    const button = event.submitter;
    const target = button?.getAttribute('formtarget') || form.getAttribute('target');
    if ((target && target !== '_self') || form.hasAttribute('data-background-post')) return;
    const method = (button?.getAttribute('formmethod') || form.method).toUpperCase();
    if (method !== 'GET' && method !== 'POST') return;
    let url;
    try { url = localURL(button?.getAttribute('formaction') || form.action); } catch { return; }
    return { form, button, method, url };
  }

  function busy(form, submitter, text) {
    const button = submitter || form.querySelector('button[type="submit"], button:not([type]), input[type="submit"]');
    const status = document.getElementById('form-feedback');
    form.setAttribute('aria-busy', 'true');
    button?.setAttribute('aria-disabled', 'true');
    button?.classList.add('is-submitting');
    status.textContent = text;
    return () => {
      form.removeAttribute('aria-busy');
      button?.removeAttribute('aria-disabled');
      button?.classList.remove('is-submitting');
      if (status.textContent === text) status.textContent = '';
    };
  }

  function notice(container, message) {
    container.querySelector('[data-request-notice]')?.remove();
    const element = document.createElement('p');
    element.className = 'notice notice-error';
    element.dataset.requestNotice = '';
    element.setAttribute('role', 'alert');
    element.tabIndex = -1;
    element.textContent = message;
    container.prepend(element);
    element.focus({ preventScroll: true });
  }

  function responseError(response) {
    if (response.status === 403) return t(
      'This request was denied. If you still have access, refresh the page and try again.',
      'La demande a été refusée. Si vous avez toujours accès, actualisez la page et réessayez.'
    );
    if (response.status === 429) return t('Too many requests. Please wait before trying again.',
      'Trop de demandes. Patientez avant de réessayer.');
    if (response.status === 413) return t('The upload is too large.', 'Le fichier est trop volumineux.');
    if (response.status === 404) return t('This item is no longer available.', 'Cet élément n’est plus disponible.');
    return t('The server could not confirm this request. Check the result before trying again.',
      'Le serveur n’a pas pu confirmer cette demande. Vérifiez le résultat avant de réessayer.');
  }

  function clearPass() {
    try { localStorage.removeItem('orionex-pass'); } catch { /* Storage disabled. */ }
    navigator.serviceWorker?.controller?.postMessage('clear-pass');
  }

  function notifySignOut() {
    try { localStorage.setItem(signOutKey, Date.now().toString()); } catch { /* Storage disabled. */ }
  }

  return { busy, clearPass, notice, notifySignOut, redirectFrom, request, responseError, signOutKey, submission, t };
})();
