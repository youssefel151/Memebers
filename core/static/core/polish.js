/* Orionex mobile polish: PWA registration, offline pass, and progressive interactions. */
(() => {
  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lang = () => (document.documentElement.lang === 'fr' ? 'fr' : 'en');
  const t = (en, fr) => (lang() === 'fr' ? fr : en);
  const normalizeChoice = (value) => value.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
  const addChoiceSearch = (select) => {
    if (select.multiple || select.querySelector('optgroup')) return;
    const options = [...select.options];
    const choices = options.filter((option) => option.value);
    if (choices.length < 8) return;

    const search = document.createElement('input');
    search.type = 'search';
    search.className = 'choice-search-input';
    search.placeholder = 'Search choices';
    search.setAttribute('aria-label', 'Search choices');
    search.setAttribute('aria-controls', select.id);
    const feedback = document.createElement('span');
    feedback.className = 'choice-search-feedback meta';
    feedback.setAttribute('role', 'status');
    select.before(search);
    select.after(feedback);

    const applySearch = () => {
      const selected = select.selectedOptions[0];
      const terms = normalizeChoice(search.value).trim().split(/\s+/).filter(Boolean);
      const matching = choices.filter((option) => {
        const label = normalizeChoice(option.label);
        return terms.every((term) => label.includes(term));
      });
      const visible = new Set(matching);
      // Keep the current value available even when it does not match the search.
      select.replaceChildren(...options.filter((option) => !option.value || option === selected || visible.has(option)));
      select.selectedIndex = selected ? [...select.options].indexOf(selected) : -1;
      feedback.textContent = terms.length
        ? t(`${matching.length} matching choices`, `${matching.length} choix correspondants`)
        : '';
    };

    search.addEventListener('input', applySearch);
    search.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        select.focus();
      } else if (event.key === 'Escape' && search.value) {
        search.value = '';
        applySearch();
      }
    });
    select.form?.addEventListener('reset', () => {
      // Restore the full list before the browser resets the selected value.
      search.value = '';
      applySearch();
    });
  };
  const pulseConfirmation = (button) => {
    button.classList.remove('is-confirmed');
    void button.offsetWidth;
    button.classList.add('is-confirmed');
  };
  const copyLink = async (value) => {
    if (!value) return false;
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(value);
        return true;
      } catch (error) {
        // Try the legacy copy command when clipboard permission is unavailable.
      }
    }
    const previousFocus = document.activeElement;
    const field = document.createElement('textarea');
    field.value = value;
    field.readOnly = true;
    field.className = 'clipboard-copy-field';
    document.body.appendChild(field);
    try {
      field.select();
      return document.execCommand('copy');
    } catch (error) {
      return false;
    } finally {
      field.remove();
      previousFocus?.focus({ preventScroll: true });
    }
  };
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
  const submitBackgroundForm = (form) => {
    const destination = form.getAttribute('action') || window.location.href;
    fetch(destination, { method: 'POST', body: new FormData(form), redirect: 'error' })
      .then((response) => { if (response.status === 200) location.reload(); })
      .catch(() => {});
  };

  /* Service worker (installable app + offline pass). */
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('select[data-search-select][id]').forEach(addChoiceSearch);
    if (window.location.hash === '#add-task') {
      const taskForm = document.getElementById('add-task');
      if (taskForm) taskForm.open = true;
    }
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
    const errorSummary = document.querySelector('.form-error-summary');
    errorSummary?.focus();
    document.querySelectorAll('[data-confirmation-target]').forEach((confirmation) => {
      const button = document.getElementById(confirmation.dataset.confirmationTarget);
      if (button instanceof HTMLButtonElement) {
        const formDisclosure = button.closest('.optional-fields');
        if (formDisclosure) formDisclosure.open = true;
        pulseConfirmation(button);
      }
    });
    document.querySelectorAll('button[data-copy-link]').forEach((button) => {
      const status = document.getElementById(button.getAttribute('aria-describedby'));
      button.addEventListener('click', async () => {
        if (button.hasAttribute('aria-busy')) return;
        const input = document.getElementById(button.dataset.copyInput);
        button.classList.remove('is-confirmed');
        button.classList.add('is-submitting');
        button.setAttribute('aria-busy', 'true');
        button.setAttribute('aria-disabled', 'true');
        status.textContent = '';
        const copied = await copyLink(input?.value || button.dataset.copyLink);
        button.classList.remove('is-submitting');
        button.removeAttribute('aria-busy');
        button.removeAttribute('aria-disabled');
        status.textContent = copied
          ? t('Link copied.', 'Lien copié.')
          : t('Could not copy the link. Please copy it manually.', 'Impossible de copier le lien. Copiez-le manuellement.');
        if (copied) pulseConfirmation(button);
      });
    });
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
      button.classList.remove('is-confirmed');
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

    document.querySelectorAll('form[data-background-post]').forEach((form) => {
      if (!document.hidden) submitBackgroundForm(form);
      else document.addEventListener('visibilitychange', function submitWhenVisible() {
        if (document.hidden) return;
        document.removeEventListener('visibilitychange', submitWhenVisible);
        submitBackgroundForm(form);
      });
    });

    const motionSetting = document.getElementById('membership-motion-tilt');
    const motionSettingStatus = document.getElementById('membership-motion-status');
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
          const overlay = document.createElement('dialog');
          overlay.className = 'qr-zoom';
          overlay.setAttribute('aria-label', t('Member QR code', 'QR code du membre'));
          const big = document.createElement('img');
          big.src = qrImage.src;
          big.alt = qrImage.alt;
          const close = document.createElement('button');
          close.type = 'button';
          close.className = 'button button-light';
          close.textContent = t('Close', 'Fermer');
          close.addEventListener('click', () => overlay.close());
          overlay.addEventListener('click', (event) => {
            if (event.target === overlay) overlay.close();
          });
          overlay.addEventListener('close', () => {
            overlay.remove();
            frame.focus();
          });
          overlay.append(big, close);
          document.body.appendChild(overlay);
          overlay.showModal();
        });
      }
    }

    /* Forget the stored pass when signing out. */
    document.addEventListener('submit', (event) => {
      if (event.defaultPrevented) return;
      const form = event.target;
      if (form && form.getAttribute && /\/logout\/?$/.test(form.getAttribute('action') || '')) {
        try { localStorage.removeItem('orionex-pass'); } catch (e) {}
        if (navigator.serviceWorker && navigator.serviceWorker.controller) navigator.serviceWorker.controller.postMessage('clear-pass');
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
      themeBtn.replaceChildren(...Array.from(themeToggle.childNodes, (node) => node.cloneNode(true)));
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

    /* Apply the member's saved tilt preference to the membership card. */
    const memberCard = document.querySelector('.membership-card');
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

        window.addEventListener('deviceorientation', onOrientation, { passive: true });

        document.addEventListener('visibilitychange', () => {
          if (document.hidden) {
            neutralBeta = null;
            neutralGamma = null;
            resetTilt();
          }
        });
      }
    }

  });
})();
