<script lang="ts" setup>
import { VisDonut, VisDonutSelectors, VisSingleContainer } from "@unovis/vue";
import { ChevronLeftIcon, ChevronRightIcon, PieChartIcon, SearchIcon } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import {
  type ChartConfig,
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  componentToString,
} from "@/components/ui/chart";
import {
  metadataClient,
  type TotalAssetsByDate,
  type TotalAssetsChartRawItem,
} from "@/ontology/api/om";
import MyDataEmptyState from "./MyDataEmptyState.vue";
import MyDataWidgetHeader from "./MyDataWidgetHeader.vue";
import MyDataWidgetShell from "./MyDataWidgetShell.vue";
import {
  chartPalette,
  formatEntityType,
  formatNumber,
  getMillisForPastDays,
  normalizeTotalAssets,
  type TotalAssetsRangeKey,
  totalAssetsRangeOptions,
} from "./my-data-utils";

interface TotalAssetDonutDatum {
  fill: string;
  label: string;
  name: string;
  seriesKey: string;
  value: number;
  [key: string]: number | string;
}

const router = useRouter();
const loading = ref(false);
const selectedRange = ref<TotalAssetsRangeKey>("last_7_days");
const dataByDate = ref<TotalAssetsByDate[]>([]);
const selectedDay = ref<number>();
const dateContainerRef = ref<HTMLElement | null>(null);
const showLeftDateAction = ref(false);
const showRightDateAction = ref(false);
let dateResizeObserver: ResizeObserver | undefined;
let dateUpdateFrame: number | undefined;

const selectedData = computed(
  () => dataByDate.value.find((item) => item.day === selectedDay.value) ?? dataByDate.value.at(-1)
);
const slices = computed(() =>
  Object.entries(selectedData.value?.values ?? {}).sort((left, right) => right[1] - left[1])
);
const donutData = computed<TotalAssetDonutDatum[]>(() => {
  if (!selectedData.value?.total || slices.value.length === 0) {
    return [
      {
        empty: 0,
        fill: "var(--muted)",
        label: "暂无资产",
        name: "empty",
        seriesKey: "empty",
        value: 1,
      },
    ];
  }

  return slices.value.map(([name, value], index) => {
    const seriesKey = `asset-${index}`;
    return {
      [seriesKey]: value,
      fill: chartPalette[index % chartPalette.length] ?? "#2563eb",
      label: formatEntityType(name),
      name,
      seriesKey,
      value,
    };
  });
});
const chartConfig = computed<ChartConfig>(() =>
  Object.fromEntries(
    donutData.value.map((item) => [
      item.seriesKey,
      {
        color: item.fill,
        label: item.label,
      },
    ])
  )
);

function getDonutValue(item: TotalAssetDonutDatum): number {
  return item.value;
}

function getDonutColor(item: TotalAssetDonutDatum): string {
  return chartConfig.value[item.seriesKey]?.color ?? "#2563eb";
}

function updateDateScrollActions() {
  const container = dateContainerRef.value;

  if (!container) {
    showLeftDateAction.value = false;
    showRightDateAction.value = false;
    return;
  }

  const maxScrollLeft = container.scrollWidth - container.clientWidth;
  showLeftDateAction.value = container.scrollLeft > 1;
  showRightDateAction.value = container.scrollLeft < maxScrollLeft - 1;
}

function queueUpdateDateScrollActions() {
  if (dateUpdateFrame) window.cancelAnimationFrame(dateUpdateFrame);
  dateUpdateFrame = window.requestAnimationFrame(updateDateScrollActions);
}

function scrollDates(direction: "left" | "right") {
  const container = dateContainerRef.value;
  if (!container) return;

  container.scrollBy({
    behavior: "smooth",
    left: direction === "left" ? -180 : 180,
  });
}

async function loadChart() {
  loading.value = true;
  try {
    const days =
      totalAssetsRangeOptions.find((item) => item.value === selectedRange.value)?.days ?? 7;
    const response = await metadataClient.api.myData.getTotalDataAssetsChart({
      end: Date.now(),
      start: getMillisForPastDays(days),
    });
    dataByDate.value = normalizeTotalAssets((response.results ?? []) as TotalAssetsChartRawItem[]);
    selectedDay.value = dataByDate.value.at(-1)?.day;
    void nextTick(queueUpdateDateScrollActions);
  } catch (error) {
    dataByDate.value = [];
    selectedDay.value = undefined;
    toast.error(error instanceof Error ? error.message : "所有数据资产加载失败");
  } finally {
    loading.value = false;
  }
}

function handleRangeChange(value: string) {
  selectedRange.value = value as TotalAssetsRangeKey;
}

watch(selectedRange, loadChart);
watch(
  () => dataByDate.value.length,
  () => void nextTick(queueUpdateDateScrollActions)
);

onMounted(() => {
  void loadChart();

  void nextTick(() => {
    queueUpdateDateScrollActions();

    if (dateContainerRef.value && typeof ResizeObserver !== "undefined") {
      dateResizeObserver = new ResizeObserver(queueUpdateDateScrollActions);
      dateResizeObserver.observe(dateContainerRef.value);
      return;
    }

    window.addEventListener("resize", queueUpdateDateScrollActions);
  });
});

onBeforeUnmount(() => {
  dateResizeObserver?.disconnect();
  window.removeEventListener("resize", queueUpdateDateScrollActions);

  if (dateUpdateFrame) window.cancelAnimationFrame(dateUpdateFrame);
});
</script>

<template>
  <MyDataWidgetShell :loading="loading">
    <template #header>
      <MyDataWidgetHeader
        title="所有数据资产"
        :icon="PieChartIcon"
        :options="totalAssetsRangeOptions"
        :selected="selectedRange"
        @sort-change="handleRangeChange"
        @title-click="router.push('/ontology/overview')" />
    </template>

    <div class="flex min-h-0 flex-1 flex-col overflow-y-auto p-4 gap-5" v-if="selectedData">
      <div class="flex items-center justify-center">
        <ChartContainer
          class="size-44 aspect-square shrink-0"
          :config="chartConfig"
          :style="{
            '--vis-donut-central-label-font-size': 'var(--text-2xl)',
            '--vis-donut-central-label-font-weight': 'var(--font-weight-semibold)',
            '--vis-donut-central-label-text-color': 'var(--foreground)',
            '--vis-donut-central-sub-label-text-color': 'var(--muted-foreground)',
          }">
          <VisSingleContainer :data="donutData" :margin="{ bottom: 8, top: 8 }">
            <VisDonut
              central-sub-label="总资产"
              :arc-width="32"
              :central-label="formatNumber(selectedData.total)"
              :central-label-offset-y="8"
              :color="getDonutColor"
              :value="getDonutValue" />
            <ChartTooltip
              :triggers="{
                [VisDonutSelectors.segment]: componentToString(chartConfig, ChartTooltipContent, { hideLabel: true })!,
              }" />
          </VisSingleContainer>
        </ChartContainer>
      </div>

      <div class="mt-4 flex flex-wrap gap-2 justify-center">
        <div class="inline-flex max-w-[180px] items-center gap-2 text-xs sm:max-w-[220px]" v-for="([ name, value ], index) in slices" :key="name">
          <span class="size-2 rounded-full" :style="{ backgroundColor: chartPalette[index % chartPalette.length] }"></span>
          <span class="min-w-0 truncate">{{ formatEntityType(name) }}</span>
          <span class="font-medium">{{ formatNumber(value) }}</span>
        </div>
      </div>
    </div>

    <MyDataEmptyState
      action-label="探索资产"
      description="没有 TotalDataAssets 洞察数据可展示。"
      title="暂无数据资产统计"
      v-else
      :icon="SearchIcon"
      @action="router.push('/ontology/explore')" />

    <template v-if="selectedData" #footer>
      <div class="total-assets-date-menu relative min-w-0 border-t px-4 py-3">
        <div class="total-assets-date-menu__mask total-assets-date-menu__mask--left" v-if="showLeftDateAction">
          <button aria-label="向左滚动日期" class="total-assets-date-menu__action ml-1" title="向左滚动日期" type="button" @click="scrollDates('left')">
            <ChevronLeftIcon class="size-3.5" />
          </button>
        </div>

        <div
          class="total-assets-date-menu__nav flex min-w-0 items-center gap-2 overflow-x-auto scroll-smooth px-1"
          ref="dateContainerRef"
          @scroll="updateDateScrollActions">
          <button
            class="h-8 shrink-0 rounded-md px-3 text-xs font-medium text-muted-foreground transition-colors hover:bg-primary hover:text-primary-foreground"
            type="button"
            v-for="item in dataByDate"
            :key="item.day"
            :class="item.day === selectedDay ? 'bg-primary text-primary-foreground' : 'bg-muted/50'"
            @click="selectedDay = item.day">
            {{ item.dayLabel }}
          </button>
        </div>

        <div class="total-assets-date-menu__mask total-assets-date-menu__mask--right" v-if="showRightDateAction">
          <button aria-label="向右滚动日期" class="total-assets-date-menu__action mr-1" title="向右滚动日期" type="button" @click="scrollDates('right')">
            <ChevronRightIcon class="size-3.5" />
          </button>
        </div>
      </div>
    </template>
  </MyDataWidgetShell>
</template>

<style lang="less" scoped>
.total-assets-date-menu {
  isolation: isolate;
}

.total-assets-date-menu__nav {
  scrollbar-width: none;

  &::-webkit-scrollbar {
    display: none;
  }
}

.total-assets-date-menu__mask {
  position: absolute;
  top: 0;
  bottom: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  width: 48px;
  pointer-events: none;
}

.total-assets-date-menu__mask--left {
  left: 0;
  justify-content: flex-start;
  background: linear-gradient(to right, var(--background) 0%, transparent 100%);
}

.total-assets-date-menu__mask--right {
  right: 0;
  justify-content: flex-end;
  background: linear-gradient(to left, var(--background) 0%, transparent 100%);
}

.total-assets-date-menu__action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  color: var(--foreground);
  pointer-events: auto;
  background: var(--background);
  border: 1px solid var(--border);
  border-radius: 9999px;
  box-shadow: 0 1px 4px rgb(0 0 0 / 8%);
  transition:
    color 0.2s ease,
    box-shadow 0.2s ease,
    background-color 0.2s ease;

  &:hover {
    color: var(--primary);
    box-shadow: 0 4px 12px rgb(0 0 0 / 12%);
  }
}
</style>
