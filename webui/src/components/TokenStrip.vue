<script setup>
import { computed } from "vue";
import { formatTokens } from "../utils/format";

const props = defineProps({
  report: { type: Object, default: null },
});

const metrics = computed(() => [
  { key: "total", label: "总消耗", value: props.report?.total, accent: true },
  { key: "input", label: "输入", value: props.report?.input },
  { key: "output", label: "输出", value: props.report?.output },
  { key: "cached", label: "缓存命中", value: props.report?.cached },
]);

const context = computed(() => {
  if (!props.report) return "等待本地会话数据";
  return `${props.report.date || "今日"} · ${props.report.session_count || 0} 个会话`;
});
</script>

<template>
  <section class="token-strip" aria-label="今日 Token 用量">
    <div class="token-intro">
      <div class="eyebrow"><span class="pulse-dot"></span> LIVE USAGE</div>
      <h2>今日 Token</h2>
      <p>{{ context }}</p>
    </div>
    <div class="token-metrics">
      <div
        v-for="metric in metrics"
        :key="metric.key"
        class="token-metric"
        :class="{ 'token-metric-primary': metric.accent }"
      >
        <span class="metric-label">{{ metric.label }}</span>
        <strong>{{ formatTokens(metric.value) }}</strong>
        <span class="metric-rule" aria-hidden="true"></span>
      </div>
    </div>
  </section>
</template>
