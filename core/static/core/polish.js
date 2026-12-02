/* Orionex mobile polish: PWA registration, offline pass, count-up numbers, small mobile conveniences. */
(() => {
  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lang = () => (document.documentElement.lang === 'fr' ? 'fr' : 'en');
  const t = (en, fr) => (lang() === 'fr' ? fr : en);

  /* Service worker (installable app + offline pass). */
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    /* Remember the member pass on this device so it still opens with no signal. */
    const qrImage = document.querySelector('.profile-qr-panel .qr-frame img');
    if (qrImage) {
      try {
        const src = new URL(qrImage.getAttribute('src'), location.href).pathname;
        const nameNode = document.querySelector('.membership-card-details h2');
        localStorage.setItem('orionex-pass', JSON.stringify({ name: nameNode ? nameNode.textContent.trim() : '', qr: src }));
      } catch (e) {}

      /* Tap the QR to enlarge it. */
      const frame = qrImage.closest('.qr-frame');
      if (frame) {
        frame.addEventListener('click', () => {
          const overlay = document.createElement('div');
          overlay.className = 'qr-zoom';
          overlay.setAttribute('role', 'dialog');
          overlay.setAttribute('aria-label', t('Member QR code', 'QR code du membre'));
          const big = document.createElement('img');
          big.src = qrImage.src;
          big.alt = qrImage.alt;
          const hint = document.createElement('p');
          hint.textContent = t('Tap anywhere to close', 'Touchez l’écran pour fermer');
          overlay.append(big, hint);
          const close = () => overlay.remove();
          overlay.addEventListener('click', close);
          document.addEventListener('keydown', function onKey(e) {
            if (e.key === 'Escape') { close(); document.removeEventListener('keydown', onKey); }
          });
          document.body.appendChild(overlay);
        });
      }
    }

    /* Forget the stored pass when signing out. */
    document.addEventListener('submit', (event) => {
      const form = event.target;
      if (form && form.getAttribute && /\/logout\/?$/.test(form.getAttribute('action') || '')) {
        try { localStorage.removeItem('orionex-pass'); } catch (e) {}
        if (navigator.serviceWorker && navigator.serviceWorker.controller) navigator.serviceWorker.controller.postMessage('clear-pass');
      }
    });

    /* Numbers count up when they scroll into view. */
    if (!reduceMotion && 'IntersectionObserver' in window) {
      const targets = [...document.querySelectorAll('.stat strong, .dashboard-stat strong')].filter((el) => /^\d{1,6}$/.test(el.textContent.trim()));
      const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          io.unobserve(entry.target);
          const el = entry.target;
          const end = parseInt(el.textContent.trim(), 10);
          if (end < 2) return;
          const start = performance.now();
          const duration = 900;
          const tick = (now) => {
            const p = Math.min(1, (now - start) / duration);
            el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
            if (p < 1) requestAnimationFrame(tick);
          };
          el.textContent = '0';
          requestAnimationFrame(tick);
        });
      }, { threshold: 0.6 });
      targets.forEach((el) => io.observe(el));
    }

    /* Show/hide password. */
    document.querySelectorAll('.login-wrap input[type="password"]').forEach((input) => {
      const field = input.closest('.field');
      if (!field) return;
      field.classList.add('has-toggle');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'password-toggle';
      const sync = () => {
        const hidden = input.type === 'password';
        button.textContent = hidden ? t('Show', 'Afficher') : t('Hide', 'Masquer');
        button.setAttribute('aria-label', hidden ? t('Show password', 'Afficher le mot de passe') : t('Hide password', 'Masquer le mot de passe'));
      };
      button.addEventListener('click', () => { input.type = input.type === 'password' ? 'text' : 'password'; sync(); });
      sync();
      field.appendChild(button);
    });

    /* Phones, signed-in: theme and language controls live in the menu drawer. */
    const sidebar = document.querySelector('.workspace-sidebar');
    const themeToggle = document.querySelector('.theme-toggle');
    const languageToggle = document.querySelector('.language-quick-toggle');
    if (sidebar && themeToggle && languageToggle) {
      const row = document.createElement('div');
      row.className = 'pref-row';
      const themeBtn = document.createElement('button');
      themeBtn.type = 'button';
      themeBtn.className = 'pref-btn pref-theme';
      themeBtn.innerHTML = themeToggle.innerHTML;
      const languageBtn = document.createElement('button');
      languageBtn.type = 'button';
      languageBtn.className = 'pref-btn';
      /* Keep labels in sync WITHOUT a MutationObserver: language.js already observes the page, and two
         observers rewriting each other's text would loop forever. Only write when the value changed. */
      const setIfChanged = (node, prop, value) => { if (node[prop] !== value) node[prop] = value; };
      const mirror = () => {
        themeBtn.setAttribute('aria-label', themeToggle.getAttribute('aria-label') || '');
        languageBtn.setAttribute('aria-label', languageToggle.getAttribute('aria-label') || '');
        setIfChanged(languageBtn, 'textContent', languageToggle.textContent.trim());
      };
      const mirrorSoon = () => window.setTimeout(mirror, 60);
      themeBtn.addEventListener('click', () => { themeToggle.click(); mirrorSoon(); });
      languageBtn.addEventListener('click', () => { languageToggle.click(); mirrorSoon(); window.setTimeout(mirror, 400); });
      themeToggle.addEventListener('click', mirrorSoon);
      languageToggle.addEventListener('click', mirrorSoon);
      mirror();
      row.append(themeBtn, languageBtn);
      const account = sidebar.querySelector('.workspace-sidebar-account');
      sidebar.insertBefore(row, account || null);
    }

    /* Desktop-only member-card tilt; touch devices keep the card still. */
    const memberCard = document.querySelector('.membership-card');
    const finePointer = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
    if (memberCard && finePointer && !reduceMotion) {
      memberCard.addEventListener('pointermove', (event) => {
        if (event.pointerType !== 'mouse') return;
        const rect = memberCard.getBoundingClientRect();
        const x = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
        const y = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
        memberCard.style.setProperty('--card-rotate-x', `${((0.5 - y) * 5).toFixed(2)}deg`);
        memberCard.style.setProperty('--card-rotate-y', `${((x - 0.5) * 6).toFixed(2)}deg`);
        memberCard.style.setProperty('--card-pointer-x', `${(x * 100).toFixed(1)}%`);
        memberCard.style.setProperty('--card-pointer-y', `${(y * 100).toFixed(1)}%`);
        memberCard.classList.add('is-tilting');
      });
      memberCard.addEventListener('pointerleave', () => {
        memberCard.style.setProperty('--card-rotate-x', '0deg');
        memberCard.style.setProperty('--card-rotate-y', '0deg');
        memberCard.style.setProperty('--card-pointer-x', '50%');
        memberCard.style.setProperty('--card-pointer-y', '50%');
        memberCard.classList.remove('is-tilting');
      });
    }

    /* A short buzz on success messages (supported browsers only). */
    if (navigator.vibrate && document.querySelector('.toast-success')) navigator.vibrate(18);
  });
})();
