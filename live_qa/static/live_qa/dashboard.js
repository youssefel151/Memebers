(() => {
  const root = document.querySelector("[data-qa-workspace]");
  const find = selector => root.querySelector(selector);
  const snapshotElement = document.getElementById("ql-snapshot");
  let snapshot = JSON.parse(snapshotElement.textContent);
  snapshotElement.remove();
  const copies = JSON.parse(document.getElementById("ql-copy").textContent);
  const language = root.dataset.language;
  const text = key => (copies[language] || copies.en)[key];
  const filters = find("[data-filters]");
  const list = find("[data-question-list]");
  const spotlight = find("[data-selected-question]");
  const template = find("[data-question-template]");
  const notice = find("[data-feedback]");
  const arrivals = find("[data-arrivals]");
  const csrf = find("[name=csrfmiddlewaretoken]");
  const modal = find(".ql-dialog");
  const cards = new Map();
  const sessionTransitions = { draft: ["open"], open: ["paused", "closed"], paused: ["open", "closed"], closed: [] };
  const inboxUrl = root.dataset.inbox;
  const dashboardRole = snapshot.role;
  let currentFilters = new URLSearchParams();
  let page = 1;
  let etag = "";
  let poll;
  let timer;
  let noticeTimer;
  let arrivalTimer;
  let lostAccess = false;
  let writing = false;
  let assignmentsKey = "";
  let selectedCard;
  let sessionActionsKey = "";
  let failures = 0;

  function setText(node, value) {
    if (node.textContent !== value) node.textContent = value;
  }

  function setConnection(status) {
    const connection = find("[data-connection]");
    connection.dataset.connection = status;
    setText(connection.querySelector("[data-connection-label]"), text(status));
  }

  function showNotice(key, error = false) {
    clearTimeout(noticeTimer);
    notice.hidden = false;
    notice.dataset.error = String(error);
    setText(notice, text(key));
    if (!error) noticeTimer = setTimeout(() => { notice.hidden = true; }, 4000);
  }

  function actionButton(name, callback, style = "") {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `ql-action ${style}`.trim();
    button.textContent = text(name);
    button.addEventListener("click", callback);
    return button;
  }

  function actionMenu(actions) {
    const menu = document.createElement("details");
    menu.className = "ql-menu";
    const summary = document.createElement("summary");
    summary.className = "ql-action";
    summary.textContent = text("more_actions");
    const items = document.createElement("div");
    items.className = "ql-menu-items";
    items.append(...actions);
    menu.append(summary, items);
    return menu;
  }

  function confirmAction(key) {
    const message = text(`confirm_${key}`);
    if (!message) return Promise.resolve(true);
    if (!modal.showModal) return Promise.resolve(window.confirm(message));
    if (modal.open) return Promise.resolve(false);
    modal.returnValue = "";
    setText(find("[data-confirm-text]"), message);
    return new Promise(resolve => {
      modal.addEventListener("close", () => resolve(modal.returnValue === "confirm"), { once: true });
      modal.showModal();
    });
  }

  function dropAccess() {
    lostAccess = true;
    stopPolling();
    find("[data-private]").replaceChildren();
    find("[data-private]").hidden = true;
    snapshot = null;
    cards.clear();
    selectedCard = null;
    showNotice("access_lost", true);
  }

  function isDenied(response) {
    return [401, 403, 404].includes(response.status);
  }

  async function write(path, fields, button) {
    if (writing || lostAccess) return;
    writing = true;
    stopPolling();
    const controls = new Set([button, ...root.querySelectorAll(
      "[data-question-actions] button, [data-session-start] button, [data-session-actions] button, [data-assignments] button, [data-grant] button",
    )]);
    const disabled = [...controls].filter(control => !control.disabled);
    disabled.forEach(control => { control.disabled = true; });
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(inboxUrl + path, {
        method: "POST",
        headers: { "X-CSRFToken": csrf.value, Accept: "application/json" },
        body: new URLSearchParams(fields),
        signal: controller.signal,
      });
      if (isDenied(response)) {
        // A specific action can be forbidden without cutting off the rest of the workspace.
        showNotice("failure", true);
      } else if (response.status === 409) {
        const problem = await response.json();
        showNotice(problem.code === "selection_conflict" ? "selection_conflict" : "conflict", true);
      } else {
        if (response.ok) {
          const menu = button.closest(".ql-menu");
          if (menu?.open) {
            menu.open = false;
            menu.querySelector("summary").focus();
          }
        }
        showNotice(response.ok ? "saved" : "failure", !response.ok);
      }
    } catch {
      showNotice("failure", true);
    } finally {
      clearTimeout(timeout);
      writing = false;
      disabled.forEach(control => { control.disabled = false; });
      etag = "";
      refresh();
    }
  }

  async function moderate(question, action, button) {
    if (writing || lostAccess || !await confirmAction(action)) return;
    write(`questions/${question.id}/action/`, {
      action,
      expected_moderation_status: question.moderation_status,
      expected_answer_status: question.answer_status,
      expected_revision: question.revision,
    }, button);
  }

  function renderSession(session) {
    setText(find("[data-session-title]"), session.title);
    setText(find("[data-event-name]"), session.event_name);
    find("[data-session-badge]").dataset.state = session.availability;
    setText(find("[data-session-state]"), text(session.availability));
    for (const link of root.querySelectorAll("[data-public-link]")) link.hidden = session.status === "draft";
    if (sessionActionsKey === session.status) return;
    sessionActionsKey = session.status;
    const transitions = dashboardRole === "lead" ? sessionTransitions[session.status] : [];
    const start = find("[data-session-start]");
    const controls = find("[data-session-actions]");
    const canStart = transitions.includes("open");
    start.replaceChildren();
    controls?.replaceChildren();
    start.hidden = !canStart;
    find("[data-projection]").classList.toggle("ql-primary", !canStart);
    if (controls) controls.hidden = !transitions.some(state => state !== "open");
    for (const state of transitions) {
      const key = session.status === "paused" && state === "open" ? "resume" : `set_${state}`;
      const button = actionButton(key, async event => {
        const trigger = event.currentTarget;
        if (writing || lostAccess || !await confirmAction(key)) return;
        write("status/", { expected_status: session.status, status: state }, trigger);
      }, state === "open" ? "ql-primary" : "");
      (state === "open" ? start : controls).append(button);
    }
  }

  function updateQuestion(card, question, focus = false) {
    if (card.dataset.revision === String(question.revision)) return;
    card.dataset.revision = question.revision;
    card.dataset.questionId = question.id;
    const visibleState = question.moderation_status === "published" && question.answer_status !== "unanswered"
      ? question.answer_status : question.moderation_status;
    card.dataset.state = visibleState;
    setText(card.querySelector("[data-question-state]"), text(visibleState));
    setText(card.querySelector("[data-question-text]"), question.content);
    const time = card.querySelector("time");
    time.dateTime = question.submitted_at;
    setText(time, new Intl.DateTimeFormat(language, {
      dateStyle: "medium", timeStyle: "short", timeZone: root.dataset.zone,
    }).format(new Date(question.submitted_at)));
    const actions = focus ? question.actions.filter(action => action === "answer" || action === "unselect") : question.actions;
    const main = [];
    const more = [];
    for (const action of actions) {
      const secondary = action === "archive" || action === "reject";
      const button = actionButton(action, event => moderate(question, action, event.currentTarget),
        !secondary && action !== "unselect" ? "ql-primary" : "");
      (secondary ? more : main).push(button);
    }
    if (more.length && main.length) main.push(actionMenu(more));
    else main.push(...more);
    card.querySelector("[data-question-actions]").replaceChildren(...main);
  }

  function createCard(question, focus = false) {
    const card = template.content.firstElementChild.cloneNode(true);
    updateQuestion(card, question, focus);
    return card;
  }

  function renderQuestions(data, previous) {
    const ids = new Set(data.questions.map(question => question.id));
    for (const [id, card] of cards) {
      if (!ids.has(id)) {
        card.remove();
        cards.delete(id);
      }
    }
    const newTotal = previous ? data.counts.total - previous.counts.total : 0;
    let position = list.firstElementChild;
    for (const question of data.questions) {
      let card = cards.get(question.id);
      if (!card) {
        card = createCard(question);
        if (newTotal > 0 && (!previous.latest_received || question.submitted_at >= previous.latest_received)) {
          card.classList.add("ql-new-question");
        }
        cards.set(question.id, card);
      } else {
        updateQuestion(card, question);
      }
      if (card !== position) list.insertBefore(card, position);
      position = card.nextElementSibling;
    }
    const empty = find("[data-empty]");
    empty.hidden = cards.size !== 0;
    setText(empty, text(data.counts.total ? "empty" : "no_questions"));
    if (newTotal > 0) {
      setText(arrivals, newTotal === 1 ? text("new_one") : text("new_many").replace("{count}", newTotal));
      clearTimeout(arrivalTimer);
      arrivalTimer = setTimeout(() => { setText(arrivals, ""); }, 7000);
    }
    const active = data.selected_question;
    find("[data-spotlight]").hidden = !active;
    if (!active) {
      spotlight.replaceChildren();
      selectedCard = null;
    } else if (!selectedCard || selectedCard.dataset.questionId !== active.id) {
      selectedCard = createCard(active, true);
      spotlight.replaceChildren(selectedCard);
    } else {
      updateQuestion(selectedCard, active, true);
    }
  }

  function renderAssignments(data) {
    const assignmentList = find("[data-assignments]");
    if (!assignmentList) return;
    const key = JSON.stringify(data.assignments);
    if (key === assignmentsKey) return;
    assignmentsKey = key;
    find("[data-none-assigned]").hidden = data.assignments.length > 0;
    assignmentList.replaceChildren(...data.assignments.map(assignment => {
      const item = document.createElement("li");
      const name = document.createElement("strong");
      const role = document.createElement("span");
      name.setAttribute("translate", "no");
      name.textContent = assignment.name;
      role.textContent = text(assignment.role);
      item.append(name, role);
      if (assignment.role !== "lead" || find("[data-grant] option[value=lead]")) {
        item.append(actionButton("revoke", async event => {
          const button = event.currentTarget;
          if (writing || lostAccess || !await confirmAction("revoke")) return;
          write("assignments/", { member_id: assignment.member_id, role: "revoke" }, button);
        }));
      }
      return item;
    }));
  }

  function render(data, previous) {
    renderSession(data.session);
    for (const counter of root.querySelectorAll("[data-counter]")) {
      const value = new Intl.NumberFormat(language).format(data.counts[counter.dataset.counter]);
      if (counter.textContent !== value) {
        counter.textContent = value;
        if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
          counter.getAnimations?.().forEach(animation => animation.cancel());
          counter.animate?.([{ opacity: .55 }, { opacity: 1 }], { duration: 260 });
        }
      }
    }
    renderQuestions(data, previous);
    renderAssignments(data);
    page = data.page;
    find("[data-pagination]").hidden = data.pages < 2;
    setText(find("[data-page-label]"), text("page").replace("{page}", data.page).replace("{pages}", data.pages));
    find('[data-page-step="-1"]').disabled = data.page <= 1;
    find('[data-page-step="1"]').disabled = data.page >= data.pages;
  }

  function stopPolling() {
    clearTimeout(timer);
    poll?.abort();
    poll = null;
  }

  function schedule(delay) {
    clearTimeout(timer);
    if (!lostAccess && !writing && !document.hidden && navigator.onLine) timer = setTimeout(fetchInbox, delay);
  }

  async function fetchInbox() {
    const controller = new AbortController();
    poll = controller;
    const timeout = setTimeout(() => controller.abort(), 7000);
    const params = new URLSearchParams(currentFilters);
    params.set("page", page);
    const headers = etag ? { "If-None-Match": etag } : {};
    let retryDelay = 0;
    if (params.has("q")) {
      headers["X-Orionex-Inbox-Search"] = encodeURIComponent(params.get("q"));
      params.delete("q");
    }
    try {
      const response = await fetch(`${inboxUrl}?${params}`, {
        cache: "no-store", signal: controller.signal,
        headers,
      });
      if (poll !== controller) return;
      if (isDenied(response)) {
        dropAccess();
        return;
      }
      if (response.status !== 304) {
        if (!response.ok) {
          const retry = response.headers.get("Retry-After");
          if (retry && /^\d+$/.test(retry)) retryDelay = Math.min(3600, Number(retry)) * 1000;
          throw new Error("Inbox request failed");
        }
        const data = await response.json();
        if (poll !== controller) return;
        if (data.role !== dashboardRole) {
          stopPolling();
          window.location.reload();
          return;
        }
        if (data.csrf_token) csrf.value = data.csrf_token;
        render(data, snapshot);
        snapshot = data;
        etag = response.headers.get("ETag") || "";
      }
      failures = 0;
      setConnection("live");
    } catch {
      if (poll !== controller) return;
      failures += 1;
      setConnection(navigator.onLine ? "reconnecting" : "offline");
    } finally {
      clearTimeout(timeout);
      if (poll === controller) {
        poll = null;
        schedule(Math.max(retryDelay, Math.min(20000, 3200 * 2 ** Math.min(failures, 3))));
      }
    }
  }

  function refresh() {
    stopPolling();
    schedule(0);
  }

  filters.addEventListener("submit", event => {
    event.preventDefault();
    currentFilters = new URLSearchParams(new FormData(filters));
    page = 1;
    etag = "";
    refresh();
  });
  for (const button of root.querySelectorAll("[data-page-step]")) {
    button.addEventListener("click", () => {
      page = snapshot.page + Number(button.dataset.pageStep);
      etag = "";
      refresh();
    });
  }
  find("[data-refresh]").addEventListener("click", refresh);
  document.addEventListener("click", event => {
    for (const menu of root.querySelectorAll(".ql-menu[open]")) {
      if (!menu.contains(event.target)) menu.open = false;
    }
  });
  root.addEventListener("keydown", event => {
    if (event.key !== "Escape" || modal.open) return;
    const menu = event.target.closest(".ql-menu[open]");
    if (menu) {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden) stopPolling(); else refresh(); });
  window.addEventListener("online", refresh);
  window.addEventListener("offline", () => { stopPolling(); if (!lostAccess) setConnection("offline"); });
  window.addEventListener("pagehide", stopPolling);
  window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });

  const memberSearch = find("[data-member-search]");
  if (memberSearch) {
    const grant = find("[data-grant]");
    const feedback = find("[data-member-feedback]");
    memberSearch.addEventListener("submit", async event => {
      event.preventDefault();
      const button = memberSearch.querySelector("button");
      button.disabled = true;
      feedback.hidden = true;
      grant.hidden = true;
      try {
        const query = new URLSearchParams(new FormData(memberSearch));
        const response = await fetch(`${inboxUrl}members/?${query}`, { cache: "no-store" });
        if (!response.ok) throw new Error("Member search failed");
        const { members } = await response.json();
        if (lostAccess) return;
        grant.elements.member_id.replaceChildren(new Option(text("choose_member"), ""), ...members.map(member => {
          const option = new Option(member.name, member.id);
          option.setAttribute("translate", "no");
          return option;
        }));
        grant.hidden = members.length === 0;
        feedback.hidden = members.length !== 0;
        setText(feedback, text("empty_members"));
      } catch {
        feedback.hidden = false;
        setText(feedback, text("failure"));
      } finally {
        button.disabled = false;
      }
    });
    grant.addEventListener("submit", event => {
      event.preventDefault();
      const fields = Object.fromEntries(new FormData(grant));
      write("assignments/", fields, grant.querySelector("button"));
    });
  }

  render(snapshot, null);
  refresh();
})();
