window.orionexRequests = (() => {
  const expired = 'workspace:expired';
  const signOutKey = 'orionex-sign-out';
  let foreground = 0;
  const t = (english, french) => window.orionexLanguage?.copy(english, french) || english;

  function localURL(value) {
    const url = new URL(value, location.href);
    if (url.protocol !== location.protocol || url.origin !== location.origin || url.username || url.password) {
      throw new Error('Invalid destination');
    }
    return url;
  }

  function validateMarkup(root) {
    const blocked = 'script, iframe, object, embed, base, link, meta, template, foreignObject';
    if (root.matches?.(blocked) || root.querySelector(blocked)) throw new Error('Unexpected workspace markup');
    const elements = root.querySelectorAll('*');
    const urls = new Set(['href', 'src', 'action', 'formaction', 'poster']);
    for (const element of root.nodeType === Node.ELEMENT_NODE ? [root, ...elements] : elements) {
      for (const attribute of element.attributes) {
        const name = attribute.localName.toLowerCase();
        if (name.startsWith('on') || name === 'srcdoc') throw new Error('Unexpected workspace attribute');
        if (urls.has(name)) {
          const url = new URL(attribute.value, location.href);
          const anchor = name === 'href' && element.localName === 'a';
          if (!['http:', 'https:'].includes(url.protocol) && !(anchor && ['mailto:', 'tel:'].includes(url.protocol))) {
            throw new Error('Unexpected workspace URL');
          }
          if (name === 'action' || name === 'formaction') localURL(url);
        }
      }
    }
    return root;
  }

  async function request(destination, options = {}) {
    const headers = new Headers(options.headers);
    headers.set('X-Orionex-Request', 'workspace');
    const { background = false, ...init } = options;
    if (!background && foreground++ === 0) document.dispatchEvent(new Event('workspace:foreground-start'));
    try {
      const response = await fetch(localURL(destination), {
        ...init, headers, mode: 'same-origin', credentials: 'same-origin', cache: 'no-store',
        redirect: init.method === 'POST' ? 'error' : 'follow',
      });
      if (response.status === 401 && !init.signal?.aborted) document.dispatchEvent(new Event(expired));
      return response;
    } finally {
      if (!background && --foreground === 0) document.dispatchEvent(new Event('workspace:foreground-end'));
    }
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
    const label = document.createTextNode(text);
    status.replaceChildren(label);
    return () => {
      form.removeAttribute('aria-busy');
      button?.removeAttribute('aria-disabled');
      button?.classList.remove('is-submitting');
      if (status.firstChild === label) status.replaceChildren();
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

  function bindValidation(root) {
    const errors = new WeakMap();
    let errorId = 0;
    let focusScheduled = false;
    root.addEventListener('invalid', (event) => {
      const field = event.target;
      const validity = field.validity;
      const email = field.type === 'email' && validity.typeMismatch;
      const message = validity.valueMissing ? t('This field is required.', 'Ce champ est obligatoire.')
        : email ? t('Enter a valid email address.', 'Saisissez une adresse e-mail valide.')
        : t('Check the value in this field.', 'Vérifiez la valeur saisie dans ce champ.');
      event.preventDefault();
      let entry = errors.get(field);
      if (!entry) {
        const error = document.createElement('span');
        error.className = 'workspace-field-error';
        error.id = `workspace-field-error-${++errorId}`;
        error.setAttribute('role', 'alert');
        const description = field.getAttribute('aria-describedby');
        entry = { error, description, invalid: field.getAttribute('aria-invalid') };
        errors.set(field, entry);
        field.setAttribute('aria-describedby', [description, error.id].filter(Boolean).join(' '));
        field.setAttribute('aria-invalid', 'true');
        field.after(error);
      }
      entry.error.textContent = message;
      if (!focusScheduled) {
        focusScheduled = true;
        queueMicrotask(() => { focusScheduled = false; field.focus(); });
      }
    }, true);
    function clear({ target: field }) {
      const entry = errors.get(field);
      if (!entry || !field.validity.valid) return;
      for (const [name, value] of [['aria-describedby', entry.description], ['aria-invalid', entry.invalid]]) {
        if (value === null) field.removeAttribute(name);
        else field.setAttribute(name, value);
      }
      errors.delete(field);
      entry.error.remove();
    }
    root.addEventListener('input', clear);
    root.addEventListener('change', clear);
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

  return { bindValidation, busy, clearPass, notice, notifySignOut, redirectFrom, request, responseError, signOutKey, submission, t, validateMarkup };
})();
