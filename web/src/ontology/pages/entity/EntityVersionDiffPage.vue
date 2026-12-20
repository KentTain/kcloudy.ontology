<script setup lang="ts">
/**
 * 版本对比页：消费 versions×2 端点，核心列 diff + payload JSON 深度 diff
 * 三色标注（增=绿/删=红/改=琥珀），任意两版本切换；未变更字段折叠。
 * 版本不存在时空态并回退版本列表。
 */

import { ArrowLeft } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { Button, Select } from "@/components";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import {
  getEntityByName,
  listEntityVersions,
  type OmEntityVersion,
} from "@/ontology/api/shared/entityEngine";
import { getEntityDetailConfig } from "@/ontology/config/entityDetailRegistry";
import { type DiffNode, type DiffStatus, diffSnapshots } from "@/ontology/utils/jsonDiff";

const route = useRoute();

const entityType = computed(() => String(route.params.entityType ?? ""));
const fqn = computed(() => String(route.params.fqn ?? ""));
const config = computed(() => getEntityDetailConfig(entityType.value));

const versions = ref<OmEntityVersion[]>([]);
const loading = ref(true);
const loadError = ref(false);

const baseVersion = ref<number>(Number(route.params.version ?? 0));
const compareVersion = ref<number>(0);

const versionRows = computed(() => [...versions.value].sort((a, b) => b.version - a.version));

const baseMissing = computed(
  () =>
    !loading.value &&
    !loadError.value &&
    !versionRows.value.some((row) => row.version === baseVersion.value)
);

const baseSnapshot = computed(
  () => versionRows.value.find((row) => row.version === baseVersion.value) ?? null
);
const compareSnapshot = computed(
  () => versionRows.value.find((row) => row.version === compareVersion.value) ?? null
);

const canDiff = computed(() => Boolean(baseSnapshot.value && compareSnapshot.value));

const diff = computed(() => {
  if (!canDiff.value) return { core: [], payload: [] as DiffNode[] };
  return diffSnapshots(
    compareSnapshot.value as Record<string, unknown>,
    baseSnapshot.value as Record<string, unknown>
  );
});

/** 未变更的顶层 payload 字段（折叠区） */
const unchangedKeys = computed(() =>
  diff.value.payload.filter((node) => node.status === "unchanged").map((node) => node.key)
);

function flattenLeaves(nodes: DiffNode[], out: DiffNode[] = []): DiffNode[] {
  for (const node of nodes) {
    if (node.status === "unchanged") continue;
    if (node.children?.length) {
      flattenLeaves(node.children, out);
    } else {
      out.push(node);
    }
  }
  return out;
}

const coreLeaves = computed(() => flattenLeaves(diff.value.core));
const payloadLeaves = computed(() => flattenLeaves(diff.value.payload));
const hasChanges = computed(() => coreLeaves.value.length + payloadLeaves.value.length > 0);

const STATUS_META: Record<DiffStatus, { label: string; badge: string; text: string }> = {
  added: { label: "新增", badge: "bg-emerald-500/10 text-emerald-600", text: "text-emerald-600" },
  removed: { label: "删除", badge: "bg-red-500/10 text-red-600", text: "text-red-600" },
  changed: { label: "修改", badge: "bg-amber-500/10 text-amber-600", text: "text-amber-600" },
  unchanged: { label: "未变", badge: "", text: "" },
};

function statusOf(node: DiffNode): DiffStatus {
  return node.status;
}

function formatJson(value: unknown): string {
  if (value === undefined) return "-";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

function versionOptions(): { label: string; value: number }[] {
  return versionRows.value.map((row) => ({ label: `v${row.version}`, value: row.version }));
}

function defaultCompareVersion(base: number): number {
  const candidates = versionRows.value.filter((row) => row.version < base);
  return candidates.length ? candidates[0].version : base;
}

onMounted(async () => {
  if (!config.value) {
    loadError.value = true;
    loading.value = false;
    return;
  }
  try {
    const entity = await getEntityByName(config.value.collection, fqn.value);
    versions.value = await listEntityVersions(config.value.collection, entity.id);
    // 请求版本不在快照列表时保持 baseMissing 空态（不静默替换版本）
    compareVersion.value = defaultCompareVersion(baseVersion.value);
  } catch (error) {
    loadError.value = true;
    notifyError(getErrorMessage(error, "版本列表加载失败"));
  } finally {
    loading.value = false;
  }
});
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-4 overflow-auto p-4">
    <!-- 顶部：返回 + 版本选择 -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2">
        <RouterLink :to="`/ontology/entities/${entityType}/${encodeURIComponent(fqn)}`">
          <Button variant="ghost" size="sm"><ArrowLeft class="mr-1 h-4 w-4" /> 返回详情</Button>
        </RouterLink>
        <h2 class="text-lg font-semibold" data-testid="diff-title">版本对比</h2>
      </div>
      <div class="flex items-center gap-2" data-testid="version-selectors">
        <span class="text-xs text-muted-foreground">对比</span>
        <Select
          :model-value="compareVersion"
          :options="versionOptions()"
          trigger-class="w-32"
          @update:model-value="(value) => (compareVersion = Number(value))"
        />
        <span class="text-xs text-muted-foreground">→</span>
        <Select
          :model-value="baseVersion"
          :options="versionOptions()"
          trigger-class="w-32"
          @update:model-value="(value) => (baseVersion = Number(value))"
        />
      </div>
    </div>

    <div v-if="loading" class="text-sm text-muted-foreground" data-testid="diff-loading">加载中...</div>

    <!-- 版本不存在：空态回退 -->
    <div
      v-else-if="baseMissing || loadError"
      class="flex flex-1 flex-col items-center justify-center gap-3 rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm py-16"
      data-testid="diff-missing"
    >
      <p class="text-sm text-muted-foreground">版本不存在或快照为空</p>
      <RouterLink :to="`/ontology/entities/${entityType}/${encodeURIComponent(fqn)}`">
        <Button variant="outline" size="sm">回退版本列表</Button>
      </RouterLink>
    </div>

    <template v-else-if="canDiff">
      <!-- 核心列差异 -->
      <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
        <div class="border-b px-5 py-3 text-sm font-medium">核心字段</div>
        <div class="px-5 py-3" data-testid="diff-core">
          <p v-if="!coreLeaves.length" class="text-sm text-muted-foreground">核心字段无差异</p>
          <div v-for="node in coreLeaves" :key="node.path" class="flex items-baseline gap-3 py-1 text-sm">
            <span
              class="inline-block rounded px-1.5 text-xs"
              :class="STATUS_META[statusOf(node)].badge"
            >
              {{ STATUS_META[statusOf(node)].label }}
            </span>
            <span class="font-mono text-xs">{{ node.key }}</span>
            <span class="text-muted-foreground">{{ formatJson(node.before) }}</span>
            <span class="text-muted-foreground">→</span>
            <span :class="STATUS_META[statusOf(node)].text">{{ formatJson(node.after) }}</span>
          </div>
        </div>
      </div>

      <!-- payload 深度差异 -->
      <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
        <div class="border-b px-5 py-3 text-sm font-medium">payload 差异</div>
        <div class="px-5 py-3" data-testid="diff-payload">
          <p v-if="!hasChanges" class="text-sm text-muted-foreground">两版本无差异</p>
          <div v-for="node in payloadLeaves" :key="node.path" class="flex items-baseline gap-3 py-1 text-sm">
            <span
              class="inline-block rounded px-1.5 text-xs"
              :class="STATUS_META[statusOf(node)].badge"
            >
              {{ STATUS_META[statusOf(node)].label }}
            </span>
            <span class="font-mono text-xs">{{ node.path }}</span>
            <span v-if="node.status !== 'added'" class="text-muted-foreground line-through">
              {{ formatJson(node.before) }}
            </span>
            <span v-if="node.status === 'changed'" class="text-muted-foreground">→</span>
            <span v-if="node.status !== 'removed'" :class="STATUS_META[statusOf(node)].text">
              {{ formatJson(node.after) }}
            </span>
          </div>

          <!-- 未变更字段折叠 -->
          <details v-if="unchangedKeys.length" class="mt-3">
            <summary class="cursor-pointer text-xs text-muted-foreground">
              未变更字段（{{ unchangedKeys.length }}）
            </summary>
            <div class="mt-2 flex flex-wrap gap-2">
              <span
                v-for="key in unchangedKeys"
                :key="key"
                class="rounded bg-muted px-2 py-0.5 font-mono text-xs text-muted-foreground"
              >
                {{ key }}
              </span>
            </div>
          </details>
        </div>
      </div>
    </template>
  </div>
</template>
