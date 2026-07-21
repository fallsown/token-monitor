<script setup>
import { computed, nextTick, ref, watch } from "vue";
import { ElMessage } from "element-plus";

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  task: { type: Object, default: null },
  columns: { type: Array, required: true },
});

const emit = defineEmits(["update:modelValue", "save"]);
const formRef = ref();
const title = ref("");
const content = ref("");
const column = ref("todo");

const dialogTitle = computed(() => props.task ? "编辑待办" : "新增待办");

watch(
  () => [props.task, props.modelValue],
  ([task, visible]) => {
    if (!visible) return;
    title.value = task?.title || "";
    content.value = task?.content || "";
    column.value = task?.column || "todo";
    nextTick(() => formRef.value?.clearValidate());
  },
  { immediate: true },
);

function close() {
  emit("update:modelValue", false);
}

async function submit() {
  const valid = await formRef.value?.validate().catch(() => false);
  if (!valid) return;
  emit("save", {
    id: props.task?.id,
    title: title.value,
    content: content.value,
    column: column.value,
  });
  ElMessage({ message: "待办已保存", type: "success", grouping: true, duration: 1400 });
  close();
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    :title="dialogTitle"
    width="min(470px, calc(100vw - 32px))"
    class="task-dialog"
    destroy-on-close
    @close="close"
  >
    <div class="dialog-kicker">TASK DETAIL / UPDATE</div>
    <el-form ref="formRef" :model="{ title, content, column }" label-position="top" @submit.prevent="submit">
      <el-form-item label="标题" prop="title" :rules="[{ required: true, message: '请输入待办标题', trigger: 'blur' }]">
        <el-input v-model="title" maxlength="500" placeholder="例如：整理本周发布清单" />
      </el-form-item>
      <el-form-item label="实际内容" prop="content">
        <el-input
          v-model="content"
          type="textarea"
          :rows="6"
          maxlength="5000"
          show-word-limit
          resize="none"
          placeholder="补充具体说明、执行步骤或验收信息"
        />
      </el-form-item>
      <el-form-item label="状态" prop="column">
        <el-select v-model="column" class="full-width" placeholder="选择状态">
          <el-option v-for="item in columns" :key="item.id" :label="item.title" :value="item.id" />
        </el-select>
      </el-form-item>
    </el-form>
    <template #footer>
      <div class="dialog-footer">
        <el-button @click="close">取消</el-button>
        <el-button type="primary" @click="submit">保存待办</el-button>
      </div>
    </template>
  </el-dialog>
</template>
