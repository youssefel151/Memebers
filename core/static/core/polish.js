/* Orionex mobile polish: PWA registration, offline pass, and progressive interactions. */
(() => {
  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lang = () => (document.documentElement.lang === 'fr' ? 'fr' : 'en');
  const t = (en, fr) => window.orionexLanguage?.copy(en, fr) || (lang() === 'fr' ? fr : en);
  const motionPreferenceKey = 'orionex-motion-tilt';
  const orientationPermissionRequired = () => 'DeviceOrientationEvent' in window && typeof window.DeviceOrientationEvent.requestPermission === 'function';
  const readMotionPreference = () => {
    try {
      const saved = localStorage.getItem(motionPreferenceKey);
      return saved === null ? !orientationPermissionRequired() : saved === 'on';
    } catch (e) { return !orientationPermissionRequired(); }
  };
  const saveMotionPreference = (enabled) => {
    try { localStorage.setItem(motionPreferenceKey, enabled ? 'on' : 'off'); } catch (e) {}
  };
  const submitBackgroundForm = (form, signal) => {
    const destination = form.getAttribute('action') || window.location.href;
    const request = signal ? window.orionexRequests.request : fetch;
    request(destination, { method: 'POST', body: new FormData(form), redirect: 'error', signal })
      .then((response) => {
        if (response.status !== 200 || signal?.aborted) return;
        if (signal) document.dispatchEvent(new CustomEvent('workspace:refresh'));
        else location.reload();
      })
      .catch(() => {});
  };

  const mountPage = (root, signal) => {
    root.querySelectorAll('form[data-background-post]').forEach((form) => {
      if (!document.hidden) submitBackgroundForm(form, signal);
      else document.addEventListener('visibilitychange', function submitWhenVisible() {
        if (document.hidden) return;
        document.removeEventListener('visibilitychange', submitWhenVisible);
        submitBackgroundForm(form, signal);
      }, { signal });
    });

    const motionSetting = root.querySelector('#membership-motion-tilt');
    const motionSettingStatus = root.querySelector('#membership-motion-status');
    if (motionSetting) {
      const finePointer = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
      const hasOrientation = 'DeviceOrientationEvent' in window && window.isSecureContext;
      motionSetting.checked = readMotionPreference();
      if (reduceMotion) {
        motionSetting.checked = false;
        motionSetting.disabled = true;
        if (motionSettingStatus) motionSettingStatus.textContent = t('Motion tilt is off while reduced motion is enabled.', 'L’inclinaison est désactivée car la réduction des animations est activée.');
      } else if (!finePointer && !hasOrientation) {
        motionSetting.disabled = true;
        if (motionSettingStatus) motionSettingStatus.textContent = t('Motion tilt is unavailable in this browser.', 'L’inclinaison n’est pas disponible dans ce navigateur.');
      } else {
        if (motionSettingStatus) motionSettingStatus.textContent = t(
          motionSetting.checked ? 'Motion tilt is on.' : 'Motion tilt is off.',
          motionSetting.checked ? 'L’inclinaison est activée.' : 'L’inclinaison est désactivée.'
        );
        motionSetting.addEventListener('change', async () => {
          if (motionSetting.checked && orientationPermissionRequired()) {
            try {
              const permission = await window.DeviceOrientationEvent.requestPermission();
              if (permission !== 'granted') {
                motionSetting.checked = false;
                saveMotionPreference(false);
                if (motionSettingStatus) motionSettingStatus.textContent = t('Motion access was denied.', 'L’accès au mouvement a été refusé.');
                return;
              }
            } catch (e) {
              motionSetting.checked = false;
              saveMotionPreference(false);
              if (motionSettingStatus) motionSettingStatus.textContent = t('Motion access was denied.', 'L’accès au mouvement a été refusé.');
              return;
            }
          }
          saveMotionPreference(motionSetting.checked);
          if (motionSettingStatus) motionSettingStatus.textContent = t(
            motionSetting.checked ? 'Motion tilt is on.' : 'Motion tilt is off.',
            motionSetting.checked ? 'L’inclinaison est activée.' : 'L’inclinaison est désactivée.'
          );
        });
      }
    }

    /* Remember the member pass on this device so it still opens with no signal. */
    const qrImage = root.querySelector('.profile-qr-panel .qr-frame img');
    if (qrImage) {
      try {
        const src = new URL(qrImage.getAttribute('src'), location.href).pathname;
        const nameNode = root.querySelector('.membership-card-details h2');
        localStorage.setItem('orionex-pass', JSON.stringify({ name: nameNode ? nameNode.textContent.trim() : '', qr: src }));
      } catch (e) {}

      /* Tap the QR to enlarge it. */
      const frame = qrImage.closest('.qr-frame');
      if (frame) {
        let openDialog;
        signal?.addEventListener('abort', () => openDialog?.remove(), { once: true });
        frame.addEventListener('click', () => {
          const overlay = document.createElement('dialog');
          openDialog = overlay;
          overlay.className = 'qr-zoom';
          overlay.setAttribute('aria-label', t('Member QR code', 'QR code du membre'));
          const big = document.createElement('img');
          big.src = qrImage.src;
          big.alt = qrImage.alt;
          const close = document.createElement('button');
          close.type = 'button';
          close.className = 'button button-light';
          close.textContent = t('Close', 'Fermer');
          overlay.addEventListener('close', () => {
            overlay.remove();
            openDialog = undefined;
            if (!signal?.aborted) frame.focus();
          });
          overlay.append(big, close);
          document.body.appendChild(overlay);
          const motion = window.orionexMotion;
          const dismiss = motion ? motion.openDialog(overlay, signal, frame) : () => overlay.close();
          if (!motion) overlay.showModal();
          close.addEventListener('click', () => dismiss());
          overlay.addEventListener('click', (event) => {
            if (event.target === overlay) dismiss();
          });
        });
      }
    }

    /* Show/hide password. */
    root.querySelectorAll('.login-wrap input[type="password"]').forEach((input) => {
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

    /* Apply the member's saved tilt preference to the membership card. */
    const memberCard = root.querySelector('.membership-card');
    const finePointer = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
    if (memberCard && !reduceMotion && readMotionPreference()) {
      const resetTilt = () => {
        memberCard.style.setProperty('--card-rotate-x', '0deg');
        memberCard.style.setProperty('--card-rotate-y', '0deg');
        memberCard.style.setProperty('--card-pointer-x', '50%');
        memberCard.style.setProperty('--card-pointer-y', '50%');
        memberCard.classList.remove('is-tilting');
      };

      if (finePointer) {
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
        memberCard.addEventListener('pointerleave', resetTilt);
      } else if ('DeviceOrientationEvent' in window && window.isSecureContext) {
        let neutralBeta = null;
        let neutralGamma = null;

        const onOrientation = (event) => {
          if (document.hidden || event.beta === null || event.gamma === null) return;
          if (neutralBeta === null || neutralGamma === null) {
            neutralBeta = event.beta;
            neutralGamma = event.gamma;
            return;
          }
          const deltaBeta = Math.max(-18, Math.min(18, event.beta - neutralBeta));
          const deltaGamma = Math.max(-18, Math.min(18, event.gamma - neutralGamma));
          memberCard.style.setProperty('--card-rotate-x', `${(-deltaBeta * .3).toFixed(2)}deg`);
          memberCard.style.setProperty('--card-rotate-y', `${(deltaGamma * .38).toFixed(2)}deg`);
          memberCard.style.setProperty('--card-pointer-x', `${(50 + deltaGamma * 2.2).toFixed(1)}%`);
          memberCard.style.setProperty('--card-pointer-y', `${(50 + deltaBeta * 2.2).toFixed(1)}%`);
          memberCard.classList.add('is-tilting');
        };

        window.addEventListener('deviceorientation', onOrientation, { passive: true, signal });

        document.addEventListener('visibilitychange', () => {
          if (document.hidden) {
            neutralBeta = null;
            neutralGamma = null;
            resetTilt();
          }
        }, { signal });
      }
    }
  };
  document.addEventListener('workspace:mount', ({ detail: { root, signal } }) => mountPage(root, signal));

  /* Service worker (installable app + offline pass). */
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    const deviceNotice = document.querySelector('[data-device-notice]');
    if (deviceNotice) {
      const noticeKey = 'orionex-device-notice-v1';
      try { deviceNotice.hidden = localStorage.getItem(noticeKey) === 'seen'; }
      catch (error) { deviceNotice.hidden = false; }
      deviceNotice.querySelector('[data-dismiss-device-notice]').addEventListener('click', () => {
        try { localStorage.setItem(noticeKey, 'seen'); } catch (error) {}
        deviceNotice.hidden = true;
        document.getElementById('main-content').focus();
      });
    }

    const formFeedback = document.getElementById('form-feedback');
    if (!document.body.dataset.workspaceShell) mountPage(document);
    const errorSummary = document.querySelector('.form-error-summary');
    errorSummary?.focus();
    const submittingForms = new Map();
    document.addEventListener('submit', (event) => {
      const form = event.target;
      if (event.defaultPrevented || submittingForms.has(form)) {
        event.preventDefault();
        return;
      }
      if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
        event.preventDefault();
        return;
      }

      const button = event.submitter;
      if (!button || (button.getAttribute('formmethod') || form.method).toLowerCase() !== 'post') return;

      submittingForms.set(form, button);
      form.setAttribute('aria-busy', 'true');
      // Keep the button enabled for native form serialization, including its name and value.
      button.setAttribute('aria-disabled', 'true');
      button.classList.add('is-submitting');
      formFeedback.textContent = t('Submitting…', 'Envoi en cours…');
    });

    window.addEventListener('pageshow', (event) => {
      if (!event.persisted) return;
      for (const [form, button] of submittingForms) {
        form.removeAttribute('aria-busy');
        button.removeAttribute('aria-disabled');
        button.classList.remove('is-submitting');
      }
      submittingForms.clear();
      formFeedback.textContent = '';
    });

    /* Forget the stored pass when signing out. */
    document.addEventListener('submit', (event) => {
      if (event.defaultPrevented) return;
      const form = event.target;
      if (form && form.getAttribute && /\/logout\/?$/.test(form.getAttribute('action') || '')) {
        if (window.orionexRequests) {
          window.orionexRequests.clearPass();
          window.orionexRequests.notifySignOut();
        } else {
          try { localStorage.removeItem('orionex-pass'); } catch (e) {}
          navigator.serviceWorker?.controller?.postMessage('clear-pass');
        }
      }
    });

    /* Animate public content once, with its final values already in the DOM. */
    if (!reduceMotion && 'IntersectionObserver' in window && 'animate' in Element.prototype) {
      const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
      const styles = getComputedStyle(document.documentElement);
      const easing = styles.getPropertyValue('--ease-out').trim();
      const duration = parseFloat(styles.getPropertyValue('--motion-section'));
      const active = new Set();
      const observer = new IntersectionObserver((entries) => {
        entries.forEach(({ target, isIntersecting }) => {
          if (!isIntersecting) return;
          observer.unobserve(target);
          if (motion.matches) return;
          const items = [...target.children].filter((child) => child.matches('.card, .stat')).slice(0, 6);
          items.forEach((item, index) => {
            if (item.matches(':focus-within')) return;
            const stats = item.classList.contains('stat');
            const animation = item.animate([
              { opacity: stats ? 1 : .84, transform: stats ? 'scale(.98)' : 'translateY(8px)' },
              { opacity: 1, transform: 'none' },
            ], { duration, delay: Math.min(index, 4) * 38, easing });
            active.add(animation);
            animation.finished.then(() => active.delete(animation), () => active.delete(animation));
          });
        });
      }, { threshold: .22 });
      document.querySelectorAll('body:not(.workspace-app) [data-stagger], .landing-page .stat-strip')
        .forEach((group) => observer.observe(group));
      motion.addEventListener('change', () => {
        if (motion.matches) active.forEach((animation) => animation.cancel());
      });
    }

    const heroArt = document.querySelector('.hero-visual');
    if (heroArt) {
      const allowParallax = window.matchMedia('(prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine)');
      const hero = heroArt.closest('.hero');
      let frame;
      const resetParallax = () => {
        cancelAnimationFrame(frame);
        heroArt.style.removeProperty('--hero-shift-x');
        heroArt.style.removeProperty('--hero-shift-y');
      };
      hero.addEventListener('pointermove', (event) => {
        if (!allowParallax.matches || event.pointerType !== 'mouse') return;
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => {
          const rect = hero.getBoundingClientRect();
          heroArt.style.setProperty('--hero-shift-x', `${(event.clientX - rect.left) / rect.width * 14 - 7}px`);
          heroArt.style.setProperty('--hero-shift-y', `${(event.clientY - rect.top) / rect.height * 10 - 5}px`);
        });
      }, { passive: true });
      hero.addEventListener('pointerleave', resetParallax);
      allowParallax.addEventListener('change', resetParallax);
    }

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
      themeBtn.replaceChildren(...Array.from(themeToggle.childNodes, (node) => node.cloneNode(true)));
      const languageBtn = document.createElement('button');
      languageBtn.type = 'button';
      languageBtn.className = 'pref-btn';
      const workspaceLanguage = Boolean(document.body.dataset.workspaceShell);
      if (workspaceLanguage) {
        languageBtn.dataset.workspaceLanguageToggle = '';
        languageBtn.translate = false;
      }
      /* Keep labels in sync WITHOUT a MutationObserver: language.js already observes the page, and two
         observers rewriting each other's text would loop forever. Only write when the value changed. */
      const setIfChanged = (node, prop, value) => { if (node[prop] !== value) node[prop] = value; };
      const mirror = () => {
        themeBtn.setAttribute('aria-label', themeToggle.getAttribute('aria-label') || '');
        if (!workspaceLanguage) {
          languageBtn.setAttribute('aria-label', languageToggle.getAttribute('aria-label') || '');
          setIfChanged(languageBtn, 'textContent', languageToggle.textContent.trim());
        }
      };
      const mirrorSoon = () => window.setTimeout(mirror, 60);
      themeBtn.addEventListener('click', () => { themeToggle.click(); mirrorSoon(); });
      themeToggle.addEventListener('click', mirrorSoon);
      if (!workspaceLanguage) {
        languageBtn.addEventListener('click', () => { languageToggle.click(); mirrorSoon(); window.setTimeout(mirror, 400); });
        languageToggle.addEventListener('click', mirrorSoon);
      }
      mirror();
      row.append(themeBtn, languageBtn);
      const account = sidebar.querySelector('.workspace-sidebar-account');
      sidebar.insertBefore(row, account || null);
      if (workspaceLanguage) window.orionexLanguage.syncControls(row);
    }


  });
})();
