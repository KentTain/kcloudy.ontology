<script setup lang="ts">
/**
 * 资产 tab（服务详情系）：按 D4 核对结论走 fallback 路径——检索
 * queryFilter 无服务维度（仅 entityType/tag/owner/domain），按服务类型
 * 映射资产族逐族调既有 list 端点，服务 FQN 前缀前端过滤后合并，
 * 客户端分页 + 族类型过滤。行点击进通用详情路由。
 */
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";

import { Badge, Button, Pagination } from "@/components";
import { notifyError } from "@/framework/utils/feedback";
import { listEntities } from "@/ontology/api/shared/entityEngine";

/** 服务类型 → 资产族（collection → 通用详情路由 entityType 单数） */
const SERVICE_ASSET_FAMILIES: Record<
  string,
  { collection: string; entityType: string; label: string }[]
> = {
  databaseService: [{ collection: "databases", entityType: "database", label: "数据库" }],
  dashboardService: [{ collection: "dashboards", entityType: "dashboard", label: "看板" }],
  apiService: [
    { collection: "apiCollections", entityType: "apiCollection", label: "API 集合" },
    { collection: "apiEndpoints", entityType: "apiEndpoint", label: "API 端点" },
  ],
  messagingService: [{ collection: "topics", entityType: "topic", label: "主题" }],
  pipelineService: [{ collection: "pipelines", entityType: "pipeline", label: "数据采集任务" }],
  storageService: [{ collection: "containers", entityType: "container", label: "存储容器" }],
  mlmodelService: [{ collection: "mlmodels", entityType: "mlmodel", label: "机器学习模型" }],
};

const PAGE_SIZE = 10;

interface AssetRow {
  collection: string;
  entityType: string;
  familyLabel: string;
  name: string;
  displayName?: string;
  fullyQualifiedName: string;
}

const props = defineProps<{
  entityType: string;
  fqn: string;
  entity: Record<string, unknown>;
}>();

const loading = ref(true);
const failed = ref(false);
const rows = ref<AssetRow[]>([]);
const activeFamily = ref("");
const page = ref(1);

const families = computed(() => SERVICE_ASSET_FAMILIES[props.entityType] ?? []);
const prefix = computed(() => `${props.fqn}.`);

async function loadAssets() {
  const results = await Promise.allSettled(
    families.value.map(async (family) => ({
      family,
      items: await listEntities(family.collection),
    }))
  );
  const collected: AssetRow[] = [];
  let rejected = 0;
  for (const result of results) {
    if (result.status === "rejected") {
      rejected += 1;
      continue;
    }
    const { family, items } = result.value;
    for (const item of items) {
      if (!item.fullyQualifiedName?.startsWith(prefix.value)) continue;
      collected.push({
        collection: family.collection,
        entityType: family.entityType,
        familyLabel: family.label,
        name: item.name,
        displayName: item.displayName,
        fullyQualifiedName: item.fullyQualifiedName,
      });
    }
  }
  if (rejected === results.length && results.length > 0) {
    failed.value = true;
    notifyError("资产列表加载失败");
  }
  rows.value = collected.sort((a, b) => a.fullyQualifiedName.localeCompare(b.fullyQualifiedName));
  loading.value = false;
}

onMounted(loadAssets);

const familyOptions = computed(() =>
  families.value
    .map((family) => ({
      value: family.collection,
      label: family.label,
      count: rows.value.filter((row) => row.collection === family.collection).length,
    }))
    .filter((option) => option.count > 0)
);

const filteredRows = computed(() =>
  activeFamily.value
    ? rows.value.filter((row) => row.collection === activeFamily.value)
    : rows.value
);

const pagedRows = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE;
  return filteredRows.value.slice(start, start + PAGE_SIZE);
});

function entityRoute(row: AssetRow): string {
  return `/ontology/entities/${row.entityType}/${encodeURIComponent(row.fullyQualifiedName)}`;
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="assets-tab">
    <div class="flex items-center justify-between border-b px-5 py-3 text-sm font-medium">
      <span>资产</span>
      <div v-if="familyOptions.length > 1" class="flex items-center gap-1">
        <Button
          variant="ghost"
          size="sm"
          :class="!activeFamily ? 'bg-muted' : ''"
          data-testid="assets-filter-all"
          @click="activeFamily = ''; page = 1"
        >
          全部
        </Button>
        <Button
          v-for="option in familyOptions"
          :key="option.value"
          variant="ghost"
          size="sm"
          :class="activeFamily === option.value ? 'bg-muted' : ''"
          :data-testid="`assets-filter-${option.value}`"
          @click="activeFamily = option.value; page = 1"
        >
          {{ option.label }}
        </Button>
      </div>
    </div>

    <div class="px-5 py-4">
      <p v-if="loading" class="text-sm text-muted-foreground">资产检索中…</p>

      <div v-else-if="failed && !rows.length" class="py-6 text-center" data-testid="assets-failed">
        <p class="text-sm text-muted-foreground">资产列表加载失败，请稍后重试</p>
        <Button variant="outline" size="sm" class="mt-3" @click="loading = true; failed = false; loadAssets()">
          重试
        </Button>
      </div>

      <p v-else-if="!rows.length" class="py-6 text-center text-sm text-muted-foreground" data-testid="assets-empty">
        该服务下暂无资产；可通过采集任务采集，或在数据探索中检索发现
      </p>

      <template v-else>
        <ul class="divide-y text-sm" data-testid="assets-list">
          <li
            v-for="row in pagedRows"
            :key="row.fullyQualifiedName"
            class="flex items-center justify-between gap-3 py-2"
            :data-testid="`asset-row-${row.name}`"
          >
            <div class="min-w-0">
              <RouterLink
                :to="entityRoute(row)"
                class="font-medium text-primary hover:underline"
                :data-testid="`asset-link-${row.name}`"
              >
                {{ row.displayName || row.name }}
              </RouterLink>
              <p class="truncate text-xs text-muted-foreground">{{ row.fullyQualifiedName }}</p>
            </div>
            <Badge variant="outline" class="h-6 shrink-0 px-2 leading-5 rounded-lg">
              {{ row.familyLabel }}
            </Badge>
          </li>
        </ul>
        <div v-if="filteredRows.length > PAGE_SIZE" class="mt-3 flex justify-end">
          <Pagination
            v-model:page="page"
            :total="filteredRows.length"
            :page-size="PAGE_SIZE"
          />
        </div>
      </template>
    </div>
  </div>
</template>
