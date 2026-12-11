window.bindWorkspaceForms = (root, navigation) => {
  const requests = window.orionexRequests;
  requests.bindValidation(root);
  const searches = new WeakSet();
  let active;
  let confirming = false;

  root.addEventListener('submit', async (event) => {
    if (event.defaultPrevented) return;
    const submission = requests.submission(event);
    if (!submission) return;
    const { form, button, method, url } = submission;
    if (!navigation.supports(url, method)) return;
    event.preventDefault();
    if (navigation.leaving() || searches.has(form) || confirming) return;

    const logout = method === 'POST' && url.pathname === '/logout/';
    if (method === 'POST' && active && !logout) {
      if (form !== active.form) requests.notice(form, requests.t(
        'Wait for the previous action to finish.', 'Attendez la fin de l’action précédente.'
      ));
      return;
    }
    if (form.dataset.confirm) {
      const revision = navigation.revision();
      const message = window.orionexLanguage.originalAttribute(form, 'data-confirm');
      confirming = true;
      try {
        if (!await window.orionexMotion.confirm(message, form.dataset.confirm, navigation.pageSignal(), button)) return;
        if (!root.contains(form) || navigation.revision() !== revision || navigation.leaving()) return;
      } finally { confirming = false; }
    }
    form.querySelector('[data-request-notice]')?.remove();
    const data = new FormData(form, button || undefined);
    const hasFiles = Array.from(data.values()).some((value) => value instanceof File && value.size > 0);
    const stop = requests.busy(form, button, hasFiles ? requests.t('Uploading…', 'Téléversement en cours…')
      : requests.t('Submitting…', 'Envoi en cours…'));

    if (method === 'GET') {
      searches.add(form);
      const params = new URLSearchParams();
      for (const [key, value] of data) params.append(key, value instanceof File ? value.name : value);
      url.search = params.toString();
      try { await navigation.search(url, form); }
      finally { searches.delete(form); stop(); }
      return;
    }

    if (logout) {
      active?.controller.abort();
      navigation.beginLogout();
    }
    const controller = new AbortController();
    const action = { form, controller };
    active = action;
    const revision = navigation.revision();
    const visible = () => !controller.signal.aborted && revision === navigation.revision() && root.contains(form);

    try {
      const response = await requests.request(url, { method: 'POST', body: data, signal: controller.signal });
      if (controller.signal.aborted) return;
      if (!response.ok) {
        if (visible()) requests.notice(form, requests.responseError(response));
        return;
      }
      const destination = await requests.redirectFrom(response);
      if (controller.signal.aborted) return;
      if (destination && !logout) navigation.submitted(form, data);
      if (logout) {
        if (!destination || destination.pathname !== '/login/') throw new Error('Missing sign-out response');
        navigation.signOut(destination);
      } else if (visible()) {
        if (destination) {
          await navigation.follow(destination, form);
        } else if (response.headers.get('Content-Type')?.includes('text/html')) {
          const html = await response.text();
          if (visible()) await navigation.render(html, url, form);
        } else {
          throw new Error('Unexpected submission response');
        }
      }
      if (destination && !logout) document.dispatchEvent(new CustomEvent('workspace:mutated', { detail: url.pathname }));
    } catch {
      if (visible()) requests.notice(form, requests.t(
        'The request could not be confirmed. Check the result before trying again.',
        'La demande n’a pas pu être confirmée. Vérifiez le résultat avant de réessayer.'
      ));
    } finally {
      form.querySelectorAll('input[type="password"]').forEach((input) => { input.value = ''; });
      if (active === action) {
        active = undefined;
        if (logout) navigation.endLogout();
      }
      stop();
    }
  });

  return () => {
    active?.controller.abort();
    active = undefined;
  };
};
