<script lang="ts" setup>
/**
 * 通用资产节点嵌入面板（连接库右内容区，CR-20261111-02）
 *
 * v2 资产族（topic/pipeline/mlmodel/container/searchIndex/chart/file…）
 * 的树内详情轻面板：实体概要（名称/FQN/描述/owner/标签/服务引用）+
 * 「整页打开」跳通用实体详情路由（/ontology/entities/{detailType}/{fqn}）。
 * 专属详情能力（血缘/契约/活动流等）在整页详情内，不在此重复。
 */
import { AlertTriangleIcon, ExternalLinkIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { Badge, type DescriptionItem, DescriptionList } from "@/components";
import { Button } from "@/components/ui/button";
import { getEntityByName, type OmEntityDetail } from "@/ontology/api/shared/entityEngine";
import { assetChainStep } from "@/ontology/components/om/settings/services/connection-type-registry";

const props = defineProps<{
  /** 后端实体类型（树节点 kind） */
  entityType: string;
  fqn: string;
}>();

const router = useRouter();
const loading = ref(false);
const errorMessage = ref("");
const entity = ref<OmEntityDetail>();

const step = computed(() => assetChainStep(props.entityType));
const detailType = computed(() => step.value?.detailType ?? props.entityType);
const displayName = computed(
  () =>
    (entity.value as { displayName?: string } | undefined)?.displayName ||
    entity.value?.name ||
    props.fqn
);
const serviceRef = computed(
  () =>
    (entity.value?.service as { fullyQualifiedName?: string; name?: string } | undefined)
      ?.fullyQualifiedName || (entity.value?.service as { name?: string } | undefined)?.name
);
const tagLabels = computed(() =>
  ((entity.value?.tags as Array<{ tagFQN?: string }> | undefined) ?? [])
    .map((tag) => tag.tagFQN)
    .filter(Boolean)
);
const ownerName = computed(() =>
  (entity.value?.owners as Array<{ displayName?: string; name?: string }> | undefined)
    ?.map((owner) => owner.displayName || owner.name)
    .filter(Boolean)
    .join(", ")
);

const descriptionItems = computed<DescriptionItem[]>(() => [
  { label: "FQN", value: entity.value?.fullyQualifiedName || props.fqn },
  { label: "服务", value: serviceRef.value || "-" },
  { label: "所有者", value: ownerName.value || "-" },
  { label: "描述", value: entity.value?.description || "-" },
]);

watch(
  () => [props.entityType, props.fqn] as const,
  () => {
    void loadEntity();
  },
  { immediate: true }
);

async function loadEntity() {
  const collection = step.value?.collection;
  if (!collection || !props.fqn) {
    errorMessage.value = "资产类型或路径不合法";
    entity.value = undefined;
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    entity.value = await getEntityByName(collection, props.fqn);
  } catch (error) {
    entity.value = undefined;
    errorMessage.value = error instanceof Error ? error.message : "资产详情加载失败";
  } finally {
    loading.value = false;
  }
}

function openFullPage() {
  void router.push(`/ontology/entities/${detailType.value}/${encodeURIComponent(props.fqn)}`);
}
</script>

<template>
  <div class="flex h-full min-h-0 flex-col overflow-hidden">
    <div class="flex shrink-0 items-start justify-between gap-3 border-b px-4 pb-3 pt-4">
      <div class="min-w-0">
        <h1 class="truncate text-base font-semibold">{{ displayName }}</h1>
        <p class="mt-0.5 truncate text-xs text-muted-foreground">{{ step?.label }} · {{ props.fqn }}</p>
      </div>
      <Button size="sm" variant="outline" data-testid="asset-open-full-page" @click="openFullPage">
        <ExternalLinkIcon class="size-4" />
        整页打开
      </Button>
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorMessage.includes('403')" />
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
        <h2 class="mt-3 text-base font-semibold">资产详情加载失败</h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="min-h-0 flex-1 overflow-y-auto px-4 py-4" v-else-if="entity">
      <div class="flex flex-wrap items-center gap-1.5" v-if="tagLabels.length">
        <Badge v-for="tag in tagLabels" :key="tag" variant="secondary">{{ tag }}</Badge>
      </div>
      <DescriptionList class="mt-3" :items="descriptionItems" />
      <div class="mt-4 rounded-md border border-dashed p-4 text-sm text-muted-foreground">
        该资产的完整详情（血缘/契约/活动流/画像等能力）在整页详情内；可点右上角「整页打开」前往。
      </div>
    </div>
  </div>
</template>
