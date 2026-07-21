import { computed, reactive, ref } from "vue";

export const COLUMNS = [
  { id: "todo", title: "待处理", caption: "排队中的工作", tone: "amber" },
  { id: "doing", title: "进行中", caption: "当前专注事项", tone: "cyan" },
  { id: "done", title: "已完成", caption: "本轮已交付", tone: "green" },
];

const MAX_TASK_TITLE_LENGTH = 500;
const MAX_TASK_CONTENT_LENGTH = 5000;
const MAX_WEEKLY_NOTES = 100;
const MAX_WEEKLY_NOTE_LENGTH = 1000;
const LOCAL_STORAGE_KEY = "token-monitor-state";

function createId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function cloneState(state) {
  return JSON.parse(JSON.stringify(state));
}

function normalizeState(source) {
  const raw = source && typeof source === "object" ? source : {};
  const rawNotes = Array.isArray(raw.weekly_notes)
    ? raw.weekly_notes
    : typeof raw.weekly_note === "string"
      ? [raw.weekly_note]
      : [];
  const weeklyNotes = rawNotes
    .slice(0, MAX_WEEKLY_NOTES)
    .filter((note) => typeof note === "string")
    .map((note) => note.trim().slice(0, MAX_WEEKLY_NOTE_LENGTH))
    .filter(Boolean);

  const groups = Object.fromEntries(COLUMNS.map((column) => [column.id, []]));
  const rawTasks = Array.isArray(raw.tasks) ? raw.tasks.slice(0, 200) : [];
  rawTasks.forEach((task) => {
    if (!task || typeof task !== "object") return;
    const title = typeof task.title === "string"
      ? task.title.trim().slice(0, MAX_TASK_TITLE_LENGTH)
      : "";
    if (!title) return;
    const column = groups[task.column] ? task.column : "todo";
    groups[column].push({
      id: typeof task.id === "string" && task.id.trim() ? task.id : createId(),
      title,
      content: typeof task.content === "string"
        ? task.content.trim().slice(0, MAX_TASK_CONTENT_LENGTH)
        : "",
      column,
    });
  });

  return {
    tasks: COLUMNS.flatMap((column) =>
      groups[column.id].map((task, order) => ({ ...task, order })),
    ),
    weekly_notes: weeklyNotes,
  };
}

export function useWorkspace() {
  const state = reactive({ tasks: [], weekly_notes: [] });
  const report = ref(null);
  const edge = ref("right");
  const screenName = ref("");
  const saveStatus = ref("");
  const saveError = ref(false);
  const bridge = window.webkit?.messageHandlers?.tokenMonitor;
  let saveTimer = null;
  let saveStatusTimer = null;

  const taskTotal = computed(() => state.tasks.length);
  const tasksFor = (columnId) => state.tasks
    .filter((task) => task.column === columnId)
    .sort((a, b) => a.order - b.order);

  function postMessage(message) {
    if (bridge) {
      bridge.postMessage(message);
      return;
    }

    if (message.type === "ready") {
      let stored = {};
      try {
        stored = JSON.parse(localStorage.getItem(LOCAL_STORAGE_KEY) || "{}");
      } catch {
        stored = {};
      }
      window.tokenMonitor.receivePayload({
        state: stored,
        report: null,
        edge: "preview",
        screen_name: "浏览器预览",
      });
      return;
    }

    if (message.type === "saveState") {
      localStorage.setItem(LOCAL_STORAGE_KEY, JSON.stringify(message.state));
      window.setTimeout(() => window.tokenMonitor.didSaveState({ ok: true }), 80);
    }
  }

  function setState(next) {
    const clean = normalizeState(next);
    state.tasks = clean.tasks;
    state.weekly_notes = clean.weekly_notes;
  }

  function scheduleSave(showStatus = false) {
    window.clearTimeout(saveTimer);
    if (showStatus) {
      saveError.value = false;
      saveStatus.value = "saving";
    }
    saveTimer = window.setTimeout(() => {
      postMessage({ type: "saveState", state: cloneState(state) });
    }, 250);
  }

  function didSaveState(result) {
    if (saveStatus.value !== "saving") return;
    if (result?.ok) {
      saveError.value = false;
      saveStatus.value = "saved";
      window.clearTimeout(saveStatusTimer);
      saveStatusTimer = window.setTimeout(() => {
        saveStatus.value = "";
      }, 1400);
      return;
    }
    saveError.value = true;
    saveStatus.value = "error";
  }

  function reindex() {
    state.tasks = COLUMNS.flatMap((column) =>
      tasksFor(column.id).map((task, order) => ({ ...task, column: column.id, order })),
    );
  }

  function addTask(columnId, title) {
    const cleanTitle = String(title || "").trim().slice(0, MAX_TASK_TITLE_LENGTH);
    if (!cleanTitle || !COLUMNS.some((column) => column.id === columnId)) return false;
    state.tasks.push({
      id: createId(),
      title: cleanTitle,
      content: "",
      column: columnId,
      order: tasksFor(columnId).length,
    });
    reindex();
    scheduleSave();
    return true;
  }

  function updateTask(taskId, patch) {
    const task = state.tasks.find((item) => item.id === taskId);
    if (!task) return false;
    const nextTitle = String(patch?.title || "").trim().slice(0, MAX_TASK_TITLE_LENGTH);
    if (!nextTitle) return false;
    task.title = nextTitle;
    task.content = String(patch?.content || "").trim().slice(0, MAX_TASK_CONTENT_LENGTH);
    if (COLUMNS.some((column) => column.id === patch?.column)) task.column = patch.column;
    reindex();
    scheduleSave();
    return true;
  }

  function deleteTask(taskId) {
    const task = state.tasks.find((item) => item.id === taskId);
    if (!task) return null;
    const snapshot = { ...task, index: tasksFor(task.column).findIndex((item) => item.id === taskId) };
    state.tasks = state.tasks.filter((item) => item.id !== taskId);
    reindex();
    scheduleSave();
    return snapshot;
  }

  function restoreTask(snapshot) {
    if (!snapshot?.id || state.tasks.some((task) => task.id === snapshot.id)) return;
    const groups = Object.fromEntries(COLUMNS.map((column) => [column.id, tasksFor(column.id)]));
    const column = groups[snapshot.column] ? snapshot.column : "todo";
    groups[column].splice(Math.max(0, Math.min(snapshot.index, groups[column].length)), 0, {
      id: snapshot.id,
      title: snapshot.title,
      content: snapshot.content || "",
      column,
    });
    state.tasks = COLUMNS.flatMap((item) => groups[item.id]);
    reindex();
    scheduleSave();
  }

  function addWeeklyNote(note) {
    const clean = String(note || "").trim().slice(0, MAX_WEEKLY_NOTE_LENGTH);
    if (!clean || state.weekly_notes.length >= MAX_WEEKLY_NOTES) return false;
    state.weekly_notes.push(clean);
    scheduleSave(true);
    return true;
  }

  function deleteWeeklyNote(index) {
    if (index < 0 || index >= state.weekly_notes.length) return false;
    state.weekly_notes.splice(index, 1);
    scheduleSave(true);
    return true;
  }

  function clearWeeklyNotes() {
    if (!state.weekly_notes.length) return false;
    state.weekly_notes = [];
    scheduleSave(true);
    return true;
  }

  window.tokenMonitor = {
    receivePayload(payload = {}) {
      if (payload.state) setState(payload.state);
      if (Object.prototype.hasOwnProperty.call(payload, "report")) report.value = payload.report;
      if (payload.edge) edge.value = payload.edge;
      if (payload.screen_name) screenName.value = payload.screen_name;
    },
    didSaveState,
  };

  return {
    state,
    report,
    edge,
    screenName,
    saveStatus,
    saveError,
    taskTotal,
    tasksFor,
    addTask,
    updateTask,
    deleteTask,
    restoreTask,
    addWeeklyNote,
    deleteWeeklyNote,
    clearWeeklyNotes,
    postMessage,
  };
}
