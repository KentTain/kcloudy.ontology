<script setup lang="ts">
/**
 * 列画像图表卡（C10 余项 B4，组 5）：指标徽标行 + 数值直方图 / 取值频次条形图。
 * unovis 在 jsdom 挂不稳：本组件由画像 tab 懒加载，测试经 vi.mock 桩替代（VueFlow 先例）。
 */

import { VisAxis, VisGroupedBar, VisXYContainer } from "@unovis/vue";
import { computed } from "vue";

import type { ProfileEntry } from "@/ontology/api/shared/entityDataPlane";

const props = defineProps<{ profile: ProfileEntry }>();

interface HistogramMetrics {
  min?: number;
  max?: number;
  intervals?: [number, number][];
  frequencies?: number[];
}

interface ValueCountEntry {
  value: string | number | boolean | null;
  count: number;
}

const histogram = computed(() => props.profile.histogram as HistogramMetrics | undefined);
const valueCounts = computed(() => (props.profile.valueCounts ?? []) as ValueCountEntry[]);

const histogramData = computed(() =>
  (histogram.value?.frequencies ?? []).map((frequency, index) => ({
    bucket: index,
    frequency,
  }))
);

const valueCountData = computed(() =>
  valueCounts.value.map((entry, index) => ({ index, count: entry.count }))
);

/** VisBar 访问器落 script（模板内联箭头函数不支持参数类型注解，vue-tsc 解析失败） */
const bucketX = (d: { bucket: number }) => d.bucket;
const frequencyY = (d: { frequency: number }) => d.frequency;
const indexX = (d: { index: number }) => d.index;
const countY = (d: { count: number }) => d.count;

/** 基础指标徽标（直方图/频次单列展示，不进徽标行） */
const baseMetrics = computed(() =>
  Object.entries(props.profile)
    .filter(([key]) => !["profiledAt", "columnName", "histogram", "valueCounts"].includes(key))
    .map(([key, value]) => ({
      label: key,
      value: value === null || value === undefined ? "-" : String(value),
    }))
);
</script>

<template>
  <div
    class="rounded-xl bg-card p-4 ring-1 ring-foreground/10 shadow-sm"
    :data-testid="`column-chart-${profile.columnName ?? 'unknown'}`"
  >
    <div class="mb-2 flex items-baseline justify-between gap-2">
      <span class="text-sm font-medium">{{ profile.columnName ?? "-" }}</span>
      <span class="text-xs text-muted-foreground">{{ profile.profiledAt ?? "" }}</span>
    </div>
    <div class="mb-3 flex flex-wrap gap-1.5">
      <span
        v-for="metric in baseMetrics"
        :key="metric.label"
        class="rounded-md bg-muted/60 px-2 py-0.5 text-xs"
        data-testid="column-metric-badge"
      >
        {{ metric.label }}=<span class="font-medium">{{ metric.value }}</span>
      </span>
    </div>
    <div v-if="histogram" class="mb-3" data-testid="column-histogram">
      <p class="mb-1 text-xs text-muted-foreground">
        数值分布（{{ histogram.min }} ~ {{ histogram.max }}，{{ histogram.frequencies?.length ?? 0 }} 桶）
      </p>
      <VisXYContainer
        :data="histogramData"
        :height="140"
        :margin="{ bottom: 12, left: 4, right: 4, top: 4 }"
      >
        <VisGroupedBar :x="bucketX" :y="frequencyY" :bar-padding="0.15" />
        <VisAxis type="y" :num-ticks="3" />
      </VisXYContainer>
    </div>
    <div v-if="valueCounts.length" data-testid="column-value-counts">
      <p class="mb-1 text-xs text-muted-foreground">取值频次 Top{{ valueCounts.length }}</p>
      <VisXYContainer
        :data="valueCountData"
        :height="140"
        :margin="{ bottom: 12, left: 4, right: 4, top: 4 }"
      >
        <VisGroupedBar :x="indexX" :y="countY" :bar-padding="0.15" />
        <VisAxis type="y" :num-ticks="3" />
      </VisXYContainer>
      <div class="mt-1 flex flex-wrap gap-1">
        <span
          v-for="(entry, index) in valueCounts"
          :key="index"
          class="rounded bg-muted/40 px-1.5 py-0.5 text-[11px] text-muted-foreground"
        >
          {{ entry.value ?? "null" }} ×{{ entry.count }}
        </span>
      </div>
    </div>
  </div>
</template>
