<script setup lang="ts">
/**
 * 画像 tab（table/databaseSchema）：profilerConfig 增删查 + table 专属画像展示。
 * C10 余项 B4（组 5）：列画像升级卡片网格（图表子组件：直方图/取值频次），
 * 日期范围窗口（DateInput ×2 → startTs/endTs epoch 毫秒，「最新」快捷清空），
 * 配置 JSON 编辑升级结构化弹窗（ProfilerConfigDialog）。
 */

import { computed, defineAsyncComponent, onMounted, ref, watch } from "vue";

import { Button, DateInput, Loading } from "@/components";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import {
  deleteProfilerConfig,
  getLatestTableProfile,
  getProfilerConfig,
  listColumnProfiles,
  PROFILER_CONFIG_SECTION,
  type ProfileEntry,
  putProfilerConfig,
} from "@/ontology/api/shared/entityDataPlane";
import type { OmEntityDetail } from "@/ontology/api/shared/entityEngine";
import ProfilerConfigDialog from "./ProfilerConfigDialog.vue";

// unovis 在 jsdom 挂不稳：图表子组件懒加载，测试经 vi.mock 桩替代（VueFlow 先例）
const ProfilerColumnChart = defineAsyncComponent(() => import("./ProfilerColumnChart.vue"));

const props = defineProps<{
  collection: string;
  entityType: string;
  entity: OmEntityDetail;
}>();

const section = computed(() => PROFILER_CONFIG_SECTION[props.entityType] ?? "");
const isTable = computed(() => props.entityType === "table");

const loading = ref(false);
const config = ref<Record<string, unknown> | null>(null);
const dialogOpen = ref(false);

const latestProfile = ref<ProfileEntry | null>(null);
const columnProfiles = ref<ProfileEntry[]>([]);
const rangeStart = ref<string | undefined>();
const rangeEnd = ref<string | undefined>();

/** 实体列清单（配置弹窗勾选用；columns 按 OM 行为内嵌 payload） */
const entityColumns = computed<string[]>(() => {
  const payload = (props.entity as { payload?: { columns?: { name?: string }[] } }).payload;
  return (payload?.columns ?? []).map((column) => column.name ?? "").filter(Boolean);
});

/** 列画像按列去重（首条=最新），逐列一张图表卡 */
const columnCards = computed(() => {
  const seen = new Set<string>();
  const cards: ProfileEntry[] = [];
  for (const entry of columnProfiles.value) {
    const key = entry.columnName ?? "";
    if (seen.has(key)) continue;
    seen.add(key);
    cards.push(entry);
  }
  return cards;
});

function rangeParams() {
  if (!rangeStart.value && !rangeEnd.value) return undefined;
  const range: { startTs?: number; endTs?: number } = {};
  if (rangeStart.value) {
    range.startTs = new Date(`${rangeStart.value}T00:00:00`).getTime();
  }
  if (rangeEnd.value) {
    range.endTs = new Date(`${rangeEnd.value}T23:59:59.999`).getTime();
  }
  return range;
}

async function loadAll() {
  loading.value = true;
  try {
    if (section.value) {
      config.value = await getProfilerConfig(props.collection, props.entity.id, section.value);
    }
    if (isTable.value) {
      await loadProfiles();
    }
  } catch (error) {
    notifyError(getErrorMessage(error, "画像加载失败"));
  } finally {
    loading.value = false;
  }
}

async function loadProfiles() {
  const [latest, columns] = await Promise.all([
    getLatestTableProfile(props.entity.fullyQualifiedName),
    listColumnProfiles(props.entity.fullyQualifiedName, 20, rangeParams()),
  ]);
  latestProfile.value = latest;
  columnProfiles.value = columns;
}

onMounted(loadAll);

// 日期范围变化即时重查列画像窗口
watch([rangeStart, rangeEnd], () => {
  if (!isTable.value) return;
  loadProfiles().catch((error) => notifyError(getErrorMessage(error, "画像加载失败")));
});

/** 「最新」快捷：清空范围回到无窗口（已空则直接重查） */
function clearRange() {
  if (!rangeStart.value && !rangeEnd.value) {
    loadProfiles().catch((error) => notifyError(getErrorMessage(error, "画像加载失败")));
    return;
  }
  rangeStart.value = undefined;
  rangeEnd.value = undefined;
}

async function onConfigSaved(body: Record<string, unknown>) {
  try {
    const updated = await putProfilerConfig(props.collection, props.entity.id, section.value, body);
    notifySuccess("profiler 配置已保存");
    config.value = (updated ?? body) as Record<string, unknown>;
    dialogOpen.value = false;
  } catch (error) {
    notifyError(getErrorMessage(error, "保存失败"));
  }
}

async function removeConfig() {
  if (!(await confirmAction({ title: "删除配置", description: "确定删除 profiler 配置？" }))) {
    return;
  }
  try {
    await deleteProfilerConfig(props.collection, props.entity.id, section.value);
    notifySuccess("profiler 配置已删除");
    config.value = null;
  } catch (error) {
    notifyError(getErrorMessage(error, "删除失败"));
  }
}

function profileMetrics(entry: ProfileEntry | null): { label: string; value: string }[] {
  if (!entry) return [];
  return Object.entries(entry)
    .filter(([key]) => key !== "profiledAt" && key !== "columnName")
    .map(([key, value]) => ({ label: key, value: String(value ?? "-") }));
}

function formatMetricValue(value: unknown): string {
  if (value === null || value === undefined) return "-";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}
</script>

<template>
  <div class="flex flex-col gap-4" data-testid="profiler-tab">
    <!-- 画像数据（table 专属） -->
    <div v-if="isTable" class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
      <div class="border-b px-5 py-3 text-sm font-medium">最新表画像</div>
      <div v-if="loading" class="px-5 py-4"><Loading /></div>
      <div v-else-if="latestProfile" class="px-5 py-4" data-testid="latest-profile">
        <p class="mb-2 text-xs text-muted-foreground">采集时间：{{ latestProfile.profiledAt ?? "-" }}</p>
        <dl class="grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
          <div v-for="metric in profileMetrics(latestProfile)" :key="metric.label" class="rounded-lg bg-muted/40 px-3 py-2">
            <dt class="text-xs text-muted-foreground">{{ metric.label }}</dt>
            <dd class="font-medium">{{ formatMetricValue(metric.value) }}</dd>
          </div>
        </dl>
      </div>
      <div v-else class="px-5 py-4 text-sm text-muted-foreground" data-testid="profile-empty">
        暂无画像数据
      </div>
    </div>

    <!-- 列画像卡片网格（table 专属，带日期范围窗口） -->
    <div v-if="isTable" class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3">
        <span class="text-sm font-medium">列画像（{{ columnCards.length }} 列）</span>
        <div class="flex flex-wrap items-center gap-2">
          <div data-testid="profiler-range-start">
            <DateInput v-model="rangeStart" placeholder="开始日期" class="w-36" />
          </div>
          <span class="text-xs text-muted-foreground">~</span>
          <div data-testid="profiler-range-end">
            <DateInput v-model="rangeEnd" placeholder="结束日期" class="w-36" />
          </div>
          <Button variant="outline" size="sm" data-testid="profiler-range-latest" @click="clearRange">
            最新
          </Button>
        </div>
      </div>
      <div class="px-5 py-4">
        <div v-if="loading" class="py-4"><Loading /></div>
        <div v-else-if="columnCards.length" class="grid gap-3 md:grid-cols-2" data-testid="column-profiles">
          <ProfilerColumnChart v-for="(card, index) in columnCards" :key="card.columnName ?? index" :profile="card" />
        </div>
        <p v-else class="py-2 text-sm text-muted-foreground" data-testid="column-profiles-empty">
          暂无列画像数据
        </p>
      </div>
    </div>

    <!-- profiler 配置 -->
    <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
      <div class="flex items-center justify-between border-b px-5 py-3">
        <span class="text-sm font-medium">Profiler 配置（{{ section }}）</span>
        <div class="flex items-center gap-2">
          <Button variant="outline" size="sm" data-testid="edit-profiler-config" @click="dialogOpen = true">
            {{ config ? "编辑" : "新建配置" }}
          </Button>
          <Button
            v-if="config"
            variant="ghost"
            size="sm"
            class="text-destructive"
            data-testid="delete-profiler-config"
            @click="removeConfig"
          >
            删除
          </Button>
        </div>
      </div>
      <div class="px-5 py-4">
        <pre v-if="config" class="overflow-auto rounded-lg bg-muted/40 p-3 text-xs" data-testid="profiler-config-view">{{ JSON.stringify(config, null, 2) }}</pre>
        <p v-else class="text-sm text-muted-foreground" data-testid="profiler-config-empty">暂无配置</p>
      </div>
    </div>

    <ProfilerConfigDialog
      :open="dialogOpen"
      :config="config"
      :columns="entityColumns"
      @update:open="dialogOpen = $event"
      @saved="onConfigSaved"
    />
  </div>
</template>
