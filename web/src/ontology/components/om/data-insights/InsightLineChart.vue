<script lang="ts" setup>
import { computed } from "vue";

import {
  ChartAxis,
  type ChartConfig,
  ChartContainer,
  ChartCrosshair,
  ChartLine,
  ChartTooltip,
  ChartTooltipContent,
  ChartXYContainer,
  componentToString,
} from "@/components/ui/chart";
import type { ChartSeries } from "./data-insights-utils";
import { insightColors } from "./data-insights-utils";
import InsightEmptyState from "./InsightEmptyState.vue";

const props = withDefaults(
  defineProps<{
    height?: number;
    maxValue?: number;
    series: ChartSeries[];
    valueSuffix?: string;
  }>(),
  {
    height: 260,
    valueSuffix: "",
  }
);

interface InsightChartDatum {
  label: string;
  ts: number;
  [key: string]: number | string;
}

const allPoints = computed(() => props.series.flatMap((item) => item.points));
const hasData = computed(() => allPoints.value.length > 0);
const seriesKeys = computed(() => props.series.map((_series, index) => `series_${index}`));
const chartConfig = computed<ChartConfig>(() =>
  Object.fromEntries(
    props.series.map((series, index) => [
      seriesKeys.value[index],
      {
        color: colorFor(series, index),
        label: series.name,
      },
    ])
  )
);
const chartData = computed<InsightChartDatum[]>(() => {
  const byTime = new Map<number, InsightChartDatum>();

  props.series.forEach((series, seriesIndex) => {
    const key = seriesKeys.value[seriesIndex];
    if (!key) {
      return;
    }

    series.points.forEach((point) => {
      const item = byTime.get(point.ts) ?? {
        label: point.label,
        ts: point.ts,
      };
      item[key] = point.value;
      byTime.set(point.ts, item);
    });
  });

  return [...byTime.values()].sort((a, b) => a.ts - b.ts);
});
const chartLineColor = computed(() => props.series.map((series, index) => colorFor(series, index)));
const chartYAccessors = computed(() =>
  seriesKeys.value.map((key) => (point: InsightChartDatum) => Number(point[key] ?? 0))
);

function colorFor(series: ChartSeries, index: number) {
  return series.color ?? insightColors[index % insightColors.length] ?? "#2563eb";
}

function getChartX(point: InsightChartDatum): number {
  return point.ts;
}

function getChartMaxValue(point: InsightChartDatum): number {
  return Math.max(props.maxValue ?? 0, ...seriesKeys.value.map((key) => Number(point[key] ?? 0)));
}

function getChartSeriesColor(_data: unknown, index: number): string {
  return chartLineColor.value[index] ?? insightColors[0] ?? "#2563eb";
}

function formatChartDate(value: number | Date): string {
  if (value instanceof Date) {
    return value.toLocaleDateString("zh-CN");
  }

  return (
    chartData.value.find((point) => point.ts === value)?.label ??
    new Date(value).toLocaleDateString("zh-CN")
  );
}

function formatChartValue(value: number): string {
  const numericValue = Number(value ?? 0);

  return props.valueSuffix
    ? `${numericValue.toFixed(2)}${props.valueSuffix}`
    : numericValue.toLocaleString("zh-CN");
}

function formatTooltipValue(value: unknown): string {
  return formatChartValue(Number(value ?? 0));
}
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-3">
    <InsightEmptyState class="flex-1" v-if="!hasData" />
    <div class="min-h-0 w-full flex-1" v-else :style="{ height: `${height}px` }">
      <ChartContainer class="h-full min-h-0" cursor :config="chartConfig">
        <ChartXYContainer :data="chartData" :padding="{ bottom: 24, left: 8, right: 8, top: 8 }">
          <ChartAxis type="x" :grid-line="false" :tick-format="formatChartDate" :tick-text-fit-mode="'trim'" :x="getChartX" />
          <ChartAxis type="y" :tick-format="formatChartValue" :y="getChartMaxValue" />
          <ChartLine :color="getChartSeriesColor" :line-width="3" :x="getChartX" :y="chartYAccessors" />
          <ChartTooltip :horizontal-shift="8" />
          <ChartCrosshair
            :color="getChartSeriesColor"
            :hide-when-far-from-pointer="false"
            :template="componentToString(chartConfig, ChartTooltipContent, { labelFormatter: formatChartDate, valueFormatter: formatTooltipValue })"
            :x="getChartX"
            :y="chartYAccessors" />
        </ChartXYContainer>
      </ChartContainer>
    </div>
  </div>
</template>
