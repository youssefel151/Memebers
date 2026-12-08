window.orionexMotion = (() => {
  const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
  const page = document.body;
  let current;
  const sidebar = page.querySelector('.workspace-nav');
  let indicatorFrame;

  function duration(name) {
    return parseFloat(getComputedStyle(page).getPropertyValue(`--workspace-${name}`));
  }

  function moveIndicator() {
    if (!sidebar) return;
    cancelAnimationFrame(indicatorFrame);
    indicatorFrame = requestAnimationFrame(() => {
      const link = sidebar.querySelector('a.active');
      sidebar.toggleAttribute('data-indicator-visible', Boolean(link));
      if (link) {
        sidebar.style.setProperty('--indicator-y', `${link.offsetTop}px`);
        sidebar.style.setProperty('--indicator-height', `${link.offsetHeight}px`);
      }
    });
  }

  function stop() {
    current?.cancel();
    current = undefined;
  }

  function suspend() {
    stop();
    cancelAnimationFrame(indicatorFrame);
  }

  preference.addEventListener('change', () => { if (preference.matches) stop(); });
  document.addEventListener('workspace:language', moveIndicator);
  window.addEventListener('resize', moveIndicator);

  function animate(element, frames, time) {
    if (preference.matches || !element.animate) return;
    return element.animate(frames, {
      duration: duration(time), easing: getComputedStyle(page).getPropertyValue('--workspace-ease').trim(),
    });
  }

  async function replace(root, commit, { animateContent, source, signal }) {
    stop();
    const commitCurrent = () => {
      if (!signal?.aborted) commit();
    };
    if (signal?.aborted || preference.matches || !animateContent) {
      commitCurrent();
      return;
    }

    const key = source?.dataset.workspaceShared;
    const viewport = source?.getBoundingClientRect();
    if (key && source.isConnected && viewport.bottom > 0 && viewport.top < innerHeight &&
        !document.hidden && !page.querySelector('dialog[open]') && document.startViewTransition) {
      page.dataset.workspaceTransition = '';
      source.style.viewTransitionName = 'workspace-shared';
      let target;
      let cleared = false;
      let transition;
      try {
        transition = document.startViewTransition(() => {
          if (signal?.aborted) return;
          source.style.removeProperty('view-transition-name');
          commitCurrent();
          if (signal?.aborted) return;
          target = root.querySelector(`[data-workspace-shared="${CSS.escape(key)}"]`);
          if (target) target.style.viewTransitionName = 'workspace-shared';
        });
      } catch {
        source.style.removeProperty('view-transition-name');
        delete page.dataset.workspaceTransition;
      }
      const effect = {
        cancel() {
          transition.skipTransition();
          clear();
        },
      };
      function clear() {
        if (cleared) return;
        cleared = true;
        source.style.removeProperty('view-transition-name');
        target?.style.removeProperty('view-transition-name');
        if (current === effect) {
          delete page.dataset.workspaceTransition;
          current = undefined;
        }
      }
      if (transition) {
        current = effect;
        transition.finished.then(clear, clear);
        await transition.updateCallbackDone;
        return;
      }
    }

    commitCurrent();
    if (signal?.aborted) return;
    const effect = animate(root, [{ opacity: .86, transform: 'translateY(4px)' }, { opacity: 1, transform: 'none' }], 'navigation');
    if (effect) {
      current = effect;
      effect.finished.then(() => { if (current === effect) current = undefined; }, () => {});
    }
  }

  function openDialog(dialog, signal, source) {
    let closing = false;
    let animation;
    let returnValue;
    dialog.showModal();
    // Use the trigger's actual position to anchor the modal's small entrance.
    const trigger = source?.getBoundingClientRect();
    if (trigger && !preference.matches) {
      const bounds = dialog.getBoundingClientRect();
      const x = Math.max(-30, Math.min(30, trigger.x + trigger.width / 2 - bounds.x - bounds.width / 2));
      const y = Math.max(-30, Math.min(30, trigger.y + trigger.height / 2 - bounds.y - bounds.height / 2));
      animation = animate(dialog, [
        { opacity: .55, transform: `translate(${x}px, ${y}px) scale(.97)` }, { opacity: 1, transform: 'none' },
      ], 'modal');
    }
    function dismiss(value = '') {
      if (closing || !dialog.open) return false;
      closing = true;
      returnValue = value;
      animation?.cancel();
      dialog.dataset.workspaceClosing = '';
      const effect = animate(dialog, [{ opacity: 1 }, { opacity: 0, transform: 'translateY(4px) scale(.98)' }], 'modal');
      animation = effect;
      if (effect) effect.finished.then(() => dialog.close(value), () => {});
      else dialog.close(value);
      return true;
    }
    const abort = () => {
      animation?.cancel();
      if (dialog.open) dialog.close();
      dialog.remove();
    };
    const reduced = () => {
      if (!preference.matches) return;
      animation?.cancel();
      if (closing && dialog.open) dialog.close(returnValue);
    };
    preference.addEventListener('change', reduced);
    signal?.addEventListener('abort', abort, { once: true });
    dialog.addEventListener('close', () => {
      signal?.removeEventListener('abort', abort);
      preference.removeEventListener('change', reduced);
    }, { once: true });
    dialog.addEventListener('cancel', (event) => { event.preventDefault(); dismiss(); });
    return dismiss;
  }

  function confirm(message, fallback, signal, source) {
    const dialog = document.createElement('dialog');
    if (!dialog.showModal) return Promise.resolve(window.confirm(fallback));
    dialog.className = 'workspace-confirm card';
    dialog.setAttribute('aria-label', 'Confirm action');
    const content = document.createElement('p');
    content.textContent = message;
    const controls = document.createElement('div');
    controls.className = 'toolbar';
    const cancel = document.createElement('button');
    cancel.className = 'button button-outline';
    cancel.textContent = 'Cancel';
    cancel.autofocus = true;
    const accept = document.createElement('button');
    accept.className = 'button';
    accept.textContent = 'Confirm';
    controls.append(cancel, accept);
    dialog.append(content, controls);
    page.append(dialog);
    return new Promise((resolve) => {
      dialog.addEventListener('close', () => {
        resolve(!signal?.aborted && dialog.returnValue === 'confirm');
        dialog.remove();
      }, { once: true });
      const dismiss = openDialog(dialog, signal, source);
      cancel.addEventListener('click', () => dismiss());
      accept.addEventListener('click', () => {
        if (dismiss('confirm')) resolve(!signal?.aborted);
      });
    });
  }

  function dismissToast(toast) {
    if (toast.hasAttribute('data-toast-closing')) return;
    toast.dataset.toastClosing = '';
    toast.inert = true;
    const effect = animate(toast, [{ opacity: 1 }, { opacity: 0, transform: 'translateY(-4px)' }], 'interaction');
    if (effect) effect.finished.then(() => toast.remove(), () => toast.remove());
    else toast.remove();
  }

  return { confirm, dismissToast, moveIndicator, openDialog, replace, stop, suspend };
})();
