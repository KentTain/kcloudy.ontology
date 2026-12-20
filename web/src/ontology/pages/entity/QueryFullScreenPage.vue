<script setup lang="ts">
/**
 * 查询全屏视图页（queries tab「全屏视图」跳转）：
 * 查询资产 SQL 大区展示 + 元数据摘要 + usage 引用列表。
 */

import { ArrowLeft, Copy } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { Badge, Button, type DescriptionItem, DescriptionList, Loading } from "@/components";
import { notifyError, notifySuccess } from "@/framework/utils/feedback";
import { getEntityByName, type OmEntityDetail } from "@/ontology/api/shared/entityEngine";

const route = useRoute();
const router = useRouter();

const fqn = computed(() => String(route.params.fqn ?? ""));
const entity = ref<OmEntityDetail | null>(null);
const loading = ref(false);
const missing = ref(false);

const sql = computed(() => String(entity.value?.query ?? entity.value?.sql ?? ""));
const usageRefs = computed<Record<string, unknown>[]>(() => {
  const raw = entity.value?.queryUsedIn;
  return Array.isArray(raw) ? (raw as Record<string, unknown>[]) : [];
});

async function loadQuery() {
  loading.value = true;
  try {
    entity.value = await getEntityByName("queries", fqn.value);
  } catch {
    missing.value = true;
  } finally {
    loading.value = false;
  }
}

onMounted(loadQuery);

async function copySql() {
  try {
    await navigator.clipboard.writeText(sql.value);
    notifySuccess("SQL 已复制");
  } catch {
    notifyError("复制失败，请手动选择文本");
  }
}

function goBack() {
  router.back();
}

const metaItems = computed<DescriptionItem[]>(() => {
  const detail = entity.value;
  if (!detail) return [];
  return [
    { label: "全限定名", value: detail.fullyQualifiedName },
    { label: "查询类型", value: String(detail.queryType ?? "-") },
    { label: "耗时", value: detail.duration != null ? `${detail.duration} ms` : "-" },
    { label: "描述", value: detail.description || "-" },
  ];
});

const usageLabels = computed(() =>
  usageRefs.value.map((ref) => String(ref.fullyQualifiedName ?? ref.id ?? "-"))
);
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-4 overflow-auto p-4" data-testid="query-fullscreen">
    <div class="flex items-center justify-between gap-3">
      <div class="flex items-center gap-2">
        <Button variant="ghost" size="sm" data-testid="query-back" @click="goBack">
          <ArrowLeft class="mr-1 h-4 w-4" /> 返回
        </Button>
        <Badge variant="outline" class="h-6 px-2 leading-5 rounded-lg">查询</Badge>
      </div>
      <Button v-if="sql" variant="outline" size="sm" data-testid="copy-sql" @click="copySql">
        <Copy class="mr-1 h-4 w-4" /> 复制 SQL
      </Button>
    </div>

    <div v-if="loading"><Loading /></div>

    <div v-else-if="missing || !entity" class="flex flex-1 flex-col items-center justify-center gap-3 rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm py-16" data-testid="query-missing">
      <p class="text-sm text-muted-foreground">查询不存在或暂无访问权限</p>
    </div>

    <template v-else>
      <div>
        <h2 class="text-xl font-semibold" data-testid="query-title">{{ entity.displayName || entity.name }}</h2>
      </div>

      <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
        <div class="border-b px-5 py-3 text-sm font-medium">SQL</div>
        <pre class="overflow-auto px-5 py-4 text-sm leading-6" data-testid="query-sql">{{ sql || "-" }}</pre>
      </div>

      <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
        <div class="border-b px-5 py-3 text-sm font-medium">元数据</div>
        <div class="px-5 py-4" data-testid="query-meta">
          <DescriptionList :items="metaItems" />
        </div>
      </div>

      <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
        <div class="border-b px-5 py-3 text-sm font-medium">使用位置（usage）</div>
        <div class="flex flex-wrap gap-2 px-5 py-4" data-testid="query-usage">
          <Badge v-for="label in usageLabels" :key="label" variant="secondary">{{ label }}</Badge>
          <span v-if="!usageLabels.length" class="text-sm text-muted-foreground">暂无使用记录</span>
        </div>
      </div>
    </template>
  </div>
</template>
