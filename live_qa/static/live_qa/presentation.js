(() => {
  const indicator = document.querySelector("[data-availability]");
  const statusText = indicator.querySelector("[data-status-text]");
  const INTERVAL = 5000;
  let timer;
  let checking = false;
  let unavailable = false;
  let failures = 0;

  function showAvailability(state) {
    const label = indicator.getAttribute(`data-label-${state}`);
    if (!label || indicator.dataset.availability === state) return;
    indicator.dataset.availability = state;
    statusText.textContent = label;
  }

  async function refreshAvailability() {
    if (document.hidden || checking || unavailable || !navigator.onLine) return;
    checking = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), INTERVAL);
    let retryDelay = 0;
    try {
      const response = await fetch(window.location.pathname, {
        headers: { Accept: "application/json" },
        cache: "no-store",
        mode: "same-origin",
        signal: controller.signal,
      });
      if (!response.ok) {
        if ([401, 403, 404].includes(response.status)) {
          unavailable = true;
          document.querySelector(".projection-qr")?.remove();
          document.querySelector("[data-qr-download]")?.remove();
        }
        const retry = response.headers.get("Retry-After");
        if (retry && /^\d+$/.test(retry)) retryDelay = Math.min(3600, Number(retry)) * 1000;
        throw new Error("Availability request failed");
      }
      const data = await response.json();
      showAvailability(data.availability);
      failures = 0;
    } catch {
      failures += 1;
      showAvailability("unavailable");
    } finally {
      clearTimeout(timeout);
      checking = false;
      if (!document.hidden && !unavailable && navigator.onLine) {
        timer = setTimeout(refreshAvailability, Math.max(retryDelay, INTERVAL * 2 ** Math.min(failures, 3)));
      }
    }
  }

  function refreshWhenVisible() {
    clearTimeout(timer);
    if (!document.hidden) refreshAvailability();
  }

  timer = setTimeout(refreshAvailability, INTERVAL);
  document.addEventListener("visibilitychange", refreshWhenVisible);
  window.addEventListener("online", refreshWhenVisible);
  window.addEventListener("offline", () => {
    clearTimeout(timer);
    showAvailability("unavailable");
  });

  const root = document.documentElement;
  const enter = root.requestFullscreen || root.webkitRequestFullscreen;
  const exit = document.exitFullscreen || document.webkitExitFullscreen;
  const button = document.querySelector("[data-fullscreen]");
  if (!enter || !exit || (document.fullscreenEnabled === false && !document.webkitFullscreenEnabled)) return;
  const buttonText = button.querySelector("[data-fullscreen-text]");
  const feedback = document.querySelector("[data-fullscreen-status]");
  const isFullscreen = () => Boolean(document.fullscreenElement || document.webkitFullscreenElement);

  function updateButton() {
    const active = isFullscreen();
    button.setAttribute("aria-pressed", String(active));
    buttonText.textContent = active ? button.dataset.exit : button.dataset.enter;
  }

  button.hidden = false;
  button.addEventListener("click", async () => {
    feedback.textContent = "";
    try {
      if (isFullscreen()) await exit.call(document);
      else await enter.call(root);
    } catch {
      feedback.textContent = "Le mode plein écran est indisponible sur cet appareil.";
    }
    updateButton();
  });
  document.addEventListener("fullscreenchange", updateButton);
  document.addEventListener("webkitfullscreenchange", updateButton);
})();
