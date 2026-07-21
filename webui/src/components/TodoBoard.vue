<script setup>
import { ref } from "vue";
import { ElMessage } from "element-plus";

const props = defineProps({
  columns: { type: Array, required: true },
  tasksFor: { type: Function, required: true },
});

const emit = defineEmits(["add", "edit", "delete"]);
const activeComposer = ref("");
const composerTitle = ref("");

const columnTasks = (columnId) => props.tasksFor(columnId);

function openComposer(columnId) {
  activeComposer.value = activeComposer.value === columnId ? "" : columnId;
  composerTitle.value = "";
}

function submitTask(columnId) {
  if (!composerTitle.value.trim()) {
    ElMessage({ message: "请输入待办标题", type: "warning", grouping: true });
    return;
  }
  emit("add", { columnId, title: composerTitle.value });
  activeComposer.value = "";
  composerTitle.value = "";
}

function statusIcon(columnId) {
  return columnId === "done" ? "IconCheck" : columnId === "doing" ? "IconClock" : "IconList";
}

</script>

<template>
  <section class="board-section" aria-label="待办看板">
    <div class="todo-board">
      <section
        v-for="column in columns"
        :key="column.id"
        class="todo-column"
        :class="`todo-column-${column.tone}`"
        :aria-labelledby="`column-${column.id}`"
      >
        <header class="column-header">
          <div class="column-title-wrap">
            <el-icon class="column-icon"><component :is="statusIcon(column.id)" /></el-icon>
            <div>
              <h3 :id="`column-${column.id}`">{{ column.title }}</h3>
              <p>{{ column.caption }}</p>
            </div>
          </div>
          <div class="column-tools">
            <span class="column-count">{{ String(columnTasks(column.id).length).padStart(2, "0") }}</span>
            <el-tooltip content="新增待办" placement="top">
              <el-button class="icon-control" text circle aria-label="新增待办" @click="openComposer(column.id)">
                <el-icon><IconPlus /></el-icon>
              </el-button>
            </el-tooltip>
          </div>
        </header>

        <form v-if="activeComposer === column.id" class="column-composer" @submit.prevent="submitTask(column.id)">
          <el-input
            v-model="composerTitle"
            autofocus
            maxlength="500"
            placeholder="输入待办标题"
            aria-label="待办标题"
            @keydown.esc="activeComposer = ''"
          />
          <el-button type="primary" native-type="submit">添加</el-button>
        </form>

        <div class="task-list" role="list">
          <article
            v-for="task in columnTasks(column.id)"
            :key="task.id"
            class="task-card"
            role="listitem"
            tabindex="0"
            @dblclick="emit('edit', task)"
            @keydown.enter="emit('edit', task)"
          >
            <div class="task-card-marker" aria-hidden="true"></div>
            <div class="task-card-copy">
              <h4>{{ task.title }}</h4>
              <p v-if="task.content">{{ task.content }}</p>
              <span v-else class="task-empty-copy">未补充实际内容</span>
            </div>
            <div class="task-card-actions">
              <el-tooltip content="编辑待办" placement="top">
                <el-button class="icon-control" text circle aria-label="编辑待办" @click.stop="emit('edit', task)">
                  <el-icon><IconEdit /></el-icon>
                </el-button>
              </el-tooltip>
              <el-tooltip content="删除待办" placement="top">
                <el-button class="icon-control danger-control" text circle aria-label="删除待办" @click.stop="emit('delete', task)">
                  <el-icon><IconDelete /></el-icon>
                </el-button>
              </el-tooltip>
            </div>
          </article>
          <div v-if="!columnTasks(column.id).length" class="column-empty">
            <span class="empty-line"></span>
            <span>此列还没有待办</span>
          </div>
        </div>
      </section>
    </div>
  </section>
</template>
