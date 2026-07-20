const COLUMNS = [
  { id: "todo", title: "待处理" },
  { id: "doing", title: "进行中" },
  { id: "done", title: "已完成" },
];

const bridge = window.webkit?.messageHandlers?.tokenMonitor;
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const numberFormatter = new Intl.NumberFormat("zh-CN");
const MAX_TASK_CONTENT_LENGTH = 5000;
const MAX_WEEKLY_NOTES = 100;
const MAX_WEEKLY_NOTE_LENGTH = 1000;

let state = { tasks: [], weekly_notes: [] };
let deletedTask = null;
let undoTimer = null;
let saveTimer = null;
let weeklySavePending = false;
let editingTaskId = null;
let taskEditorReturnFocus = null;

const board = document.querySelector("#board");
const boardCount = document.querySelector("#board-count");
const boardAnnouncer = document.querySelector("#board-announcer");
const weeklyForm = document.querySelector("#weekly-form");
const weeklyNote = document.querySelector("#weekly-note");
const weeklyStatus = document.querySelector("#weekly-status");
const weeklyLength = document.querySelector("#weekly-length");
const weeklyCount = document.querySelector("#weekly-count");
const weeklyList = document.querySelector("#weekly-list");
const weeklyClear = document.querySelector("#weekly-clear");
const closeButton = document.querySelector("#close-button");
const taskEditModal = document.querySelector("#task-edit-modal");
const taskEditForm = document.querySelector("#task-edit-form");
const taskEditTitle = document.querySelector("#task-edit-title");
const taskEditContent = document.querySelector("#task-edit-content");
const taskEditColumn = document.querySelector("#task-edit-column");
const taskEditError = document.querySelector("#task-edit-error");
const taskEditClose = document.querySelector("#task-edit-close");
const taskEditCancel = document.querySelector("#task-edit-cancel");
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
    let storedState = { tasks: [], weekly_notes: [] };
    try {
      storedState = JSON.parse(localStorage.getItem("token-monitor-state")) || storedState;
    } catch {
      storedState = { tasks: [], weekly_notes: [] };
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

function normalizeWeeklyNotes(source) {
  const rawNotes = Array.isArray(source?.weekly_notes)
    ? source.weekly_notes
    : typeof source?.weekly_note === "string"
      ? [source.weekly_note]
      : [];

  return rawNotes
    .slice(0, MAX_WEEKLY_NOTES)
    .filter((note) => typeof note === "string")
    .map((note) => note.trim().slice(0, MAX_WEEKLY_NOTE_LENGTH))
    .filter(Boolean);
}

function updateWeeklyInputMeta() {
  weeklyLength.textContent = `${weeklyNote.value.length} / ${MAX_WEEKLY_NOTE_LENGTH}`;
}

function renderWeeklyNotes() {
  weeklyCount.textContent = `${state.weekly_notes.length} 条`;
  weeklyClear.disabled = state.weekly_notes.length === 0;

  if (state.weekly_notes.length === 0) {
    const empty = document.createElement("p");
    empty.className = "weekly-empty";
    empty.textContent = "暂无补充";
    weeklyList.replaceChildren(empty);
    return;
  }

  weeklyList.replaceChildren(
    ...state.weekly_notes.map((note, index) => {
      const item = document.createElement("article");
      item.className = "weekly-entry";
      item.setAttribute("role", "listitem");

      const sequence = document.createElement("span");
      sequence.className = "weekly-entry-sequence";
      sequence.textContent = String(index + 1).padStart(2, "0");
      sequence.setAttribute("aria-hidden", "true");

      const text = document.createElement("p");
      text.textContent = note;

      const deleteButton = document.createElement("button");
      deleteButton.className = "task-action weekly-entry-delete";
      deleteButton.type = "button";
      deleteButton.textContent = "×";
      deleteButton.title = "删除此条";
      deleteButton.dataset.weeklyIndex = String(index);
      deleteButton.setAttribute("aria-label", `删除第 ${index + 1} 条周报补充`);
      deleteButton.addEventListener("click", () => deleteWeeklyNote(index));

      item.append(sequence, text, deleteButton);
      return item;
    }),
  );
}

function addWeeklyNote() {
  const note = weeklyNote.value.trim();
  if (!note || state.weekly_notes.length >= MAX_WEEKLY_NOTES) {
    return;
  }

  state.weekly_notes.push(note.slice(0, MAX_WEEKLY_NOTE_LENGTH));
  weeklyNote.value = "";
  weeklyNote.removeAttribute("aria-invalid");
  updateWeeklyInputMeta();
  renderWeeklyNotes();
  scheduleSave(true);
  weeklyNote.focus();
}

function deleteWeeklyNote(index) {
  if (index < 0 || index >= state.weekly_notes.length) {
    return;
  }

  state.weekly_notes.splice(index, 1);
  renderWeeklyNotes();
  scheduleSave(true);

  window.requestAnimationFrame(() => {
    if (state.weekly_notes.length === 0) {
      weeklyNote.focus();
      return;
    }
    const nextIndex = Math.min(index, state.weekly_notes.length - 1);
    weeklyList.querySelector(`[data-weekly-index="${nextIndex}"]`)?.focus();
  });
}

function clearWeeklyNotes() {
  if (state.weekly_notes.length === 0) {
    return;
  }
  state.weekly_notes = [];
  renderWeeklyNotes();
  scheduleSave(true);
  weeklyNote.focus();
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
    content: "",
    column: columnId,
    order: tasksFor(columnId).length,
  });
  renderBoard();
  scheduleSave();
  boardAnnouncer.textContent = `已添加到${COLUMNS.find((column) => column.id === columnId)?.title}`;
}

function openTaskEditor(task, trigger) {
  closeComposers();
  editingTaskId = task.id;
  taskEditorReturnFocus = trigger || document.activeElement;
  taskEditTitle.value = task.title;
  taskEditContent.value = typeof task.content === "string" ? task.content : "";
  taskEditColumn.value = task.column;
  taskEditTitle.removeAttribute("aria-invalid");
  taskEditError.textContent = "";
  taskEditModal.hidden = false;
  window.requestAnimationFrame(() => {
    taskEditTitle.focus();
    taskEditTitle.select();
  });
}

function closeTaskEditor(restoreFocus = true) {
  taskEditModal.hidden = true;
  taskEditForm.reset();
  taskEditTitle.removeAttribute("aria-invalid");
  taskEditError.textContent = "";
  editingTaskId = null;

  if (restoreFocus && taskEditorReturnFocus?.isConnected) {
    taskEditorReturnFocus.focus();
  }
  taskEditorReturnFocus = null;
}

function saveTaskEditor() {
  const task = state.tasks.find((item) => item.id === editingTaskId);
  if (!task) {
    closeTaskEditor(false);
    return;
  }

  const nextTitle = taskEditTitle.value.trim();
  if (!nextTitle) {
    taskEditTitle.setAttribute("aria-invalid", "true");
    taskEditError.textContent = "请输入待办内容";
    taskEditTitle.focus();
    return;
  }

  const nextColumn = COLUMNS.some((column) => column.id === taskEditColumn.value)
    ? taskEditColumn.value
    : task.column;
  const previousColumn = task.column;
  task.title = nextTitle;
  task.content = taskEditContent.value.trim().slice(0, MAX_TASK_CONTENT_LENGTH);
  closeTaskEditor(false);

  if (nextColumn !== previousColumn) {
    moveTask(
      task.id,
      nextColumn,
      tasksFor(nextColumn).length,
      `已更新并移动到${COLUMNS.find((column) => column.id === nextColumn)?.title}`,
    );
    return;
  }

  renderBoard();
  scheduleSave();
  boardAnnouncer.textContent = "待办已更新";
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

function renderTaskCard(task) {
  const card = document.createElement("article");
  card.className = "task-card";
  card.dataset.taskId = task.id;
  card.tabIndex = -1;
  card.setAttribute("role", "listitem");

  const copy = document.createElement("div");
  copy.className = "task-copy";

  const title = document.createElement("span");
  title.className = "task-title";
  title.textContent = task.title;
  copy.append(title);

  if (typeof task.content === "string" && task.content) {
    const content = document.createElement("p");
    content.className = "task-content";
    content.textContent = task.content;
    copy.append(content);
  }

  const actions = document.createElement("div");
  actions.className = "task-actions";

  const editButton = document.createElement("button");
  editButton.className = "task-action";
  editButton.type = "button";
  editButton.textContent = "✎";
  editButton.title = "编辑";
  editButton.setAttribute("aria-label", `编辑任务：${task.title}`);
  editButton.addEventListener("click", () => openTaskEditor(task, editButton));

  const deleteButton = document.createElement("button");
  deleteButton.className = "task-action";
  deleteButton.type = "button";
  deleteButton.textContent = "×";
  deleteButton.title = "删除";
  deleteButton.setAttribute("aria-label", `删除任务：${task.title}`);
  deleteButton.addEventListener("click", () => deleteTask(task));

  actions.append(editButton, deleteButton);
  card.append(copy, actions);

  card.addEventListener("dblclick", () => openTaskEditor(task, card));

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
        tasks: Array.isArray(payload.state.tasks)
          ? payload.state.tasks.map((task) => ({
              ...task,
              content: typeof task.content === "string" ? task.content : "",
            }))
          : [],
        weekly_notes: normalizeWeeklyNotes(payload.state),
      };
      renderBoard();
      renderWeeklyNotes();
      if (document.activeElement !== weeklyNote) {
        weeklyNote.value = "";
      }
      updateWeeklyInputMeta();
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
  weeklyStatus.textContent = "";
  updateWeeklyInputMeta();
});

weeklyForm.addEventListener("submit", (event) => {
  event.preventDefault();
  addWeeklyNote();
});

weeklyNote.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
    event.preventDefault();
    addWeeklyNote();
  }
});

closeButton.addEventListener("click", () => postMessage({ type: "hide" }));
undoButton.addEventListener("click", undoDelete);
weeklyClear.addEventListener("click", clearWeeklyNotes);
taskEditForm.addEventListener("submit", (event) => {
  event.preventDefault();
  saveTaskEditor();
});
taskEditTitle.addEventListener("input", () => {
  taskEditTitle.removeAttribute("aria-invalid");
  taskEditError.textContent = "";
});
taskEditClose.addEventListener("click", () => closeTaskEditor());
taskEditCancel.addEventListener("click", () => closeTaskEditor());
taskEditModal.addEventListener("click", (event) => {
  if (event.target === taskEditModal) {
    closeTaskEditor();
  }
});
taskEditModal.addEventListener("keydown", (event) => {
  if (event.key !== "Tab") {
    return;
  }
  const focusable = [...taskEditModal.querySelectorAll("button, input, select")].filter(
    (element) => !element.disabled,
  );
  if (focusable.length === 0) {
    return;
  }
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") {
    return;
  }
  if (!taskEditModal.hidden) {
    closeTaskEditor();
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
renderWeeklyNotes();
updateWeeklyInputMeta();
postMessage({ type: "ready" });
