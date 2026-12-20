<script lang="ts" setup>
import { VisDonut, VisDonutSelectors, VisSingleContainer } from "@unovis/vue";
import { computed } from "vue";

import {
  type ChartConfig,
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  componentToString,
} from "@/components/ui/chart";

type Segment = { class: string; label: string; value: number };

interface ChartSegmentDatum extends Segment {
  chartValue: number;
  fill: string;
  seriesKey: string;
  [key: string]: number | string;
}

const props = withDefaults(
  defineProps<{
    centerLabel?: string;
    description?: string;
    label: string;
    segments?: Segment[];
    total?: number;
    value?: number | string;
  }>(),
  {
    segments: () => [],
    total: 0,
  }
);

const segmentColors: Record<string, string> = {
  aborted: "#f59e0b",
  covered: "#48ca9e",
  failed: "#dc2626",
  healthy: "#059669",
  notCovered: "#ff4b26",
  success: "#10b981",
  uncovered: "#cbd5e1",
  unhealthy: "#ef4444",
};

const chartData = computed<ChartSegmentDatum[]>(() => {
  if (props.segments.length === 0) {
    return [
      {
        chartValue: 1,
        class: "empty",
        empty: 0,
        fill: "var(--muted)",
        label: "暂无数据",
        seriesKey: "empty",
        value: 0,
      },
    ];
  }

  const segmentTotal = props.segments.reduce((sum, item) => sum + item.value, 0);
  const total = props.total || segmentTotal;
  return props.segments.map((segment, index) => {
    const seriesKey = `segment-${index}`;
    return {
      ...segment,
      [seriesKey]: segment.value,
      chartValue: total > 0 ? segment.value : 1,
      fill: segmentColors[segment.class] ?? "#64748b",
      seriesKey,
    };
  });
});
const chartConfig = computed<ChartConfig>(() =>
  Object.fromEntries(
    chartData.value.map((segment) => [
      segment.seriesKey,
      {
        color: segment.fill,
        label: segment.label,
      },
    ])
  )
);

const displayValue = computed(() =>
  typeof props.value === "number" ? props.value.toLocaleString() : props.value
);
const centralLabel = computed(() => displayValue.value ?? props.total.toLocaleString());

function getSegmentValue(segment: ChartSegmentDatum): number {
  return segment.chartValue;
}

function getSegmentColor(segment: ChartSegmentDatum): string {
  return chartConfig.value[segment.seriesKey]?.color ?? "#64748b";
}
</script>

<template>
  <div class="rounded-lg bg-muted/50 p-3">
    <div class="flex h-full min-w-0 items-center justify-center gap-8">
      <div class="flex min-w-0  flex-col gap-3 justify-center">
        <div class="flex min-w-0 items-center justify-center gap-2.5">
          <div class="grid size-8 shrink-0 place-items-center rounded-full bg-sky-100 text-sky-500">
            <slot name="icon" />
          </div>
          <div class="min-w-0">
            <h3 class="truncate text-sm font-semibold">{{ label }}</h3>
            <p class="mt-1 line-clamp-2 text-xs text-muted-foreground" v-if="description">{{ description }}</p>
          </div>
        </div>

        <div class="flex min-w-0 flex-wrap gap-x-3 justify-center gap-y-1.5" v-if="segments.length">
          <div class="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground" v-for="segment in segments" :key="segment.label">
            <span
              :class="[
                'size-2 shrink-0 rounded-full',
                segment.class === 'success' || segment.class === 'healthy' ? 'bg-emerald-500' : '',
                segment.class === 'failed' || segment.class === 'unhealthy' ? 'bg-red-500' : '',
                segment.class === 'aborted' ? 'bg-amber-500' : '',
                segment.class === 'covered' ? 'bg-emerald-400' : '',
                segment.class === 'notCovered' ? 'bg-[#ff4b26]' : '',
                segment.class === 'uncovered' ? 'bg-slate-300' : '',
              ]" />
            <span class="truncate">{{ segment.label }}</span>
            <span class="font-semibold">{{ segment.value.toLocaleString() }}</span>
          </div>
        </div>
      </div>

      <ChartContainer
        class="size-24 aspect-square shrink-0 md:size-28"
        :config="chartConfig"
        :style="{
          '--vis-donut-central-label-font-size': 'var(--text-lg)',
          '--vis-donut-central-label-font-weight': 'var(--font-weight-semibold)',
          '--vis-donut-central-label-text-color': 'var(--foreground)',
          '--vis-donut-central-sub-label-text-color': 'var(--muted-foreground)',
        }">
        <VisSingleContainer :data="chartData" :margin="{ bottom: 6, top: 6 }">
          <VisDonut
            :arc-width="18"
            :central-label="centralLabel"
            :central-label-offset-y="centerLabel ? 7 : 0"
            :central-sub-label="centerLabel"
            :color="getSegmentColor"
            :value="getSegmentValue" />
          <ChartTooltip
            :triggers="{
              [VisDonutSelectors.segment]: componentToString(chartConfig, ChartTooltipContent, { hideLabel: true }),
            }" />
        </VisSingleContainer>
      </ChartContainer>
    </div>
  </div>
</template>
