(() => {
  const nonce = document.currentScript.nonce;
  let scannerLibrary;

  const loadScanner = () => {
    if (!scannerLibrary) {
      scannerLibrary = new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = 'https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js';
        script.integrity = 'sha384-c9d8RFSL+u3exBOJ4Yp3HUJXS4znl9f+z66d1y54ig+ea249SpqR+w1wyvXz/lk+';
        script.crossOrigin = 'anonymous';
        script.nonce = nonce;
        script.onload = () => resolve(window.Html5QrcodeScanner);
        script.onerror = () => {
          script.remove();
          scannerLibrary = undefined;
          reject(new Error('Scanner library unavailable'));
        };
        document.head.append(script);
      });
    }
    return scannerLibrary;
  };

  async function mountScanner(root, signal) {
    const reader = root.querySelector('.scanner #reader');
    if (!reader) return;
    const panel = reader.closest('.scanner');
    const result = panel.querySelector('#result');
    const csrf = panel.querySelector('[name=csrfmiddlewaretoken]');
    const event = panel.querySelector('#event');
    const show = (message, status) => {
      result.textContent = message;
      result.className = `status-${status}`;
    };

    try {
      const Scanner = await loadScanner();
      if (signal.aborted) return;
      const scanner = new Scanner(reader.id, { fps: 10, qrbox: { width: 240, height: 240 } }, false);
      let busy = false;
      let cooldown;

      const scan = async (token) => {
        if (busy || signal.aborted) return;
        busy = true;
        try {
          const response = await window.orionexRequests.request('/scan/mark/', {
            method: 'POST', signal,
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf.value },
            body: JSON.stringify({ token, event: event.value }),
          });
          const data = await response.json();
          if (signal.aborted) return;
          if (data.status === 'ok') {
            show(`${data.name} checked in${data.entry_type === 'walkin' ? ' · walk-in' : ''}`, 'ok');
            navigator.vibrate?.(60);
          } else if (data.status === 'already') {
            show(`Already checked in · ${data.name}`, 'already');
          } else {
            show(data.message || 'Unable to check in', 'error');
            navigator.vibrate?.([90, 60, 90]);
          }
        } catch {
          if (!signal.aborted) show('Connection error. Please try again.', 'error');
        } finally {
          if (!signal.aborted) cooldown = window.setTimeout(() => { busy = false; }, 2200);
        }
      };

      signal.addEventListener('abort', () => {
        window.clearTimeout(cooldown);
        const stream = reader.querySelector('video')?.srcObject;
        scanner.clear().catch(() => stream?.getTracks().forEach((track) => track.stop()));
      }, { once: true });
      scanner.render(scan);
    } catch {
      if (!signal.aborted) show('Scanner could not load. Check your internet connection and refresh.', 'error');
    }
  }

  document.addEventListener('workspace:mount', ({ detail: { root, signal } }) => {
    const compose = root.querySelector('#new-message-form');
    if (compose) {
      const toggle = root.querySelector('#new-message-toggle');
      const setOpen = (open) => {
        compose.hidden = !open;
        toggle.setAttribute('aria-expanded', String(open));
        if (open) compose.querySelector('#recipient-id').focus();
      };
      toggle.addEventListener('click', () => setOpen(compose.hidden), { signal });
      root.querySelector('#new-message-cancel').addEventListener('click', () => setOpen(false), { signal });
      root.addEventListener('click', (event) => {
        if (!event.target.closest('[data-open-new-message]')) return;
        event.preventDefault();
        setOpen(true);
      }, { signal });
    }

    root.querySelectorAll('.roster-public-team-form input[type="checkbox"]').forEach((checkbox) => {
      checkbox.addEventListener('change', () => checkbox.form.requestSubmit(), { signal });
    });
    root.querySelectorAll('.roster-permission-form').forEach((form) => {
      const toggle = form.querySelector('[data-permission-toggle]');
      const master = toggle.querySelector('input');
      const grid = form.querySelector('.roster-permission-grid');
      const permissions = [...grid.querySelectorAll('input[type="checkbox"]')];
      const syncMaster = () => {
        master.checked = permissions.every((permission) => permission.checked);
      };
      master.addEventListener('change', () => {
        permissions.forEach((permission) => { permission.checked = master.checked; });
      }, { signal });
      grid.addEventListener('change', syncMaster, { signal });
      syncMaster();
      toggle.hidden = false;
    });

    root.querySelectorAll('[data-copy-setup-link], #copy-setup-link, [data-copy-invitation]').forEach((button) => {
      button.addEventListener('click', async () => {
        const setupId = button.dataset.copySetupLink;
        const field = setupId ? root.querySelector(`#${CSS.escape(setupId)}`) : root.querySelector('#member-setup-link');
        const value = button.dataset.copyInvitation ?? field?.value;
        if (value === undefined) return;
        try {
          await navigator.clipboard.writeText(value);
        } catch {
          if (signal.aborted) return;
          const input = field || document.createElement('textarea');
          if (!field) {
            input.value = value;
            root.append(input);
          }
          input.select();
          document.execCommand('copy');
          if (!field) input.remove();
        }
        if (signal.aborted) return;
        const status = setupId ? root.querySelector(`[data-copy-setup-status="${CSS.escape(setupId)}"]`)
          : root.querySelector('#copy-setup-status');
        (status || button).textContent = field ? 'Link copied.' : 'Link copied';
      }, { signal });
    });

    mountScanner(root, signal);
  });
})();
