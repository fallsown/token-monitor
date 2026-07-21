<script setup>
import { computed, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";

const props = defineProps({
  notes: { type: Array, required: true },
  saveStatus: { type: String, default: "" },
});

const emit = defineEmits(["add", "delete", "clear"]);
const note = ref("");
const remaining = computed(() => `${note.value.length} / 1000`);
const statusText = computed(() => ({ saving: "保存中", saved: "已保存", error: "保存失败" }[props.saveStatus] || ""));

function add() {
  if (!note.value.trim()) {
    ElMessage({ message: "请输入周报补充内容", type: "warning", grouping: true });
    return;
  }
  emit("add", note.value);
  note.value = "";
}

async function clear() {
  if (!props.notes.length) return;
  try {
    await ElMessageBox.confirm("确认清空所有周报补充吗？", "清空周报补充", {
      type: "warning",
      confirmButtonText: "清空",
      cancelButtonText: "取消",
    });
    emit("clear");
  } catch {
    // Dialog cancellation is an expected interaction.
  }
}

function remove(index) {
  emit("delete", index);
}
</script>

<template>
  <section class="weekly-section" aria-labelledby="weekly-heading">
    <header class="weekly-header">
      <div>
        <div class="eyebrow">WEEKLY NOTES</div>
        <div class="weekly-title-line">
          <h2 id="weekly-heading">周报补充</h2>
          <span class="weekly-count">{{ String(notes.length).padStart(2, "0") }} 条</span>
        </div>
      </div>
      <el-button class="clear-button" text :disabled="!notes.length" @click="clear">
        <el-icon><IconDelete /></el-icon>
        清空
      </el-button>
    </header>

    <form class="weekly-composer" @submit.prevent="add">
      <div class="weekly-input-wrap">
        <el-input
          v-model="note"
          type="textarea"
          :rows="2"
          maxlength="1000"
          resize="none"
          placeholder="写下本周需要补充到周报里的事项..."
          aria-label="新增周报补充"
        />
        <div class="weekly-meta">
          <span :class="{ 'is-error': saveStatus === 'error', 'is-success': saveStatus === 'saved' }">{{ statusText }}</span>
          <span>{{ remaining }}</span>
        </div>
      </div>
      <el-button class="weekly-add" type="primary" native-type="submit">
        <el-icon><IconPlus /></el-icon>
        添加
      </el-button>
    </form>

    <div class="weekly-list" role="list" aria-label="周报补充列表">
      <article v-for="(item, index) in notes" :key="`${index}-${item}`" class="weekly-entry" role="listitem">
        <span class="weekly-index">{{ String(index + 1).padStart(2, "0") }}</span>
        <p>{{ item }}</p>
        <el-tooltip content="删除此条" placement="top">
          <el-button class="icon-control danger-control weekly-delete" text circle :aria-label="`删除第 ${index + 1} 条周报补充`" @click="remove(index)">
            <el-icon><IconDelete /></el-icon>
          </el-button>
        </el-tooltip>
      </article>
      <div v-if="!notes.length" class="weekly-empty">
        <span class="empty-line"></span>
        <span>还没有周报补充，想到什么就记下来</span>
      </div>
    </div>
  </section>
</template>
