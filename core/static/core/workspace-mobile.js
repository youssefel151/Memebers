(() => {
  const viewport = window.visualViewport;
  if (!viewport) return;

  const mobile = matchMedia('(max-width: 760px)');
  const body = document.body;
  const editable = 'textarea, input:not([type="button"], [type="checkbox"], [type="file"], [type="radio"], [type="range"], [type="submit"], [readonly]), [contenteditable="true"]';
  let frame;
  let lastField;
  let lastHeight;

  function layout() {
    const field = document.activeElement;
    const bottom = Math.max(0, innerHeight - viewport.height - viewport.offsetTop);
    const keyboard = mobile.matches && viewport.scale < 1.05 && bottom > 100 && field?.matches(editable);
    body.toggleAttribute('data-workspace-keyboard', keyboard);
    if (!keyboard) {
      for (const name of ['--workspace-keyboard-top', '--workspace-keyboard-bottom', '--workspace-visible-height']) {
        body.style.removeProperty(name);
      }
      lastField = undefined;
      return;
    }
    body.style.setProperty('--workspace-keyboard-top', `${viewport.offsetTop}px`);
    body.style.setProperty('--workspace-keyboard-bottom', `${bottom}px`);
    body.style.setProperty('--workspace-visible-height', `${viewport.height}px`);
    if (lastField === field && lastHeight === viewport.height) return;
    lastField = field;
    lastHeight = viewport.height;
    const box = field.getBoundingClientRect();
    const visibleBottom = viewport.offsetTop + viewport.height - 12;
    const composerButton = field.closest('.conversation-composer')?.querySelector('[type="submit"]');
    const buttonBottom = composerButton?.getBoundingClientRect().bottom;
    if (buttonBottom > visibleBottom && buttonBottom - box.top < viewport.height - 72) {
      composerButton.scrollIntoView({ block: 'nearest' });
    } else if (box.bottom > visibleBottom || box.top < viewport.offsetTop) {
      field.scrollIntoView({ block: 'center' });
    }
  }

  function schedule() {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(layout);
  }

  viewport.addEventListener('resize', schedule);
  viewport.addEventListener('scroll', schedule);
  mobile.addEventListener('change', schedule);
  document.addEventListener('focusin', schedule);
  document.addEventListener('focusout', schedule);
  document.addEventListener('workspace:mount', schedule);
})();
