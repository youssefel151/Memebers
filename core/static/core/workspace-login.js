document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('[data-workspace-login]');
  const feedback = document.querySelector('[data-login-feedback]');
  const requests = window.orionexRequests;
  requests.bindValidation(form);
  let pending;

  form.addEventListener('submit', async (event) => {
    if (event.defaultPrevented) return;
    const submission = requests.submission(event);
    if (!submission || submission.method !== 'POST' || submission.url.pathname !== '/login/') return;
    event.preventDefault();
    if (pending) return;

    const controller = new AbortController();
    pending = controller;
    let leaving = false;
    const stop = requests.busy(form, submission.button, requests.t('Signing in…', 'Connexion en cours…'));
    const fields = [form.elements.username, form.elements.password];
    feedback.replaceChildren();
    fields.forEach((field) => {
      field.removeAttribute('aria-describedby');
      field.removeAttribute('aria-invalid');
    });

    try {
      const response = await requests.request(submission.url, {
        method: 'POST', body: new FormData(form, submission.button || undefined), signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      if (!response.ok) {
        requests.notice(feedback, requests.responseError(response));
        return;
      }
      const destination = await requests.redirectFrom(response);
      if (controller.signal.aborted) return;
      if (destination) {
        form.elements.password.value = '';
        location.replace(destination);
        leaving = true;
        return;
      }
      const html = await response.text();
      if (controller.signal.aborted) return;
      const page = new DOMParser().parseFromString(html, 'text/html');
      const error = page.querySelector('#sign-in-error');
      if (!error || error.querySelector('script')) throw new Error('Missing sign-in response');
      feedback.replaceChildren(error);
      for (const field of fields) {
        const returned = page.getElementById(field.id);
        field.setAttribute('aria-describedby', error.id);
        if (returned?.getAttribute('aria-invalid') === 'true') field.setAttribute('aria-invalid', 'true');
      }
      error.focus({ preventScroll: true });
    } catch {
      if (!controller.signal.aborted) requests.notice(feedback, requests.t(
        'Sign-in could not be confirmed. Check your connection and try again.',
        'La connexion n’a pas pu être confirmée. Vérifiez votre connexion et réessayez.'
      ));
    } finally {
      form.elements.password.value = '';
      if (!leaving) {
        stop();
        pending = undefined;
      }
    }
  });

  window.addEventListener('pagehide', () => {
    pending?.abort();
    form.elements.password.value = '';
  });
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) location.reload();
  });
});
