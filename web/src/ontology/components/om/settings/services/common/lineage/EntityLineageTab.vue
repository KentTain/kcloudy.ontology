<script lang="ts" setup>
import { GitBranchIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";

import type {
  LineageConfig,
  LineagePlatformView,
  MetadataAsset,
  Metric,
  TableDetailEntity,
} from "@/ontology/api/om";
import LineageCanvas from "@/ontology/components/om/lineage/LineageCanvas.vue";
import LineageConfigDialog from "@/ontology/components/om/lineage/LineageConfigDialog.vue";
import LineageEdgeDrawer from "@/ontology/components/om/lineage/LineageEdgeDrawer.vue";
import LineageExportDialog from "@/ontology/components/om/lineage/LineageExportDialog.vue";
import LineageImpactTable from "@/ontology/components/om/lineage/LineageImpactTable.vue";
import LineageLayers from "@/ontology/components/om/lineage/LineageLayers.vue";
import LineageNodeDrawer from "@/ontology/components/om/lineage/LineageNodeDrawer.vue";
import {
  exportLineagePng,
  type LineageExportType,
} from "@/ontology/components/om/lineage/lineage-export";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import EntityLineageToolbar from "./EntityLineageToolbar.vue";

type LineageMode = "lineage" | "impact_analysis";
type LineageEntity = Pick<TableDetailEntity | Metric, "deleted" | "fullyQualifiedName" | "name">;
interface LineagePermissions {
  EditLineage: boolean;
  ViewAll: boolean;
}

const props = defineProps<{
  entity?: LineageEntity;
  entityType?: string;
  permissions: LineagePermissions;
  table?: TableDetailEntity;
}>();

const store = useMetadataLineageStore();
const lineageEntity = computed(() => props.entity ?? props.table);
const sourceEntityType = computed(() => props.entityType || "table");
const sourceEntityFqn = computed(
  () => lineageEntity.value?.fullyQualifiedName || lineageEntity.value?.name || ""
);
const entityDeleted = computed(() => Boolean(lineageEntity.value?.deleted));
const mode = ref<LineageMode>("lineage");
const currentEntityType = ref("table");
const currentEntityFqn = ref("");
const configOpen = ref(false);
const exportOpen = ref(false);
const exportLoading = ref(false);
const fullscreen = ref(false);
const impactSearchValue = ref("");
const impactTableRef = ref<InstanceType<typeof LineageImpactTable>>();
computed(() => currentEntityFqn.value || sourceEntityFqn.value || "-");

watch(
  () => [sourceEntityType.value, sourceEntityFqn.value] as const,
  (value) => {
    // 实体切换时退出上一实体的编辑会话：加载守卫会拦截新实体血缘，不退出会渲染旧实体编辑页
    if (store.isEditMode && store.entityFqn && store.entityFqn !== value[1]) {
      store.isEditMode = false;
      store.resetLineageEditState();
    }
    currentEntityType.value = value[0];
    currentEntityFqn.value = value[1];
  },
  { immediate: true }
);

watch(
  () => [
    currentEntityType.value,
    currentEntityFqn.value,
    props.permissions.ViewAll,
    entityDeleted.value,
  ],
  () => {
    if (
      props.permissions.ViewAll &&
      !entityDeleted.value &&
      currentEntityType.value &&
      currentEntityFqn.value
    ) {
      // 编辑态且血缘已是本实体（进入编辑前置加载完成），静默跳过避免守卫误报
      if (store.isEditMode && store.entityFqn === currentEntityFqn.value) {
        return;
      }
      void store.loadEntityLineage(currentEntityType.value, currentEntityFqn.value);
    }
  },
  { immediate: true }
);

async function refresh() {
  if (store.isEditMode) {
    toast.info("编辑态下暂不支持刷新，请先保存或取消");
    return;
  }
  if (
    !props.permissions.ViewAll ||
    entityDeleted.value ||
    !currentEntityType.value ||
    !currentEntityFqn.value
  ) {
    return;
  }

  if (mode.value === "impact_analysis") {
    impactTableRef.value?.refresh();
    return;
  }

  await store.loadEntityLineage(currentEntityType.value, currentEntityFqn.value);
}

async function saveLineage() {
  await store.saveLineageChanges();
}

async function cancelLineage() {
  await store.cancelLineageEditing();
}

async function selectEntity(asset: MetadataAsset) {
  const selectedEntityType = String(asset.entityType ?? asset.type ?? "");
  const selectedFqn = asset.fullyQualifiedName;
  if (!selectedEntityType || !selectedFqn) {
    toast.error("搜索结果缺少实体类型或路径");
    return;
  }

  currentEntityType.value = selectedEntityType;
  currentEntityFqn.value = selectedFqn;
  mode.value = "lineage";
}

async function changePlatformView(view: LineagePlatformView) {
  await store.loadEntityLineageByPlatformView(view);
}

async function saveConfig(config: LineageConfig) {
  store.updateConfig(config);
  configOpen.value = false;
  await refresh();
}

function currentIsoDate() {
  const date = new Date();
  const timezoneOffset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - timezoneOffset).toISOString().replace(/\.\d{3}Z$/, "");
}

function defaultExportFileName() {
  return `${currentEntityFqn.value || sourceEntityFqn.value || "lineage"}_${currentIsoDate()}`;
}

function openExportDialog() {
  if (store.nodes.length === 0) {
    toast.warning("当前没有可导出的血缘图");
    return;
  }

  exportOpen.value = true;
}

async function exportLineage(payload: { exportType: LineageExportType; fileName: string }) {
  if (payload.exportType !== "PNG") {
    return;
  }

  exportLoading.value = true;
  try {
    await exportLineagePng({
      fileName: payload.fileName,
      nodes: store.nodes,
    });
    exportOpen.value = false;
    toast.success("血缘关系图已导出");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "血缘关系图导出失败");
  } finally {
    exportLoading.value = false;
  }
}

function exportCsv() {
  if (mode.value === "impact_analysis") {
    void impactTableRef.value?.exportCsv();
    return;
  }

  void store.exportCsv();
}
</script>

<template>
  <section
    class="flex h-full min-h-96 flex-col gap-4 overflow-hidden"
    :class="fullscreen ? 'fixed inset-4 z-50 rounded-lg border bg-background shadow-xl' : ''">
    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-if="!permissions.ViewAll">
      <div class="grid max-w-md justify-items-center gap-2">
        <GitBranchIcon class="size-8 text-muted-foreground" />
        <h3 class="text-sm font-semibold">无血缘查看权限</h3>
        <p class="text-sm text-muted-foreground">当前用户没有查看完整实体信息的权限。</p>
      </div>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="entityDeleted">
      <div class="grid max-w-md justify-items-center gap-2">
        <GitBranchIcon class="size-8 text-muted-foreground" />
        <h3 class="text-sm font-semibold">已删除实体不可编辑血缘</h3>
        <p class="text-sm text-muted-foreground">当前实体已删除，血缘编辑能力已禁用。</p>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden bg-background" v-else>
      <EntityLineageToolbar
        class="px-0! pt-0!"
        v-model:mode="mode"
        v-model:impact-search-value="impactSearchValue"
        :deleted="entityDeleted"
        :disabled="!permissions.ViewAll || entityDeleted"
        :edit-access="permissions.EditLineage"
        :edit-mode="store.isEditMode"
        :fullscreen="fullscreen"
        @add-entity="store.openAddNodePanel"
        @cancel="cancelLineage"
        @config="configOpen = true"
        @export-csv="exportCsv"
        @export-png="openExportDialog"
        @fullscreen="fullscreen = !fullscreen"
        @refresh="refresh"
        @save="saveLineage"
        @select-entity="selectEntity"
        @toggle-edit="store.toggleEditMode" />

      <div class="min-h-0 flex-1 overflow-hidden pt-0">
        <LineageImpactTable
          v-if="mode === 'impact_analysis'"
          ref="impactTableRef"
          :entity-type="currentEntityType"
          :fqn="currentEntityFqn"
          :search-value="impactSearchValue" />
        <LineageCanvas v-else>
          <template #overlay>
            <LineageLayers @platform-view="changePlatformView" />
          </template>
        </LineageCanvas>
      </div>

      <LineageNodeDrawer />
      <LineageEdgeDrawer />
    </div>

    <LineageConfigDialog v-model:open="configOpen" :config="store.config" @save="saveConfig" />
    <LineageExportDialog v-model:open="exportOpen" :default-file-name="defaultExportFileName()" :loading="exportLoading" @export="exportLineage" />
  </section>
</template>
