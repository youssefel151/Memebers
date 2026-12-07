(() => {
  const copies = JSON.parse(document.getElementById("attendee-copy").textContent);
  const app = document.querySelector("[data-live-app]");
  const ask = app.querySelector("[data-ask]");
  const feed = app.querySelector("[data-feed]");
  const views = { ask, feed };
  const tabs = [...document.querySelectorAll(".live-nav [data-view-link]")];
  const urls = Object.fromEntries(tabs.map(link => [link.dataset.viewLink, link.pathname]));
  const scrollPositions = { ask: 0, feed: 0 };
  const receiptKey = `orionex-live:${app.dataset.receiptUrl}`;
  const notification = document.querySelector("[data-notification]");
  const notificationTitle = notification.querySelector("[data-notification-title]");
  const notificationDetail = notification.querySelector("[data-notification-detail]");
  const notificationCheck = notification.querySelector("[data-notification-check]");
  const notificationAnnouncer = document.querySelector("[data-notification-announcer]");
  const confirmation = ask.querySelector("[data-success]");
  const legacyConfirmation = confirmation.hasAttribute("data-confirmation");
  let lastReceiptState;
  let trackReceipt = legacyConfirmation;
  try {
    const saved = sessionStorage.getItem(receiptKey);
    trackReceipt ||= saved === "1" || Boolean(copies.en[`author_${saved}`]);
    if (!legacyConfirmation && copies.en[`author_${saved}`]) lastReceiptState = saved;
  } catch {}
  let view = app.dataset.view;
  let browserReady = view === "ask";
  let language = document.documentElement.lang;
  let copy = copies[language];
  let availability = ask.querySelector("[data-availability]").dataset.availability;
  let connectionState = "connecting";
  let publicFeedVisible = app.dataset.visibility === "true";
  let successTimer;
  let viewAnimation;
  let notificationTimer;
  let currentNotice;

  function setAvailability(root, state) {
    const indicator = root.querySelector("[data-availability]");
    indicator.dataset.availability = state;
    setText(indicator.querySelector("[data-availability-text]"), copy[state]);
    const note = root.querySelector("[data-state-note]");
    note.hidden = state === "open";
    setText(note, copy[`${state}_hint`] || "");
  }

  function createPoller(url, {
    update, unavailable, connection = () => {}, enabled, initialTag = "", interval = 5000, credentials = "omit",
  }) {
    let timer;
    let activeRequest;
    let etag = initialTag;
    let failures = 0;
    let revisit = false;

    function schedule(delay) {
      clearTimeout(timer);
      if (enabled() && !document.hidden && navigator.onLine) timer = setTimeout(poll, delay);
    }

    async function poll() {
      if (!enabled() || document.hidden || !navigator.onLine || activeRequest) return;
      const controller = new AbortController();
      activeRequest = controller;
      const timeout = setTimeout(() => controller.abort(), 7000);
      let delay = interval * (0.9 + Math.random() * 0.2);
      try {
        const response = await fetch(url, {
          headers: etag ? { "If-None-Match": etag } : {},
          cache: "no-store", credentials, signal: controller.signal,
        });
        if (!enabled() || controller.signal.aborted) return;
        if (response.status === 404 || response.status === 410) {
          etag = "";
          unavailable();
        }
        if (response.status !== 304 && !response.ok) {
          const retryAfter = response.headers.get("Retry-After");
          if (retryAfter && /^\d+$/.test(retryAfter)) delay = Math.max(delay, Number(retryAfter) * 1000);
          throw new Error("Feed request failed");
        }
        if (response.status !== 304) {
          const data = await response.json();
          if (!enabled() || controller.signal.aborted) return;
          update(data);
          etag = response.headers.get("ETag") || "";
        }
        failures = 0;
        connection("connected");
      } catch {
        if (enabled() && !document.hidden && navigator.onLine && !revisit) {
          failures += 1;
          connection("reconnecting");
          delay = Math.max(delay, Math.min(30000, interval * 2 ** Math.min(3, failures)));
        }
      } finally {
        clearTimeout(timeout);
        activeRequest = null;
        schedule(revisit ? 0 : delay);
        revisit = false;
      }
    }

    function refresh() {
      if (activeRequest) {
        revisit = true;
        activeRequest.abort();
      } else {
        schedule(0);
      }
    }

    function suspend() {
      clearTimeout(timer);
      activeRequest?.abort();
    }

    document.addEventListener("visibilitychange", () => {
      if (document.hidden) suspend();
      else if (enabled()) refresh();
    });
    window.addEventListener("online", () => {
      if (enabled()) {
        connection("reconnecting");
        refresh();
      }
    });
    window.addEventListener("offline", () => {
      suspend();
      if (enabled()) connection("offline");
    });
    window.addEventListener("pagehide", suspend);
    window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
    return { refresh, suspend };
  }

  const form = ask.querySelector("[data-question-form]");
  const field = form.elements.content;
  const button = form.querySelector("[data-submit]");
  const label = form.querySelector("[data-submit-label]");
  const feedback = form.querySelector("[data-submission-status]");
  const errors = form.querySelector("[data-question-errors]");
  const counter = form.querySelector("[data-character-counter]");
  const limit = Number(form.dataset.limit);
  const formPanel = ask.querySelector("[data-form-panel]");
  let submitting = false;
  let submissionError = "";
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  form.noValidate = true;

  function updateCounter() {
    const length = Array.from(field.value).length;
    setText(counter, `${numberFormat.format(length)} / ${numberFormat.format(limit)}`);
    counter.classList.toggle("live-counter-limit", length > limit);
    return length > limit ? "too_long" : (!field.value.trim() ? "question_needed" : "");
  }

  function showError(code) {
    submissionError = code;
    setText(errors, copy[code] || "");
    field.setAttribute("aria-invalid", String(["too_long", "question_needed"].includes(code)));
  }

  function setSubmitting(value) {
    submitting = value;
    button.disabled = value;
    field.readOnly = value;
    form.setAttribute("aria-busy", String(value));
    setText(label, copy[value ? "sending" : "submit"]);
    setText(feedback, value ? copy.sending : "");
  }

  function updateAvailability(state) {
    availability = state;
    for (const panel of Object.values(views)) setAvailability(panel, state);
    form.hidden = state !== "open";
  }

  function renderNotification() {
    if (!currentNotice) return;
    const title = copy[currentNotice.title];
    const detail = copy[`author_${currentNotice.state}`] || "";
    setText(notificationTitle, title);
    setText(notificationDetail, detail);
    setText(notificationAnnouncer, detail ? `${title} ${detail}` : title);
  }

  function notify(title, state) {
    clearTimeout(notificationTimer);
    currentNotice = { title, state };
    notificationCheck.hidden = title !== "received";
    renderNotification();
    notification.setAttribute("data-visible", "");
    notificationTimer = setTimeout(() => {
      currentNotice = null;
      notification.removeAttribute("data-visible");
      setText(notificationAnnouncer, "");
    }, 5000);
  }

  function rememberReceipt(state) {
    lastReceiptState = state;
    try { sessionStorage.setItem(receiptKey, state); } catch {}
  }

  function updateReceipt(state) {
    if (!copies.en[`author_${state}`] || lastReceiptState === state) return;
    const previous = lastReceiptState;
    rememberReceipt(state);
    if (previous) notify("your_status", state);
    else if (currentNotice?.title === "received") {
      currentNotice.state = state;
      renderNotification();
    }
  }

  function dismissConfirmation() {
    clearTimeout(successTimer);
    confirmation.hidden = true;
    formPanel.hidden = false;
  }

  function confirmSubmission(state) {
    trackReceipt = true;
    rememberReceipt(state);
    if (view === "feed") feedPoller.refresh();
    else switchView("feed", "push");
    notify("received", state);
    receiptPoller.refresh();
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submitting) return;
    const invalid = updateCounter();
    if (invalid || !navigator.onLine) {
      showError(invalid || "send_offline");
      field.focus();
      return;
    }
    ask.querySelectorAll("[data-fallback-error]").forEach(node => { node.hidden = true; });
    showError("");
    const body = new URLSearchParams(new FormData(form));
    setSubmitting(true);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    try {
      if (!browserReady) {
        const setup = await fetch(form.action, {
          headers: { Accept: "application/json" }, signal: controller.signal, cache: "no-store",
        });
        if (!setup.ok) throw new Error("Could not prepare submission");
        browserReady = true;
      }
      const response = await fetch(form.action, {
        method: "POST", headers: { Accept: "application/json" }, body, signal: controller.signal,
      });
      const result = await response.json();
      if (result.submission_token) form.elements.submission_token.value = result.submission_token;
      if (response.ok && typeof result.state === "string" && copy[`author_${result.state}`]) {
        field.value = "";
        updateCounter();
        confirmSubmission(result.state);
      } else {
        showError(copy[result.code] ? result.code : "send_failed");
        if (result.availability) updateAvailability(result.availability);
      }
    } catch {
      showError(navigator.onLine ? "send_failed" : "send_offline");
    } finally {
      clearTimeout(timeout);
      setSubmitting(false);
    }
  });
  field.addEventListener("input", () => {
    updateCounter();
    if (submissionError) showError("");
  });

  const list = feed.querySelector("[data-questions]");
  const template = feed.querySelector("[data-card-template]");
  const empty = feed.querySelector("[data-empty]");
  const emptyTitle = empty.querySelector("[data-empty-title]");
  const emptyHint = empty.querySelector("[data-empty-hint]");
  const skeleton = feed.querySelector("[data-skeleton]");
  const feedError = feed.querySelector("[data-feed-error]");
  const newButton = feed.querySelector("[data-show-new]");
  const newCount = feed.querySelector("[data-new-count]");
  const announcement = feed.querySelector("[data-new-announcement]");
  let dateFormat;
  let numberFormat;
  const cards = new Map(Array.from(list.children, node => [node.dataset.questionId, node]));
  const counters = new Map(Array.from(feed.querySelectorAll("[data-count]"), node => [node.dataset.count, node]));
  let latestSnapshot;
  let waiting = 0;
  let feedUnavailable = false;
  let feedReady = skeleton.hidden;

  function setText(node, text) {
    if (node.textContent !== text) node.textContent = text;
  }

  function setConnection(state) {
    connectionState = state;
    const failed = state === "offline" || state === "reconnecting";
    for (const pill of app.querySelectorAll("[data-connection]")) {
      pill.dataset.connection = state;
      if (pill.hasAttribute("data-connection-errors-only")) pill.hidden = !failed || !feedReady;
      setText(pill.querySelector("[data-connection-text]"), copy[state]);
    }
    feedError.hidden = feedReady || !failed;
    skeleton.hidden = feedReady || failed;
    setText(feedError, copy[state === "offline" ? "feed_offline" : "feed_retry"]);
  }

  function localizeCard(card) {
    const state = card.dataset.answer;
    setText(card.querySelector("[data-answer-text]"), copy[state === "answered" ? "answered_status" : state]);
    const time = card.querySelector("time");
    setText(time, dateFormat.format(new Date(time.dateTime)));
  }

  function updateCard(card, question) {
    if (card.dataset.questionId !== question.id) card.dataset.questionId = question.id;
    setText(card.querySelector("[data-question-content]"), question.content);
    const time = card.querySelector("time");
    if (card.dataset.answer !== question.answer_status || time.dateTime !== question.submitted_at) {
      card.dataset.answer = question.answer_status;
      time.dateTime = question.submitted_at;
      localizeCard(card);
    }
  }

  function showWaiting(count) {
    waiting = count;
    setText(newCount, numberFormat.format(count));
    setText(announcement, count === 0 ? "" : (
      count === 1 ? copy.new_one : copy.new_many.replace("{count}", numberFormat.format(count))
    ));
    newButton.hidden = count === 0;
  }

  function renderSnapshot(snapshot, reveal = false) {
    latestSnapshot = snapshot;
    feedUnavailable = false;
    feedReady = true;
    const questions = new Map(snapshot.questions.map(question => [question.id, question]));
    for (const [id, card] of cards) {
      if (!questions.has(id)) {
        card.remove();
        cards.delete(id);
      }
    }
    const deferNew = !reveal && cards.size > 0 && (window.scrollY > 96 || list.contains(document.activeElement));
    let position = list.firstElementChild;
    let deferred = 0;
    let entrance = 0;
    for (const question of questions.values()) {
      let card = cards.get(question.id);
      if (!card) {
        if (deferNew) {
          deferred += 1;
          continue;
        }
        card = template.content.firstElementChild.cloneNode(true);
        card.classList.add("live-question-enter");
        card.dataset.entrance = String(Math.min(entrance++, 4));
        cards.set(question.id, card);
      }
      updateCard(card, question);
      if (card !== position) list.insertBefore(card, position);
      position = card.nextElementSibling;
    }
    showWaiting(deferred);
    skeleton.hidden = true;
    empty.hidden = cards.size > 0;
    publicFeedVisible = snapshot.session.public_questions_visible;
    setText(emptyTitle, publicFeedVisible ? copy.empty : copy.hidden);
    emptyHint.hidden = !publicFeedVisible;
    for (const [key, counter] of counters) {
      const value = numberFormat.format(snapshot.counts[key]);
      if (counter.textContent !== value) {
        counter.getAnimations?.().forEach(animation => animation.cancel());
        counter.textContent = value;
        if (!reducedMotion.matches) {
          counter.animate?.([{ opacity: 0.5 }, { opacity: 1 }], { duration: 230 });
        }
      }
    }
    setText(ask.querySelector("[data-event]"), snapshot.session.event_name);
    setText(ask.querySelector("[data-title]"), snapshot.session.title);
    const description = ask.querySelector("[data-description]");
    setText(description, snapshot.session.description);
    description.hidden = !snapshot.session.description;
    updateAvailability(snapshot.session.availability);
  }

  newButton.addEventListener("click", () => {
    if (latestSnapshot) renderSnapshot(latestSnapshot, true);
  });
  const feedPoller = createPoller(feed.dataset.feedUrl, {
    enabled: () => view === "feed",
    initialTag: feed.dataset.etag,
    update: renderSnapshot,
    unavailable: () => {
      feedUnavailable = true;
      feedReady = true;
      latestSnapshot = null;
      cards.clear();
      list.replaceChildren();
      showWaiting(0);
      skeleton.hidden = true;
      empty.hidden = false;
      setText(emptyTitle, copy.unavailable);
      emptyHint.hidden = true;
      for (const counter of counters.values()) counter.textContent = "–";
      updateAvailability("unavailable");
    },
    connection: setConnection,
  });
  const askPoller = createPoller(ask.dataset.statusUrl, {
    enabled: () => view === "ask",
    update: state => updateAvailability(state.availability),
    unavailable: () => updateAvailability("unavailable"),
    connection: setConnection,
  });
  const receiptPoller = createPoller(app.dataset.receiptUrl, {
    enabled: () => trackReceipt,
    interval: 12000,
    credentials: "same-origin",
    update: result => updateReceipt(result.state),
    unavailable: () => {
      trackReceipt = false;
      lastReceiptState = null;
      try { sessionStorage.removeItem(receiptKey); } catch {}
    },
  });

  function updateTitle() {
    document.title = `${copy[view]} · ORIONEX Live`;
  }

  function setLanguage(next, persist = false) {
    const scrollTop = window.scrollY;
    language = next;
    copy = copies[language];
    document.documentElement.lang = language;
    dateFormat = new Intl.DateTimeFormat(language === "fr" ? "fr-MA" : "en-GB", {
      dateStyle: "medium", timeStyle: "short", timeZone: feed.dataset.timeZone,
    });
    numberFormat = new Intl.NumberFormat(language);
    for (const node of document.querySelectorAll("[data-copy]")) setText(node, copy[node.dataset.copy]);
    for (const node of document.querySelectorAll("[data-copy-label]")) node.setAttribute("aria-label", copy[node.dataset.copyLabel]);
    for (const link of document.querySelectorAll("[data-language-link]")) {
      if (link.dataset.languageLink === language) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
    if (persist) {
      try { localStorage.setItem("orionex-language", language); } catch {}
      const secure = location.protocol === "https:" ? "; Secure" : "";
      document.cookie = `orionex-language=${language}; Path=/; Max-Age=31536000; SameSite=Lax${secure}`;
    }
    field.placeholder = copy.placeholder;
    updateTitle();
    updateCounter();
    if (submissionError) showError(submissionError);
    setSubmitting(submitting);
    setConnection(connectionState);
    updateAvailability(availability);
    renderNotification();
    showWaiting(waiting);
    setText(emptyTitle, feedUnavailable ? copy.unavailable : (publicFeedVisible ? copy.empty : copy.hidden));
    for (const card of cards.values()) localizeCard(card);
    for (const counter of counters.values()) {
      const value = latestSnapshot?.counts[counter.dataset.count];
      if (value !== undefined) setText(counter, numberFormat.format(value));
    }
    if (persist) window.scrollTo(0, scrollTop);
  }

  function switchView(next, historyAction) {
    if (view === next) return;
    const previous = view;
    scrollPositions[previous] = window.scrollY;
    view = next;
    app.dataset.view = next;
    tabs[0].closest("nav").dataset.active = next;
    if (historyAction === "push") history.pushState(null, "", urls[next]);
    if (historyAction === "replace") history.replaceState(null, "", urls[next]);
    viewAnimation?.cancel();
    views[previous].hidden = true;
    views[next].hidden = false;
    if (!reducedMotion.matches) {
      const offset = next === "feed" ? 12 : -12;
      viewAnimation = views[next].animate?.([
        { opacity: .72, transform: `translateX(${offset}px)` }, { opacity: 1, transform: "none" },
      ], { duration: 240, easing: "cubic-bezier(.2,.72,.28,1)" });
    }
    for (const tab of tabs) {
      if (tab.dataset.viewLink === next) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    }
    updateTitle();
    views[next].querySelector("h1").focus({ preventScroll: true });
    window.scrollTo(0, scrollPositions[next]);
    if (next === "feed") {
      if (!confirmation.hidden) dismissConfirmation();
      askPoller.suspend();
      feedPoller.refresh();
    } else {
      feedPoller.suspend();
      askPoller.refresh();
    }
  }

  document.addEventListener("click", event => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const action = event.target.closest("[data-view-link], [data-language-link]");
    if (!action) return;
    event.preventDefault();
    if (action.dataset.viewLink) switchView(action.dataset.viewLink, "push");
    else {
      setLanguage(action.dataset.languageLink, true);
      const url = new URL(location.href);
      url.searchParams.delete("lang");
      history.replaceState(history.state, "", url);
    }
  });
  history.scrollRestoration = "manual";
  window.addEventListener("popstate", () => switchView(location.pathname === urls.ask ? "ask" : "feed"));

  const viewport = window.visualViewport;
  function adjustForKeyboard() {
    const keyboard = document.activeElement === field && viewport && window.innerHeight - viewport.height > 120;
    document.documentElement.classList.toggle("live-keyboard-open", Boolean(keyboard));
  }
  viewport?.addEventListener("resize", adjustForKeyboard);
  field.addEventListener("focus", adjustForKeyboard);
  field.addEventListener("blur", adjustForKeyboard);

  if (!navigator.onLine) connectionState = "offline";
  setLanguage(language, document.documentElement.hasAttribute("data-save-language"));
  if (legacyConfirmation) {
    successTimer = setTimeout(() => {
      switchView("feed", "replace");
      notify("received", lastReceiptState);
    }, reducedMotion.matches ? 300 : 1100);
  }
  if (view === "ask") askPoller.refresh();
  else feedPoller.refresh();
  if (trackReceipt) receiptPoller.refresh();
})();
