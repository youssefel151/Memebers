(() => {
  const copy = JSON.parse(document.getElementById("attendee-copy").textContent);
  const language = document.documentElement.lang;
  if (document.documentElement.hasAttribute("data-save-language")) {
    try { localStorage.setItem("orionex-language", language); } catch {}
  }

  const confirmation = document.querySelector("[data-confirmation]");
  if (confirmation) {
    confirmation.querySelector("[data-redirect-message]").hidden = false;
    let redirectTimer;
    const openFeed = () => window.location.replace(confirmation.dataset.feedUrl);
    function scheduleRedirect() {
      clearTimeout(redirectTimer);
      if (!document.hidden) redirectTimer = setTimeout(openFeed, 3600);
    }
    document.addEventListener("visibilitychange", scheduleRedirect);
    window.addEventListener("pagehide", () => clearTimeout(redirectTimer));
    scheduleRedirect();
    return;
  }

  function setAvailability(root, state) {
    const indicator = root.querySelector("[data-availability]");
    indicator.dataset.availability = state;
    indicator.querySelector("[data-availability-text]").textContent = copy[state];
    const note = root.querySelector("[data-state-note]");
    note.hidden = state === "open";
    note.textContent = copy[`${state}_hint`] || "";
  }

  function createPoller(url, { update, unavailable, connection, initialTag = "" }) {
    let timer;
    let activeRequest;
    let etag = initialTag;
    let failures = 0;
    let revisit = false;
    const interval = 5000;

    function schedule(delay) {
      clearTimeout(timer);
      if (!document.hidden && navigator.onLine) timer = setTimeout(poll, delay);
    }

    async function poll() {
      if (document.hidden || !navigator.onLine || activeRequest) return;
      const controller = new AbortController();
      activeRequest = controller;
      const timeout = setTimeout(() => controller.abort(), 7000);
      let delay = interval * (0.9 + Math.random() * 0.2);
      try {
        const response = await fetch(url, {
          headers: etag ? { "If-None-Match": etag } : {},
          cache: "no-store", credentials: "omit", signal: controller.signal,
        });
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
          update(await response.json());
          etag = response.headers.get("ETag") || "";
        }
        failures = 0;
        connection("connected");
      } catch {
        if (!document.hidden && navigator.onLine && !revisit) {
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
      else refresh();
    });
    window.addEventListener("online", () => {
      connection("reconnecting");
      refresh();
    });
    window.addEventListener("offline", () => {
      suspend();
      connection("offline");
    });
    window.addEventListener("pagehide", suspend);
    window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
    if (!navigator.onLine) connection("offline");
    else refresh();
    return refresh;
  }

  const ask = document.querySelector("[data-ask]");
  if (ask) {
    const form = ask.querySelector("[data-question-form]");
    const field = form.elements.content;
    const button = form.querySelector("[data-submit]");
    const label = form.querySelector("[data-submit-label]");
    const feedback = form.querySelector("[data-submission-status]");
    const counter = form.querySelector("[data-character-counter]");
    const limit = Number(form.dataset.limit);
    let submitting = false;

    function updateCounter() {
      const length = Array.from(field.value).length;
      counter.textContent = `${length} / ${limit}`;
      counter.classList.toggle("live-counter-limit", length > limit);
      const error = length > limit ? copy.too_long : (!field.value.trim() ? copy.question_needed : "");
      field.setCustomValidity(error);
    }

    form.addEventListener("submit", event => {
      if (submitting) {
        event.preventDefault();
        return;
      }
      submitting = true;
      button.disabled = true;
      form.setAttribute("aria-busy", "true");
      label.textContent = copy.sending;
      feedback.textContent = copy.sending;
    });
    window.addEventListener("pageshow", () => {
      submitting = false;
      button.disabled = false;
      form.removeAttribute("aria-busy");
      feedback.textContent = "";
      label.textContent = copy.submit;
      updateCounter();
    });
    field.addEventListener("input", updateCounter);
    updateCounter();

    function updateAvailability(state) {
      setAvailability(ask, state);
      form.hidden = state !== "open";
    }
    createPoller(ask.dataset.statusUrl, {
      update: state => updateAvailability(state.availability),
      unavailable: () => updateAvailability("unavailable"),
      connection: () => {},
    });
    return;
  }

  const feed = document.querySelector("[data-feed]");
  const list = feed.querySelector("[data-questions]");
  const template = feed.querySelector("[data-card-template]");
  const connectionPill = feed.querySelector("[data-connection]");
  const connectionText = connectionPill.querySelector("[data-connection-text]");
  const empty = feed.querySelector("[data-empty]");
  const emptyTitle = empty.querySelector("[data-empty-title]");
  const emptyHint = empty.querySelector("[data-empty-hint]");
  const skeleton = feed.querySelector("[data-skeleton]");
  const newButton = feed.querySelector("[data-show-new]");
  const newCount = feed.querySelector("[data-new-count]");
  const announcement = feed.querySelector("[data-new-announcement]");
  const dateFormat = new Intl.DateTimeFormat(language === "fr" ? "fr-MA" : "en-GB", {
    dateStyle: "medium", timeStyle: "short", timeZone: feed.dataset.timeZone,
  });
  const numberFormat = new Intl.NumberFormat(language);
  const cards = new Map(Array.from(list.children, node => [node.dataset.questionId, node]));
  const answerLabels = { unanswered: copy.unanswered, selected: copy.selected, answered: copy.answered_status };
  const eventName = feed.querySelector("[data-event]");
  const title = feed.querySelector("[data-title]");
  const description = feed.querySelector("[data-description]");
  const counters = new Map(Array.from(feed.querySelectorAll("[data-count]"), node => [node.dataset.count, node]));
  const partial = !skeleton.hidden;
  let latestSnapshot;
  let waiting = 0;

  function setText(node, text) {
    if (node.textContent !== text) node.textContent = text;
  }

  function setConnection(state) {
    connectionPill.dataset.connection = state;
    setText(connectionText, copy[state]);
  }

  function updateCard(card, question) {
    card.dataset.questionId = question.id;
    card.dataset.answer = question.answer_status;
    setText(card.querySelector("[data-answer-text]"), answerLabels[question.answer_status]);
    setText(card.querySelector("[data-question-content]"), question.content);
    const time = card.querySelector("time");
    time.dateTime = question.submitted_at;
    setText(time, dateFormat.format(new Date(question.submitted_at)));
  }

  function showWaiting(count) {
    if (waiting !== count) {
      waiting = count;
      setText(newCount, numberFormat.format(count));
      setText(announcement, count === 0 ? "" : (
        count === 1 ? copy.new_one : copy.new_many.replace("{count}", numberFormat.format(count))
      ));
    }
    newButton.hidden = count === 0;
  }

  function renderSnapshot(snapshot, reveal = false) {
    latestSnapshot = snapshot;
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
    const visible = snapshot.session.public_questions_visible;
    setText(emptyTitle, visible ? copy.empty : copy.hidden);
    emptyHint.hidden = !visible;
    for (const [key, counter] of counters) {
      const value = numberFormat.format(snapshot.counts[key]);
      if (counter.textContent !== value) {
        counter.getAnimations?.().forEach(animation => animation.cancel());
        counter.textContent = value;
        if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
          counter.animate?.([{ opacity: 0.5 }, { opacity: 1 }], { duration: 230 });
        }
      }
    }
    setText(eventName, snapshot.session.event_name);
    setText(title, snapshot.session.title);
    setText(description, snapshot.session.description);
    description.hidden = !snapshot.session.description;
    setAvailability(feed, snapshot.session.availability);
  }

  newButton.addEventListener("click", () => {
    if (latestSnapshot) renderSnapshot(latestSnapshot, true);
  });
  const refresh = createPoller(feed.dataset.feedUrl, {
    initialTag: feed.dataset.etag,
    update: renderSnapshot,
    unavailable: () => {
      latestSnapshot = null;
      cards.clear();
      list.replaceChildren();
      showWaiting(0);
      skeleton.hidden = true;
      empty.hidden = false;
      setText(emptyTitle, copy.unavailable);
      emptyHint.hidden = true;
      for (const counter of counters.values()) counter.textContent = "–";
      setAvailability(feed, "unavailable");
    },
    connection: setConnection,
  });
  if (!partial) {
    for (const time of list.querySelectorAll("time")) setText(time, dateFormat.format(new Date(time.dateTime)));
  }
  feed.querySelector("[data-refresh]").addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    refresh();
  });
})();
