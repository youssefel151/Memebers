(() => {
  let dashboardRevealed = false;
  document.addEventListener('workspace:mount', ({ detail: { root, signal, mode } }) => {
    const page = root.querySelector('.mission-page');
    if (!page) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (!dashboardRevealed && mode !== 'refresh' && 'IntersectionObserver' in window && !reducedMotion.matches) {
      dashboardRevealed = true;
      const observer = new IntersectionObserver((entries) => {
        entries.forEach(({ isIntersecting, target }) => {
          if (!isIntersecting) return;
          observer.unobserve(target);
          if (reducedMotion.matches) return;
          target.classList.add('mc-enter');
        });
      });
      signal.addEventListener('abort', () => observer.disconnect(), { once: true });
      page.querySelectorAll('[data-mc-reveal]').forEach((section) => observer.observe(section));
    }

    const countdown = page.querySelector('[data-mc-deadline]');
    if (!countdown) return;
    const deadline = Date.parse(countdown.dataset.mcDeadline);
    if (!Number.isFinite(deadline)) return;

    const grid = countdown.querySelector('.mc-countdown-grid');
    const ended = countdown.querySelector('.mc-countdown-ended');
    const digits = Array.from(countdown.querySelectorAll('[data-mc-unit]'), (unit) => unit.firstChild);
    let nextTick;

    function updateCountdown() {
      window.clearTimeout(nextTick);
      const remaining = Math.max(0, deadline - Date.now());
      grid.hidden = remaining === 0;
      ended.hidden = remaining > 0;
      if (!remaining) return;

      const seconds = Math.ceil(remaining / 1000);
      const parts = [
        Math.floor(seconds / 86400),
        Math.floor(seconds / 3600) % 24,
        Math.floor(seconds / 60) % 60,
        seconds % 60,
      ];
      parts.forEach((part, index) => {
        const value = String(part).padStart(2, '0');
        if (digits[index].nodeValue !== value) digits[index].nodeValue = value;
      });

      if (!document.hidden) nextTick = window.setTimeout(updateCountdown, remaining % 1000 || 1000);
    }

    updateCountdown();
    countdown.hidden = false;
    document.addEventListener('visibilitychange', updateCountdown, { signal });
    window.addEventListener('pageshow', updateCountdown, { signal });
    signal.addEventListener('abort', () => window.clearTimeout(nextTick), { once: true });
  });
})();
