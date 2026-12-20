<script lang="ts" setup>
import {
  DownloadIcon,
  Loader2Icon,
  Maximize2Icon,
  PlusIcon,
  RefreshCwIcon,
  SettingsIcon,
  SquarePenIcon,
  WorkflowIcon,
  XIcon,
} from "lucide-vue-next";
import { computed, onMounted, ref } from "vue";
import { UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
import type { MetadataAsset } from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import { type LineageEntityOption, useLineageEntitySearch } from "./use-lineage-entity-search";

const emit = defineEmits<{
  addEntity: [];
  cancel: [];
  config: [];
  exportPng: [];
  fkCandidates: [];
  fullscreen: [];
  refresh: [];
  save: [];
  selectEntity: [asset: MetadataAsset | null];
  toggleEdit: [];
}>();

const store = useMetadataLineageStore();
const metadataUser = useMetadataUserStore();
const selectedValue = ref<LineageEntityOption | null>(null);
const { hasMore, loadMore, loading, options, reset, search } = useLineageEntitySearch();

// 门禁语义与 EntityLineageTab 一致：管理员投影（isAdminUser）+ 实体血缘视图
const canEditLineage = computed(() => {
  if (!store.entityFqn || store.platformView !== "None" || store.isEditMode) {
    return false;
  }
  return isAdminUser(metadataUser.user);
});

function choose(value: LineageEntityOption | LineageEntityOption[] | null) {
  if (Array.isArray(value)) {
    return;
  }
  const hadSelection = Boolean(selectedValue.value);
  selectedValue.value = value;
  const asset = value?.asset;
  // 挂载期空事件不回写路由，防 URL 深链接的 entityType/fqn 被剥回平台视图
  if (!asset && !hadSelection) {
    return;
  }
  emit("selectEntity", asset ?? null);
}

onMounted(() => reset());
</script>

<template>
  <div class="flex flex-col gap-3 bg-background px-5 py-3 lg:flex-row lg:items-center lg:justify-between">
    <UniversalSelect
      class="w-full lg:max-w-100"
      clearable
      empty-text="暂无可选实体"
      label-key="label"
      loading-text="实体加载中..."
      placeholder="搜索实体以查看血缘"
      value-key="value"
      :disabled="store.isEditMode"
      :has-more="hasMore"
      :loading="loading"
      :model-value="selectedValue"
      :options="options"
      @load-more="loadMore"
      @search="search"
      @update:model-value="choose">
      <template #option="{ option }">
        <div class="flex min-w-0 flex-col">
          <span class="truncate text-sm font-medium">{{ option.label }}</span>
          <span class="mt-0.5 truncate text-xs text-muted-foreground"> {{ option.entityType }} · {{ option.fqn }} </span>
        </div>
      </template>
    </UniversalSelect>

    <div class="flex flex-wrap items-center gap-2">
      <template v-if="store.isEditMode">
        <Button size="sm" type="button" variant="outline" @click="emit('addEntity')">
          <PlusIcon class="size-4" />
          添加实体
        </Button>
        <Button size="sm" type="button" :disabled="store.savingLineage" @click="emit('save')">
          <Loader2Icon class="size-4 animate-spin" v-if="store.savingLineage" />
          保存
        </Button>
        <Button size="sm" type="button" variant="outline" :disabled="store.savingLineage" @click="emit('cancel')">
          <XIcon class="size-4" />
          取消
        </Button>
      </template>
      <template v-else>
        <Button size="sm" type="button" variant="outline" @click="emit('refresh')">
          <RefreshCwIcon class="size-4" />
          刷新
        </Button>
        <Button size="sm" type="button" variant="outline" @click="emit('exportPng')">
          <DownloadIcon class="size-4" />
          导出图片
        </Button>
        <Button data-testid="lineage-fk-candidates" size="sm" type="button" variant="outline" @click="emit('fkCandidates')">
          <WorkflowIcon class="size-4" />
          外键候选
        </Button>
        <Button size="sm" type="button" variant="outline" @click="emit('config')">
          <SettingsIcon class="size-4" />
          配置
        </Button>
        <Button size="sm" type="button" variant="outline" @click="emit('fullscreen')">
          <Maximize2Icon class="size-4" />
          全屏
        </Button>
        <Button size="sm" type="button" variant="outline" v-if="canEditLineage" @click="emit('toggleEdit')">
          <SquarePenIcon class="size-4" />
          编辑
        </Button>
      </template>
    </div>
  </div>
</template>
