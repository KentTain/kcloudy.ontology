<script lang="ts" setup>
import { ChevronDownIcon, PlusIcon } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { type DataProduct, type DataProductPort, metadataClient } from "@/ontology/api/om";
import AssetSelectionModal from "@/ontology/components/om/asset-manager/AssetSelectionModal.vue";
import type { AssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-types";
import {
  assetToEntityReference,
  getAssetDetailRoute,
  normalizeAssetRecord,
} from "@/ontology/components/om/asset-manager/asset-manager-utils";
import DataProductPortsLineage from "./DataProductPortsLineage.vue";
import DataProductPortsList from "./DataProductPortsList.vue";
import { buildDataProductAssetRelationFilter } from "./data-product-detail-types";

const props = defineProps<{
  assetCount: number;
  canEdit: boolean;
  dataProduct: DataProduct;
  dataProductFqn: string;
  refreshKey?: number;
}>();

const emit = defineEmits<{
  "count-change": [counts: { input: number; output: number }];
  error: [error: unknown];
  refresh: [];
}>();

type PortKind = "input" | "output";

const router = useRouter();
const lineageExpanded = ref(false);
const inputExpanded = ref(true);
const outputExpanded = ref(true);
const lineageFullscreen = ref(false);
const lineageLoading = ref(false);
const lineageLoaded = ref(false);
const lineageInputPorts = ref<DataProductPort[]>([]);
const lineageOutputPorts = ref<DataProductPort[]>([]);
const inputCount = ref(0);
const outputCount = ref(0);
const countsLoaded = ref(false);
const listRefreshKey = ref(0);
const pickerOpen = ref(false);
const pickerKind = ref<PortKind>("input");
const pickerSubmitting = ref(false);
let portsController: AbortController | undefined;

const portPickerFilter = computed(() => buildDataProductAssetRelationFilter(props.dataProductFqn));

watch(
  () => [props.dataProductFqn, props.refreshKey] as const,
  () => {
    portsController?.abort();
    portsController = new AbortController();
    lineageLoaded.value = false;
    lineageLoading.value = false;
    lineageInputPorts.value = [];
    lineageOutputPorts.value = [];
    inputCount.value = 0;
    outputCount.value = 0;
    countsLoaded.value = false;
    listRefreshKey.value += 1;
    void loadCounts(portsController.signal);
    if (lineageExpanded.value) {
      void loadLineage(portsController.signal);
    }
  },
  { immediate: true }
);

watch(lineageExpanded, (expanded) => {
  if (expanded && !lineageLoaded.value) {
    void loadLineage(portsController?.signal);
  }
});

async function loadCounts(signal?: AbortSignal) {
  const requestedFqn = props.dataProductFqn;
  countsLoaded.value = false;
  if (!requestedFqn) {
    inputCount.value = 0;
    outputCount.value = 0;
    emitCounts();
    countsLoaded.value = true;
    return;
  }

  try {
    const response = await metadataClient.api.dataProduct.getDataProductPortsView(requestedFqn, {
      inputLimit: 1,
      outputLimit: 1,
      signal,
    });
    if (signal?.aborted || requestedFqn !== props.dataProductFqn) {
      return;
    }
    inputCount.value = response.inputPorts?.paging?.total ?? 0;
    outputCount.value = response.outputPorts?.paging?.total ?? 0;
    emitCounts();
  } catch (error) {
    if (isAbortError(error)) {
      return;
    }
    emit("error", error);
    inputCount.value = 0;
    outputCount.value = 0;
    emitCounts();
  } finally {
    if (!signal?.aborted && requestedFqn === props.dataProductFqn) {
      countsLoaded.value = true;
    }
  }
}

async function loadLineage(signal?: AbortSignal) {
  const requestedFqn = props.dataProductFqn;
  if (!requestedFqn || lineageLoaded.value) {
    return;
  }

  lineageLoading.value = true;
  try {
    const response = await metadataClient.api.dataProduct.getDataProductPortsView(requestedFqn, {
      fields: "owners,tags,domains,extension",
      inputLimit: 1000,
      inputOffset: 0,
      outputLimit: 1000,
      outputOffset: 0,
      signal,
    });
    if (signal?.aborted || requestedFqn !== props.dataProductFqn) {
      return;
    }
    lineageInputPorts.value = response.inputPorts?.data ?? [];
    lineageOutputPorts.value = response.outputPorts?.data ?? [];
    inputCount.value = response.inputPorts?.paging?.total ?? 0;
    outputCount.value = response.outputPorts?.paging?.total ?? 0;
    lineageLoaded.value = true;
    emitCounts();
  } catch (error) {
    if (isAbortError(error)) {
      return;
    }
    emit("error", error);
  } finally {
    if (!signal?.aborted && requestedFqn === props.dataProductFqn) {
      lineageLoading.value = false;
    }
  }
}

function emitCounts() {
  emit("count-change", {
    input: inputCount.value,
    output: outputCount.value,
  });
}

function openPicker(kind: PortKind) {
  if (!canAddPort(kind)) {
    if (kind === "output" && props.assetCount === 0) {
      toast.info("请先为数据产品添加资产，再配置输出端口");
    }
    return;
  }
  pickerKind.value = kind;
  pickerOpen.value = true;
}

function canAddPort(kind: PortKind) {
  return (
    props.canEdit &&
    Boolean(props.dataProductFqn) &&
    !props.dataProduct.deleted &&
    (kind === "input" || props.assetCount > 0)
  );
}

function handlePortClick(port: DataProductPort) {
  const detailRoute = getAssetDetailRoute(portAsAssetRecord(port));
  if (detailRoute) {
    void router.push(detailRoute);
    return;
  }
  toast.info("当前端口没有可用的资产详情入口");
}

async function submitPorts(assets: Parameters<typeof assetToEntityReference>[0][]) {
  if (!assets.length || pickerSubmitting.value || !props.dataProductFqn) {
    return;
  }

  pickerSubmitting.value = true;
  try {
    const payload = {
      assets: assets.map(assetToEntityReference),
    };
    if (pickerKind.value === "input") {
      await metadataClient.api.dataProduct.addInputPortsToDataProduct(
        props.dataProductFqn,
        payload
      );
    } else {
      await metadataClient.api.dataProduct.addOutputPortsToDataProduct(
        props.dataProductFqn,
        payload
      );
    }
    toast.success(pickerKind.value === "input" ? "输入端口已添加" : "输出端口已添加");
    pickerOpen.value = false;
    await refreshPorts();
  } catch (error) {
    emit("error", error);
    toast.error(error instanceof Error ? error.message : "端口添加失败");
  } finally {
    pickerSubmitting.value = false;
  }
}

async function refreshPorts() {
  portsController?.abort();
  portsController = new AbortController();
  lineageLoaded.value = false;
  lineageInputPorts.value = [];
  lineageOutputPorts.value = [];
  listRefreshKey.value += 1;
  await loadCounts(portsController.signal);
  emit("refresh");
  if (lineageExpanded.value) {
    await loadLineage(portsController.signal);
  }
}

function handleListLoaded(kind: PortKind, total: number) {
  if (kind === "input") {
    inputCount.value = total;
  } else {
    outputCount.value = total;
  }
  emitCounts();
}

onBeforeUnmount(() => {
  portsController?.abort();
});

function portAsAssetRecord(port: DataProductPort): AssetRecord {
  const entityType = port.entityType || port.type || "table";
  const name = port.name || port.displayName || port.fullyQualifiedName || port.id || "";

  return normalizeAssetRecord({
    ...port,
    entityType,
    fullyQualifiedName: port.fullyQualifiedName || name,
    id: port.id || port.fullyQualifiedName || name,
    name,
    owners: port.owners,
    tags: port.tags,
  } as never);
}

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}
</script>

<template>
  <section class="flex min-h-0 flex-1 flex-col gap-4">
    <Collapsible class="shrink-0 border rounded-md" v-model:open="lineageExpanded">
      <div class="flex items-center justify-between gap-3 flex-1">
        <CollapsibleTrigger as-child class="w-full cursor-pointer">
          <div class="flex items-center justify-start gap-2 px-4 py-3">
            <ChevronDownIcon class="size-4 transition-transform" :class="lineageExpanded ? 'rotate-180' : ''" />
            <span class="truncate text-sm font-medium">端口血缘</span>
            <span class="text-xs text-muted-foreground" v-if="!lineageExpanded"> (输入 {{ inputCount }}，输出 {{ outputCount }}) </span>
          </div>
        </CollapsibleTrigger>
      </div>
      <CollapsibleContent>
        <DataProductPortsLineage
          v-model:fullscreen="lineageFullscreen"
          :asset-count="assetCount"
          :data-product="dataProduct"
          :input-ports="lineageInputPorts"
          :loading="lineageLoading"
          :output-ports="lineageOutputPorts"
          @node-click="handlePortClick" />
      </CollapsibleContent>
    </Collapsible>

    <div class="grid min-h-0 flex-1 gap-4 xl:grid-cols-1">
      <Collapsible class="shrink-0 border rounded-md" v-model:open="inputExpanded">
        <div class="flex items-center justify-between gap-3 flex-1 px-4 py-3">
          <CollapsibleTrigger as-child class="w-full cursor-pointer">
            <div class="flex items-center justify-start gap-2">
              <ChevronDownIcon class="size-4 transition-transform" :class="inputExpanded ? 'rotate-180' : ''" />
              <span class="truncate text-sm font-medium">输入端口</span>
              <span class="text-xs text-muted-foreground">{{ inputCount }}</span>
            </div>
          </CollapsibleTrigger>
          <Button
            size="sm"
            type="button"
            variant="default"
            v-if="canEdit && inputExpanded && inputCount > 0"
            :disabled="!canAddPort('input')"
            @click="openPicker('input')">
            <PlusIcon class="size-4" />
            添加
          </Button>
        </div>
        <CollapsibleContent class="p-4 pt-0" v-if="inputExpanded">
          <div
            class="flex min-h-48 flex-col items-center justify-center rounded-md border border-dashed p-6 text-center"
            v-if="countsLoaded && inputCount === 0">
            <h3 class="text-sm font-semibold">暂无输入端口</h3>
            <p class="mt-1 text-xs text-muted-foreground">为数据产品配置可消费的输入资产。</p>
            <Button class="mt-3" size="sm" type="button" v-if="canEdit" @click="openPicker('input')">
              <PlusIcon class="size-4" />
              添加输入端口
            </Button>
          </div>
          <DataProductPortsList
            port-type="input"
            v-else
            :can-edit="canEdit"
            :data-product-fqn="dataProductFqn"
            :refresh-key="listRefreshKey"
            @loaded="handleListLoaded('input', $event)"
            @removed="refreshPorts" />
        </CollapsibleContent>
      </Collapsible>

      <Collapsible class="shrink-0 border rounded-md" v-model:open="outputExpanded">
        <div class="flex items-center justify-between gap-3 flex-1 px-4 py-3">
          <CollapsibleTrigger as-child class="w-full cursor-pointer">
            <div class="flex items-center justify-start gap-2">
              <ChevronDownIcon class="size-4 transition-transform" :class="outputExpanded ? 'rotate-180' : ''" />
              <span class="truncate text-sm font-medium">输出端口</span>
              <span class="text-xs text-muted-foreground">{{ outputCount }}</span>
            </div>
          </CollapsibleTrigger>
          <Button
            size="sm"
            type="button"
            variant="default"
            v-if="canEdit && outputExpanded && outputCount > 0"
            :disabled="!canAddPort('output')"
            @click="openPicker('output')">
            <PlusIcon class="size-4" />
            添加
          </Button>
        </div>
        <CollapsibleContent class="p-4 pt-0" v-if="outputExpanded">
          <div
            class="flex min-h-48 flex-col items-center justify-center rounded-md border border-dashed p-6 text-center"
            v-if="countsLoaded && outputCount === 0">
            <h3 class="text-sm font-semibold">
              {{ assetCount === 0 ? "暂无可用输出端口资产" : "暂无输出端口" }}
            </h3>
            <p class="mt-1 text-xs text-muted-foreground">
              {{ assetCount === 0 ? "请先为数据产品添加资产，再配置输出端口。" : "从当前数据产品资产中选择输出端口。" }}
            </p>
            <Button class="mt-3" size="sm" type="button" v-if="canEdit && assetCount > 0" @click="openPicker('output')">
              <PlusIcon class="size-4" />
              添加输出端口
            </Button>
          </div>
          <DataProductPortsList
            port-type="output"
            v-else
            :can-edit="canEdit"
            :data-product-fqn="dataProductFqn"
            :refresh-key="listRefreshKey"
            @loaded="handleListLoaded('output', $event)"
            @removed="refreshPorts" />
        </CollapsibleContent>
      </Collapsible>
    </div>

    <AssetSelectionModal
      search-index="dataAsset"
      v-model:open="pickerOpen"
      :query-filter="pickerKind === 'output' ? portPickerFilter : undefined"
      :submitting="pickerSubmitting"
      :title="pickerKind === 'input' ? '添加输入端口' : '添加输出端口'"
      @submit="submitPorts" />
  </section>
</template>
