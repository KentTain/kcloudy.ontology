<script lang="ts" setup>
import { computed, onMounted, ref, watch } from "vue";
import { type LocationQueryRaw, useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import type { LineageConfig, LineagePlatformView, MetadataAsset } from "@/ontology/api/om";
import FkCandidateDrawer from "@/ontology/components/om/lineage/FkCandidateDrawer.vue";
import LineageCanvas from "@/ontology/components/om/lineage/LineageCanvas.vue";
import LineageConfigDialog from "@/ontology/components/om/lineage/LineageConfigDialog.vue";
import LineageEdgeDrawer from "@/ontology/components/om/lineage/LineageEdgeDrawer.vue";
import LineageExportDialog from "@/ontology/components/om/lineage/LineageExportDialog.vue";
import LineageImpactTable from "@/ontology/components/om/lineage/LineageImpactTable.vue";
import LineageLayers from "@/ontology/components/om/lineage/LineageLayers.vue";
import LineageNodeDrawer from "@/ontology/components/om/lineage/LineageNodeDrawer.vue";
import LineageToolbar from "@/ontology/components/om/lineage/LineageToolbar.vue";
import {
  exportLineagePng,
  type LineageExportType,
} from "@/ontology/components/om/lineage/lineage-export";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

const router = useRouter();
const route = useRoute();
const store = useMetadataLineageStore();
const configOpen = ref(false);
const exportOpen = ref(false);
const fkCandidatesOpen = ref(false);
const exportLoading = ref(false);
const entitySelectionOrigin = ref<{ hash: string; path: string; query: LocationQueryRaw }>();

const entityType = computed(() => readQueryString(route.query.entityType));
const entityFqn = computed(() => readQueryString(route.query.fqn));
const isPlatform = computed(() => !entityType.value || !entityFqn.value);
const isPlatformLineageContext = computed(
  () => isPlatform.value || readEntityPlatformView() !== "None"
);
const mode = computed(() => String(route.query.mode ?? "lineage"));
const fullscreen = computed(() => route.query.fullscreen === "true");
const title = computed(() => {
  const view = isPlatform.value
    ? store.platformView === "None"
      ? "Service"
      : store.platformView
    : readEntityPlatformView();
  const labels: Record<Exclude<LineagePlatformView, "None">, string> = {
    DataProduct: "DataProduct",
    Domain: "Domain",
    Service: "Service",
  };
  if (view !== "None") {
    return `${labels[view]} 血缘关系`;
  }

  return "血缘关系";
});

function readQueryString(value: unknown) {
  if (Array.isArray(value)) {
    return String(value[0] ?? "");
  }

  return String(value ?? "");
}

function readPlatformView(): LineagePlatformView {
  const value = String(route.query.platformView ?? "Service");
  return value === "Domain" || value === "DataProduct" ? value : "Service";
}

function readEntityPlatformView(): LineagePlatformView {
  const value = String(route.query.platformView ?? "None");
  return value === "Service" || value === "Domain" || value === "DataProduct" ? value : "None";
}

async function loadCurrent() {
  if (entityType.value && entityFqn.value) {
    await store.loadEntityLineage(entityType.value, entityFqn.value);
    const view = readEntityPlatformView();
    if (view !== "None") {
      await store.loadEntityLineageByPlatformView(view);
    }
    return;
  }

  await store.loadPlatformLineage(readPlatformView());
}

async function selectEntity(asset: MetadataAsset | null) {
  if (!asset) {
    const origin = entitySelectionOrigin.value;
    entitySelectionOrigin.value = undefined;
    if (origin) {
      await router.push(origin);
      return;
    }

    const query = { ...route.query };
    delete query.entityType;
    delete query.fqn;
    await router.push({ hash: route.hash, path: route.path, query });
    return;
  }

  const selectedEntityType = String(asset.entityType ?? asset.type ?? "");
  const selectedFqn = asset.fullyQualifiedName;
  if (!selectedEntityType || !selectedFqn) {
    toast.error("搜索结果缺少实体类型或路径");
    return;
  }
  entitySelectionOrigin.value ??= {
    hash: route.hash,
    path: route.path,
    query: { ...route.query },
  };
  await router.push({
    path: "/ontology/lineage",
    query: {
      ...route.query,
      entityType: selectedEntityType,
      fqn: selectedFqn,
      platformView: store.platformView === "None" ? undefined : store.platformView,
    },
  });
}

async function changePlatformView(view: LineagePlatformView) {
  if (isPlatform.value) {
    await router.replace({
      query: {
        ...route.query,
        platformView: view === "None" ? undefined : view,
      },
    });
    await store.loadPlatformLineage(view);
    return;
  }

  await router.replace({
    query: {
      ...route.query,
      platformView: view === "None" ? undefined : view,
    },
  });
  await store.loadEntityLineageByPlatformView(view);
}

async function saveConfig(config: LineageConfig) {
  store.updateConfig(config);
  configOpen.value = false;
  await loadCurrent();
}

async function refresh() {
  if (store.isEditMode) {
    toast.info("编辑态下暂不支持刷新，请先保存或取消");
    return;
  }
  await loadCurrent();
}

async function saveLineage() {
  await store.saveLineageChanges();
}

async function cancelLineage() {
  await store.cancelLineageEditing();
}

function toggleFullscreen() {
  router.replace({
    query: {
      ...route.query,
      fullscreen: fullscreen.value ? undefined : "true",
    },
  });
}

function currentIsoDate() {
  const date = new Date();
  const timezoneOffset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - timezoneOffset).toISOString().replace(/\.\d{3}Z$/, "");
}

function defaultExportFileName() {
  if (isPlatform.value) {
    return `lineage_${currentIsoDate()}`;
  }

  return `${entityFqn.value || "lineage"}_${currentIsoDate()}`;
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
    const message = error instanceof Error ? error.message : "血缘关系图导出失败";
    toast.error(message);
  } finally {
    exportLoading.value = false;
  }
}

watch(
  () => [entityType.value, entityFqn.value, route.query.platformView],
  () => {
    loadCurrent();
  }
);

onMounted(loadCurrent);
</script>

<template>
  <main :class="fullscreen ? 'fixed inset-0 z-50 bg-background' : 'relative h-full min-h-0 flex-1 overflow-hidden bg-muted/60'">
    <div class="flex h-full min-h-0 flex-col">
      <section class="shrink-0 bg-background px-5 py-4 pb-0">
        <div class="flex flex-col gap-1">
          <h1 class="text-xl font-semibold">{{ title }}</h1>
          <p class="text-sm text-muted-foreground">查看平台级数据资产关系，或以指定实体为中心分析上下游依赖和影响范围。</p>
        </div>
      </section>

      <section class="relative flex min-h-0 flex-1 flex-col overflow-hidden bg-background">
        <LineageToolbar
          @add-entity="store.openAddNodePanel"
          @cancel="cancelLineage"
          @config="configOpen = true"
          @export-png="openExportDialog"
          @fk-candidates="fkCandidatesOpen = true"
          @fullscreen="toggleFullscreen"
          @refresh="refresh"
          @save="saveLineage"
          @select-entity="selectEntity"
          @toggle-edit="store.toggleEditMode" />

        <div class="relative min-h-0 flex-1 p-4 pt-0">
          <div class="h-full overflow-auto" v-if="mode === 'impact_analysis' && !isPlatform">
            <LineageImpactTable />
          </div>
          <template v-else>
            <LineageCanvas>
              <template #overlay>
                <LineageLayers :is-platform-lineage="isPlatformLineageContext" @platform-view="changePlatformView" />
              </template>
            </LineageCanvas>
            <LineageNodeDrawer />
            <LineageEdgeDrawer />
          </template>
        </div>
      </section>
    </div>

    <LineageConfigDialog v-model:open="configOpen" :config="store.config" @save="saveConfig" />
    <LineageExportDialog v-model:open="exportOpen" :default-file-name="defaultExportFileName()" :loading="exportLoading" @export="exportLineage" />
    <FkCandidateDrawer v-model:open="fkCandidatesOpen" @confirmed="loadCurrent" />
  </main>
</template>
