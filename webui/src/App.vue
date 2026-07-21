<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { ElMessage } from "element-plus";
import TokenStrip from "./components/TokenStrip.vue";
import TodoBoard from "./components/TodoBoard.vue";
import TaskEditDialog from "./components/TaskEditDialog.vue";
import WeeklyNotes from "./components/WeeklyNotes.vue";
import { COLUMNS, useWorkspace } from "./composables/useWorkspace";

const {
  state,
  report,
  edge,
  screenName,
  saveStatus,
  tasksFor,
  addTask,
  updateTask,
  deleteTask,
  restoreTask,
  addWeeklyNote,
  deleteWeeklyNote,
  clearWeeklyNotes,
  postMessage,
} = useWorkspace();

const editorVisible = ref(false);
const editingTask = ref(null);
const deletedSnapshot = ref(null);
const undoVisible = ref(false);
let undoTimer = null;

const edgeLabel = computed(() => {
  const side = edge.value === "left" ? "左侧" : edge.value === "right" ? "右侧" : "预览";
  return `${screenName.value || "当前屏幕"} · ${side}`;
});

const todayLabel = new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit",
  day: "2-digit",
  weekday: "short",
}).format(new Date());

function openEditor(task) {
  editingTask.value = { ...task };
  editorVisible.value = true;
}

function saveEditor(nextTask) {
  if (!nextTask.id) return;
  updateTask(nextTask.id, nextTask);
  editingTask.value = null;
}

function handleAdd({ columnId, title }) {
  addTask(columnId, title);
}

function handleDelete(task) {
  const snapshot = deleteTask(task.id);
  if (!snapshot) return;
  deletedSnapshot.value = snapshot;
  undoVisible.value = true;
  window.clearTimeout(undoTimer);
  undoTimer = window.setTimeout(() => {
    undoVisible.value = false;
    deletedSnapshot.value = null;
  }, 7000);
}

function undoDelete() {
  if (!deletedSnapshot.value) return;
  restoreTask(deletedSnapshot.value);
  deletedSnapshot.value = null;
  undoVisible.value = false;
  window.clearTimeout(undoTimer);
  ElMessage({ message: "待办已恢复", type: "success", grouping: true });
}

function handleWeeklyAdd(note) {
  addWeeklyNote(note);
}

function hidePanel() {
  postMessage({ type: "hide" });
}

function handleKeydown(event) {
  if (event.key !== "Escape" || editorVisible.value) return;
  if (undoVisible.value) {
    undoVisible.value = false;
    return;
  }
  hidePanel();
}

onMounted(() => {
  document.addEventListener("keydown", handleKeydown);
  postMessage({ type: "ready" });
});

onBeforeUnmount(() => {
  document.removeEventListener("keydown", handleKeydown);
  window.clearTimeout(undoTimer);
});
</script>

<template>
  <main class="app-shell">
    <header class="app-header">
      <div class="brand-lockup">
        <span class="brand-glyph" aria-hidden="true"><span></span></span>
        <div>
          <h1>工作台</h1>
          <p>PERSONAL OPS</p>
        </div>
      </div>
      <div class="header-status">
        <span class="screen-status"><span class="status-led"></span>{{ edgeLabel }}</span>
        <span class="date-status">{{ todayLabel }}</span>
        <el-tooltip content="向右收起" placement="bottom">
          <el-button class="collapse-control" text circle aria-label="向右收起面板" @click="hidePanel">
            <el-icon><IconArrowRight /></el-icon>
          </el-button>
        </el-tooltip>
      </div>
    </header>

    <TokenStrip :report="report" />

    <TodoBoard
      :columns="COLUMNS"
      :tasks-for="tasksFor"
      @add="handleAdd"
      @edit="openEditor"
      @delete="handleDelete"
    />

    <WeeklyNotes
      :notes="state.weekly_notes"
      :save-status="saveStatus"
      @add="handleWeeklyAdd"
      @delete="deleteWeeklyNote"
      @clear="clearWeeklyNotes"
    />
  </main>

  <TaskEditDialog
    v-model="editorVisible"
    :task="editingTask"
    :columns="COLUMNS"
    @save="saveEditor"
  />

  <transition name="undo-rise">
    <div v-if="undoVisible" class="undo-toast" role="status" aria-live="polite">
      <span>待办已删除</span>
      <el-button text @click="undoDelete">撤销</el-button>
    </div>
  </transition>
</template>
