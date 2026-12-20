const HOUR = 3600000;
const DAY = 24 * HOUR;

function pad(value) {
  return String(value).padStart(2, "0");
}

function hourLabel(hour) {
  const h = ((hour % 24) + 24) % 24;
  return `${h % 12 || 12}${h < 12 ? "AM" : "PM"}`;
}

function clockLabel(date, twelveHour) {
  const hour = date.getUTCHours();
  if (!twelveHour) return `${pad(hour)}:00`;
  return `${hour % 12 || 12}:00 ${hour < 12 ? "AM" : "PM"}`;
}

function dateLabel(date) {
  const weekday = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][date.getUTCDay()];
  const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][date.getUTCMonth()];
  return `${weekday} ${month} ${pad(date.getUTCDate())}`;
}

function localDate(utcMs, offset) {
  return new Date(utcMs + offset * HOUR);
}

function isoHour(utcMs) {
  return new Date(utcMs).toISOString().replace(".000", "");
}

function localDescription(utcMs, offset, zone) {
  const start = localDate(utcMs, offset);
  const end = localDate(utcMs + HOUR, offset);
  return `${dateLabel(start)}, ${clockLabel(start, zone !== "UTC")}–${clockLabel(end, zone !== "UTC")} ${zone}`;
}

function utcDescription(utcMs, suffix = true) {
  const start = new Date(utcMs);
  const end = new Date(utcMs + HOUR);
  return `${dateLabel(start)}, ${clockLabel(start, false)}–${clockLabel(end, false)}${suffix ? " UTC" : ""}`;
}

function appendText(parent, tag, text, className) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = text;
  parent.appendChild(element);
  return element;
}

export default function(component) {
  const { data, parentElement, setStateValue } = component;
  const root = parentElement.querySelector(".finder");
  const grid = root.querySelector(".grid");
  const list = root.querySelector(".session-list");
  const headings = root.querySelector(".headings");
  const count = root.querySelector(".count");
  const status = root.querySelector(".status");
  root.querySelector(".schedule-stamp").textContent = data.scheduleText || "";
  const only = root.querySelector(".only");
  const clear = root.querySelector(".clear");
  const copy = root.querySelector(".copy");
  const copyMessage = root.querySelector(".copy-message");
  const fallback = root.querySelector(".copy-fallback");
  const pastKey = root.querySelector(".past-key");
  const booked = data.booked || {};
  const highlighted = new Set(data.highlighted || []);
  const valid = new Set(data.available || []);
  let allSelections = data.selections || {};
  let chosen = new Set((allSelections[data.area] || []).filter(value => valid.has(value)));
  let visible = [];
  let lastPointer = null;
  const mountedAt = performance.now();
  const now = () => data.nowMs + performance.now() - mountedAt;
  const gridScroll = root.querySelector(".grid-scroll");
  const oldScroll = [gridScroll.scrollLeft, gridScroll.scrollTop, list.scrollTop];
  const activeIso = root.getRootNode().activeElement?.dataset?.iso;

  grid.style.setProperty("--row-height", `${data.rowHeight}px`);

  function selectedValues() {
    return [...chosen].sort();
  }

  function saveSelection() {
    allSelections = { ...allSelections, [data.area]: selectedValues() };
    setStateValue("selections", allSelections);
  }

  function toggle(iso) {
    if (!valid.has(iso) || Date.parse(iso) < now()) return;
    if (chosen.has(iso)) chosen.delete(iso);
    else chosen.add(iso);
    fallback.hidden = true;
    copyMessage.textContent = "";
    renderSelection();
    saveSelection();
  }

  function makeCellButton(iso, utcMs) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.iso = iso;
    button.title = localDescription(utcMs, data.offset, data.zone);
    button.setAttribute("aria-label", button.title);
    button.onpointerdown = event => {
      lastPointer = { x: event.clientX, y: event.clientY, moved: false };
    };
    button.onpointermove = event => {
      if (lastPointer && Math.hypot(event.clientX - lastPointer.x, event.clientY - lastPointer.y) > 8) lastPointer.moved = true;
    };
    button.onpointercancel = () => { if (lastPointer) lastPointer.moved = true; };
    button.onclick = event => {
      if (event.detail && lastPointer?.moved) return;
      lastPointer = null;
      toggle(iso);
    };
    return button;
  }

  function cellStatus(utcMs, nowMs) {
    const iso = isoHour(utcMs);
    if (utcMs < data.eventStartMs || utcMs >= data.eventEndMs) return ["outside", "Outside event"];
    if (booked[iso]) {
      const names = booked[iso].join(", ");
      return ["busy", `${localDescription(utcMs, data.offset, data.zone)} · ${names}`];
    }
    if (utcMs < nowMs || !valid.has(iso)) return ["past", `Past · ${localDescription(utcMs, data.offset, data.zone)}`];
    return ["open", localDescription(utcMs, data.offset, data.zone)];
  }

  function renderGrid() {
    grid.replaceChildren();
    visible = [];
    const nowMs = now();
    const duration = (data.endHour - data.startHour + 24) % 24 || 24;
    const hours = Array.from({ length: 24 }, (_, index) => index)
      .filter(hour => (hour - data.startHour + 24) % 24 < duration);

    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");
    appendText(headerRow, "th", data.zone);
    for (const hour of hours) appendText(headerRow, "th", data.zone === "UTC" ? `${pad(hour)}:00` : hourLabel(hour));
    thead.appendChild(headerRow);
    grid.appendChild(thead);

    const firstEventLocal = localDate(data.eventStartMs, data.offset);
    const lastEventLocal = localDate(data.eventEndMs - HOUR, data.offset);
    let dayMs = Date.UTC(firstEventLocal.getUTCFullYear(), firstEventLocal.getUTCMonth(), firstEventLocal.getUTCDate());
    const lastDayMs = Date.UTC(lastEventLocal.getUTCFullYear(), lastEventLocal.getUTCMonth(), lastEventLocal.getUTCDate());
    const todayLocal = localDate(nowMs, data.offset);
    const todayMs = Date.UTC(todayLocal.getUTCFullYear(), todayLocal.getUTCMonth(), todayLocal.getUTCDate());
    if (todayLocal.getUTCFullYear() === data.eventYear && todayLocal.getUTCMonth() === 0 && todayMs > dayMs) {
      dayMs = todayMs;
    }

    const tbody = document.createElement("tbody");
    let hasPast = false;
    for (; dayMs <= lastDayMs; dayMs += DAY) {
      const date = new Date(dayMs);
      const row = document.createElement("tr");
      if (date.getUTCDay() === 0) row.classList.add("sunday");
      if (dayMs === todayMs) row.classList.add("today");
      const label = `${dateLabel(date)}${dayMs === todayMs ? " · Today" : ""}`;
      const th = appendText(row, "th", label);
      th.scope = "row";

      for (const hour of hours) {
        const cell = document.createElement("td");
        const utcMs = dayMs + hour * HOUR - data.offset * HOUR;
        const iso = isoHour(utcMs);
        const [kind, description] = cellStatus(utcMs, nowMs);
        if (kind === "open") {
          visible.push(iso);
          cell.appendChild(makeCellButton(iso, utcMs));
        } else {
          const marker = document.createElement("span");
          marker.className = kind;
          if (kind === "busy" && highlighted.has(iso)) marker.classList.add("call-highlight");
          marker.title = description;
          marker.setAttribute("role", "img");
          marker.setAttribute("aria-label", description);
          if (kind === "busy") {
            marker.tabIndex = 0;
            marker.onclick = () => { status.textContent = description; };
            marker.onkeydown = event => {
              if (event.key === "Enter" || event.key === " ") { event.preventDefault(); marker.click(); }
            };
          }
          if (kind === "past") hasPast = true;
          cell.appendChild(marker);
        }
        row.appendChild(cell);
      }
      tbody.appendChild(row);
    }
    grid.appendChild(tbody);
    pastKey.hidden = !hasPast;
  }

  function renderHeadings() {
    headings.replaceChildren();
    const row = document.createElement("div");
    row.className = "fields";
    appendText(row, "div", "Date");
    appendText(row, "div", data.zone);
    if (data.zone !== "UTC") appendText(row, "div", "UTC");
    headings.appendChild(row);
  }

  function renderSelection() {
    for (const button of grid.querySelectorAll("button[data-iso]")) {
      const isSelected = chosen.has(button.dataset.iso);
      button.className = isSelected ? "selected" : "open";
      button.textContent = isSelected ? "✓" : "";
      button.setAttribute("aria-pressed", String(isSelected));
    }

    const selected = selectedValues();
    const hiddenCount = selected.filter(iso => !visible.includes(iso)).length;
    count.textContent = `${selected.length} selected`;
    clear.disabled = selected.length === 0;
    copy.disabled = selected.length === 0;
    status.textContent = `${visible.length} open hours${hiddenCount ? ` · ${hiddenCount} selected outside filter` : ""}`;
    renderList(only.checked ? selected : visible);
  }

  function renderList(items) {
    list.replaceChildren();
    if (!items.length) {
      appendText(list, "p", "No sessions in this view.", "empty");
      return;
    }
    let previousDate = "";
    for (const iso of [...items].sort()) {
      const utcMs = Date.parse(iso);
      const local = localDate(utcMs, data.offset);
      const localDay = `${local.getUTCFullYear()}-${local.getUTCMonth()}-${local.getUTCDate()}`;
      const row = document.createElement("label");
      row.className = `row fields${chosen.has(iso) ? " picked" : ""}${previousDate && previousDate !== localDay ? " next-date" : ""}`;
      const dateColumn = document.createElement("div");
      dateColumn.className = "date-column";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked = chosen.has(iso);
      checkbox.dataset.iso = iso;
      checkbox.onchange = () => toggle(iso);
      dateColumn.appendChild(checkbox);
      dateColumn.appendChild(document.createTextNode(dateLabel(local)));
      row.appendChild(dateColumn);
      const localEnd = localDate(utcMs + HOUR, data.offset);
      appendText(row, "div", `${clockLabel(local, data.zone !== "UTC")}–${clockLabel(localEnd, data.zone !== "UTC")}`);
      if (data.zone !== "UTC") appendText(row, "div", utcDescription(utcMs, false), "utc");
      list.appendChild(row);
      previousDate = localDay;
    }
  }

  function requestText() {
    const lines = selectedValues().map(iso => {
      const utcMs = Date.parse(iso);
      const utcStart = new Date(utcMs);
      const utcEnd = new Date(utcMs + HOUR);
      const utc = `${dateLabel(utcStart)}, ${clockLabel(utcStart, false)} - ${clockLabel(utcEnd, false)} UTC`;
      if (data.zone === "UTC") return utc;
      const localStart = localDate(utcMs, data.offset);
      const localEnd = localDate(utcMs + HOUR, data.offset);
      const local = `${dateLabel(localStart)}, ${pad(localStart.getUTCHours() % 12 || 12)}:${pad(localStart.getUTCMinutes())} ${localStart.getUTCHours() < 12 ? "AM" : "PM"} - ${pad(localEnd.getUTCHours() % 12 || 12)}:${pad(localEnd.getUTCMinutes())} ${localEnd.getUTCHours() < 12 ? "AM" : "PM"} ${data.zone}`;
      return `${utc}\t |  ${local}`;
    });
    return `I would like to request the following K3Y operating times:\n\n${lines.join("\n")}`;
  }

  only.onchange = renderSelection;
  clear.onclick = () => {
    chosen.clear();
    fallback.hidden = true;
    copyMessage.textContent = "";
    renderSelection();
    saveSelection();
  };
  copy.onclick = async () => {
    const text = requestText();
    const total = chosen.size;
    try {
      await navigator.clipboard.writeText(text);
      copyMessage.textContent = `${total} ${total === 1 ? "session" : "sessions"} copied to your clipboard. Paste ${total === 1 ? "it" : "them"} into an email to your area coordinator to request these times.`;
      fallback.hidden = true;
    } catch (_error) {
      fallback.value = text;
      fallback.hidden = false;
      fallback.select();
      copyMessage.textContent = "Clipboard unavailable. Select and copy the text below, then paste it into an email to your area coordinator.";
    }
  };

  renderGrid();
  renderHeadings();
  renderSelection();
  gridScroll.scrollLeft = oldScroll[0];
  gridScroll.scrollTop = oldScroll[1];
  list.scrollTop = oldScroll[2];
  if (activeIso) grid.querySelector(`button[data-iso="${activeIso}"]`)?.focus({preventScroll: true});

  const incoming = JSON.stringify((data.selections || {})[data.area] || []);
  const reconciled = JSON.stringify(selectedValues());
  if (incoming !== reconciled) saveSelection();

  const refreshClock = () => {
    const before = chosen.size;
    chosen = new Set(selectedValues().filter(value => Date.parse(value) >= now() && valid.has(value)));
    renderGrid();
    renderSelection();
    if (before !== chosen.size) saveSelection();
    component.setTriggerValue("clock", now());
  };
  const midnightTimer = setTimeout(refreshClock, HOUR - (now() % HOUR) + 50);
  const onVisibility = () => { if (!document.hidden) refreshClock(); };
  document.addEventListener("visibilitychange", onVisibility);
  return () => {
    clearTimeout(midnightTimer);
    document.removeEventListener("visibilitychange", onVisibility);
  };
}
