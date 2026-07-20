const COLUMNS = [
  { id: "todo", title: "待处理" },
  { id: "doing", title: "进行中" },
  { id: "done", title: "已完成" },
];

const bridge = window.webkit?.messageHandlers?.tokenMonitor;
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const numberFormatter = new Intl.NumberFormat("zh-CN");

let state = { tasks: [], weekly_note: "" };
let draggedTaskId = null;
let deletedTask = null;
let undoTimer = null;
let saveTimer = null;
let weeklySavePending = false;

const board = document.querySelector("#board");
const boardCount = document.querySelector("#board-count");
const boardAnnouncer = document.querySelector("#board-announcer");
const weeklyNote = document.querySelector("#weekly-note");
const weeklyStatus = document.querySelector("#weekly-status");
const weeklyLength = document.querySelector("#weekly-length");
const closeButton = document.querySelector("#close-button");
const undoToast = document.querySelector("#undo-toast");
const undoButton = document.querySelector("#undo-button");
const footerDate = document.querySelector("#footer-date");

footerDate.textContent = new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit",
  day: "2-digit",
}).format(new Date());

function createId() {
  if (window.crypto?.randomUUID) {
    return window.crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function postMessage(message) {
  if (bridge) {
    bridge.postMessage(message);
    return;
  }

  if (message.type === "ready") {
    let storedState = { tasks: [], weekly_note: "" };
    try {
      storedState = JSON.parse(localStorage.getItem("token-monitor-state")) || storedState;
    } catch {
      storedState = { tasks: [], weekly_note: "" };
    }
    window.tokenMonitor.receivePayload({
      state: storedState,
      report: null,
      edge: "preview",
      screen_name: "浏览器预览",
    });
  }

  if (message.type === "saveState") {
    localStorage.setItem("token-monitor-state", JSON.stringify(message.state));
    window.setTimeout(() => window.tokenMonitor.didSaveState({ ok: true }), 80);
  }
}

function tasksFor(columnId) {
  return state.tasks
    .filter((task) => task.column === columnId)
    .sort((a, b) => a.order - b.order);
}

function commitGroups(groups) {
  state.tasks = COLUMNS.flatMap((column) =>
    groups[column.id].map((task, order) => ({ ...task, column: column.id, order })),
  );
  renderBoard();
  scheduleSave();
}

function moveTask(taskId, targetColumn, targetIndex, announcement) {
  const groups = Object.fromEntries(COLUMNS.map((column) => [column.id, tasksFor(column.id)]));
  let movingTask = null;

  for (const column of COLUMNS) {
    const index = groups[column.id].findIndex((task) => task.id === taskId);
    if (index !== -1) {
      [movingTask] = groups[column.id].splice(index, 1);
      break;
    }
  }

  if (!movingTask || !groups[targetColumn]) {
    return;
  }

  const safeIndex = Math.max(0, Math.min(targetIndex, groups[targetColumn].length));
  groups[targetColumn].splice(safeIndex, 0, movingTask);
  commitGroups(groups);

  if (announcement) {
    boardAnnouncer.textContent = announcement;
  }

  window.requestAnimationFrame(() => {
    const movedCard = board.querySelector(`[data-task-id="${CSS.escape(taskId)}"]`);
    if (movedCard) {
      movedCard.dataset.state = "success";
      movedCard.focus({ preventScroll: false });
      window.setTimeout(() => delete movedCard.dataset.state, 500);
    }
  });
}

function openComposer(columnId) {
  for (const composer of board.querySelectorAll(".column-composer")) {
    composer.hidden = composer.dataset.column !== columnId;
  }
  const input = board.querySelector(`.column-composer[data-column="${columnId}"] input`);
  input?.focus();
}

function closeComposers() {
  for (const composer of board.querySelectorAll(".column-composer")) {
    composer.hidden = true;
    composer.reset();
  }
}

function addTask(columnId, title) {
  const cleanTitle = title.trim();
  if (!cleanTitle) {
    return;
  }

  state.tasks.push({
    id: createId(),
    title: cleanTitle,
    column: columnId,
    order: tasksFor(columnId).length,
  });
  renderBoard();
  scheduleSave();
  boardAnnouncer.textContent = `已添加到${COLUMNS.find((column) => column.id === columnId)?.title}`;
}

function beginEdit(card, task) {
  const title = card.querySelector(".task-title");
  if (!title || card.querySelector(".task-edit-input")) {
    return;
  }

  const input = document.createElement("input");
  input.className = "task-edit-input";
  input.value = task.title;
  input.maxLength = 500;
  input.setAttribute("aria-label", "编辑任务标题");
  title.replaceWith(input);
  input.focus();
  input.select();

  let finished = false;
  const finish = (save) => {
    if (finished) {
      return;
    }
    finished = true;
    const nextTitle = input.value.trim();
    if (save && nextTitle) {
      task.title = nextTitle;
      scheduleSave();
    }
    renderBoard();
  };

  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      finish(true);
    }
    if (event.key === "Escape") {
      event.preventDefault();
      finish(false);
    }
  });
  input.addEventListener("blur", () => finish(true), { once: true });
}

function deleteTask(task) {
  const originalTasks = tasksFor(task.column);
  const originalIndex = originalTasks.findIndex((item) => item.id === task.id);
  deletedTask = { task: { ...task }, index: originalIndex };
  state.tasks = state.tasks.filter((item) => item.id !== task.id);
  normalizeOrders();
  renderBoard();
  scheduleSave();
  showUndoToast();
}

function normalizeOrders() {
  state.tasks = COLUMNS.flatMap((column) =>
    tasksFor(column.id).map((task, order) => ({ ...task, order })),
  );
}

function showUndoToast() {
  window.clearTimeout(undoTimer);
  undoToast.hidden = false;
  undoButton.focus({ preventScroll: true });
  undoTimer = window.setTimeout(() => {
    undoToast.hidden = true;
    deletedTask = null;
  }, 7000);
}

function undoDelete() {
  if (!deletedTask) {
    return;
  }
  const groups = Object.fromEntries(COLUMNS.map((column) => [column.id, tasksFor(column.id)]));
  groups[deletedTask.task.column].splice(deletedTask.index, 0, deletedTask.task);
  deletedTask = null;
  undoToast.hidden = true;
  window.clearTimeout(undoTimer);
  commitGroups(groups);
  boardAnnouncer.textContent = "已恢复任务";
}

function getDropIndex(list, pointerY) {
  const cards = [...list.querySelectorAll(".task-card:not(.is-dragging)")];
  for (let index = 0; index < cards.length; index += 1) {
    const rect = cards[index].getBoundingClientRect();
    if (pointerY < rect.top + rect.height / 2) {
      return index;
    }
  }
  return cards.length;
}

function placeDropMarker(list, index) {
  document.querySelector(".drop-marker")?.remove();
  const marker = document.createElement("div");
  marker.className = "drop-marker";
  const cards = [...list.querySelectorAll(".task-card:not(.is-dragging)")];
  if (index >= cards.length) {
    list.append(marker);
  } else {
    list.insertBefore(marker, cards[index]);
  }
}

function keyboardMove(event, task) {
  if (!event.altKey || !event.key.startsWith("Arrow")) {
    return;
  }
  event.preventDefault();

  const columnIndex = COLUMNS.findIndex((column) => column.id === task.column);
  const columnTasks = tasksFor(task.column);
  const taskIndex = columnTasks.findIndex((item) => item.id === task.id);

  if (event.key === "ArrowLeft" && columnIndex > 0) {
    const target = COLUMNS[columnIndex - 1];
    moveTask(task.id, target.id, tasksFor(target.id).length, `已移动到${target.title}`);
  }
  if (event.key === "ArrowRight" && columnIndex < COLUMNS.length - 1) {
    const target = COLUMNS[columnIndex + 1];
    moveTask(task.id, target.id, tasksFor(target.id).length, `已移动到${target.title}`);
  }
  if (event.key === "ArrowUp" && taskIndex > 0) {
    moveTask(task.id, task.column, taskIndex - 1, "任务已上移");
  }
  if (event.key === "ArrowDown" && taskIndex < columnTasks.length - 1) {
    moveTask(task.id, task.column, taskIndex + 1, "任务已下移");
  }
}

function renderTaskCard(task) {
  const card = document.createElement("article");
  card.className = "task-card";
  card.dataset.taskId = task.id;
  card.draggable = true;
  card.tabIndex = 0;
  card.setAttribute("aria-label", `${task.title}，可拖动排序`);

  const handle = document.createElement("span");
  handle.className = "drag-handle";
  handle.textContent = "⋮⋮";
  handle.setAttribute("aria-hidden", "true");

  const title = document.createElement("span");
  title.className = "task-title";
  title.textContent = task.title;

  const actions = document.createElement("div");
  actions.className = "task-actions";

  const editButton = document.createElement("button");
  editButton.className = "task-action";
  editButton.type = "button";
  editButton.textContent = "✎";
  editButton.title = "编辑";
  editButton.setAttribute("aria-label", `编辑任务：${task.title}`);
  editButton.addEventListener("click", () => beginEdit(card, task));

  const deleteButton = document.createElement("button");
  deleteButton.className = "task-action";
  deleteButton.type = "button";
  deleteButton.textContent = "×";
  deleteButton.title = "删除";
  deleteButton.setAttribute("aria-label", `删除任务：${task.title}`);
  deleteButton.addEventListener("click", () => deleteTask(task));

  actions.append(editButton, deleteButton);
  card.append(handle, title, actions);

  card.addEventListener("dblclick", () => beginEdit(card, task));
  card.addEventListener("keydown", (event) => keyboardMove(event, task));
  card.addEventListener("dragstart", (event) => {
    draggedTaskId = task.id;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", task.id);
    window.requestAnimationFrame(() => card.classList.add("is-dragging"));
  });
  card.addEventListener("dragend", () => {
    draggedTaskId = null;
    card.classList.remove("is-dragging");
    document.querySelector(".drop-marker")?.remove();
  });

  return card;
}

function renderColumn(column) {
  const columnElement = document.createElement("section");
  columnElement.className = "board-column";
  columnElement.dataset.column = column.id;
  columnElement.setAttribute("aria-labelledby", `column-${column.id}`);

  const columnTasks = tasksFor(column.id);
  const header = document.createElement("header");
  header.className = "column-header";

  const titleGroup = document.createElement("div");
  titleGroup.className = "column-title-group";
  const heading = document.createElement("h3");
  heading.id = `column-${column.id}`;
  heading.textContent = column.title;
  const count = document.createElement("span");
  count.className = "column-count";
  count.textContent = String(columnTasks.length);
  titleGroup.append(heading, count);

  const addButton = document.createElement("button");
  addButton.className = "add-task-button";
  addButton.type = "button";
  addButton.textContent = "+";
  addButton.title = "添加任务";
  addButton.setAttribute("aria-label", `添加到${column.title}`);
  addButton.addEventListener("click", () => openComposer(column.id));
  header.append(titleGroup, addButton);

  const composer = document.createElement("form");
  composer.className = "column-composer";
  composer.dataset.column = column.id;
  composer.hidden = true;
  const input = document.createElement("input");
  input.type = "text";
  input.maxLength = 500;
  input.placeholder = "任务标题";
  input.setAttribute("aria-label", `${column.title}任务标题`);
  const submit = document.createElement("button");
  submit.className = "composer-submit";
  submit.type = "submit";
  submit.textContent = "添加";
  composer.append(input, submit);
  composer.addEventListener("submit", (event) => {
    event.preventDefault();
    addTask(column.id, input.value);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeComposers();
    }
  });

  const list = document.createElement("div");
  list.className = "task-list";
  list.dataset.column = column.id;
  list.setAttribute("role", "list");

  if (columnTasks.length === 0) {
    const empty = document.createElement("p");
    empty.className = "column-empty";
    empty.textContent = "暂无任务";
    list.append(empty);
  } else {
    columnTasks.forEach((task) => list.append(renderTaskCard(task)));
  }

  list.addEventListener("dragover", (event) => {
    if (!draggedTaskId) {
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    placeDropMarker(list, getDropIndex(list, event.clientY));
  });
  list.addEventListener("drop", (event) => {
    event.preventDefault();
    if (!draggedTaskId) {
      return;
    }
    const targetIndex = getDropIndex(list, event.clientY);
    moveTask(draggedTaskId, column.id, targetIndex, `已移动到${column.title}`);
    draggedTaskId = null;
    document.querySelector(".drop-marker")?.remove();
  });

  columnElement.append(header, composer, list);
  return columnElement;
}

function renderBoard() {
  board.replaceChildren(...COLUMNS.map(renderColumn));
  boardCount.textContent = `${state.tasks.length} 项`;
}

function formatNumber(value) {
  return Number.isFinite(value) ? numberFormatter.format(value) : "—";
}

function animateMetric(element, nextValue) {
  if (!Number.isFinite(nextValue)) {
    element.textContent = "—";
    delete element.dataset.value;
    return;
  }

  const previousValue = Number(element.dataset.value);
  element.dataset.value = String(nextValue);
  element.setAttribute("aria-label", `${numberFormatter.format(nextValue)} tokens`);

  if (!Number.isFinite(previousValue) || reducedMotion.matches) {
    element.textContent = formatNumber(nextValue);
    return;
  }

  const startedAt = performance.now();
  const duration = 400;
  const tick = (now) => {
    const progress = Math.min((now - startedAt) / duration, 1);
    const eased = 1 - (1 - progress) ** 3;
    const value = Math.round(previousValue + (nextValue - previousValue) * eased);
    element.textContent = formatNumber(value);
    if (progress < 1) {
      window.requestAnimationFrame(tick);
    }
  };
  window.requestAnimationFrame(tick);
}

function renderReport(report) {
  if (!report) {
    document.querySelector("#token-context").textContent = "等待数据";
    ["total", "input", "output", "cached"].forEach((key) =>
      animateMetric(document.querySelector(`#metric-${key}`), null),
    );
    return;
  }

  document.querySelector("#token-context").textContent =
    `${report.date} · ${report.session_count} 个会话`;
  footerDate.textContent = report.date;
  animateMetric(document.querySelector("#metric-total"), report.total);
  animateMetric(document.querySelector("#metric-input"), report.input);
  animateMetric(document.querySelector("#metric-output"), report.output);
  animateMetric(document.querySelector("#metric-cached"), report.cached);
}

function scheduleSave(showWeeklyStatus = false) {
  window.clearTimeout(saveTimer);
  if (showWeeklyStatus) {
    weeklySavePending = true;
    weeklyNote.dataset.state = "loading";
    weeklyStatus.textContent = "保存中";
  }
  saveTimer = window.setTimeout(() => {
    postMessage({ type: "saveState", state });
  }, 250);
}

window.tokenMonitor = {
  receivePayload(payload) {
    if (payload.state) {
      state = {
        tasks: Array.isArray(payload.state.tasks) ? payload.state.tasks : [],
        weekly_note: typeof payload.state.weekly_note === "string" ? payload.state.weekly_note : "",
      };
      renderBoard();
      if (document.activeElement !== weeklyNote) {
        weeklyNote.value = state.weekly_note;
      }
      weeklyLength.textContent = `${state.weekly_note.length} / 10000`;
    }
    if (Object.prototype.hasOwnProperty.call(payload, "report")) {
      renderReport(payload.report);
    }
    if (payload.edge) {
      const screenName = payload.screen_name || "当前屏幕";
      const edgeName = payload.edge === "left" ? "左侧" : payload.edge === "right" ? "右侧" : "预览";
      document.querySelector("#edge-status").textContent =
        `${screenName} · ${edgeName}`;
    }
  },

  didSaveState(result) {
    if (!weeklySavePending) {
      return;
    }
    weeklySavePending = false;
    weeklyNote.removeAttribute("data-state");
    if (result.ok) {
      weeklyNote.dataset.state = "success";
      weeklyStatus.textContent = "已保存";
      window.setTimeout(() => {
        weeklyNote.removeAttribute("data-state");
        weeklyStatus.textContent = "";
      }, 1200);
      return;
    }

    weeklyNote.setAttribute("aria-invalid", "true");
    weeklyStatus.textContent = "保存失败，请重试";
  },
};

weeklyNote.addEventListener("input", () => {
  weeklyNote.removeAttribute("aria-invalid");
  state.weekly_note = weeklyNote.value;
  weeklyLength.textContent = `${state.weekly_note.length} / 10000`;
  scheduleSave(true);
});

closeButton.addEventListener("click", () => postMessage({ type: "hide" }));
undoButton.addEventListener("click", undoDelete);

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") {
    return;
  }
  if (document.querySelector(".column-composer:not([hidden])")) {
    closeComposers();
    return;
  }
  if (!undoToast.hidden) {
    undoToast.hidden = true;
    return;
  }
  postMessage({ type: "hide" });
});

renderBoard();
postMessage({ type: "ready" });
