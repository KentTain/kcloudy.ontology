<script lang="ts" setup>
/**
 * 指标资产 Tab（appliedTo 边族面板，OM MetricResource 2.0.7 对齐）：
 * GET /metrics/{id}/assets 分页列表（方向/affectsHealth 标注 + q/direction 过滤）
 * + PUT /metrics/{fqn}/assets/add|remove 批量挂/摘。
 */
import { Loader2Icon, PlusIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  type Metric,
  type MetricAssetDirection,
  type MetricAssetItem,
  type MetricEntityRef,
  metadataClient,
} from "@/ontology/api/om";
import { metricDisplayName } from "./metric-detail-types";

const PAGE_SIZE = 20;

const ASSET_TYPE_OPTIONS = [
  { label: "数据表 (table)", value: "table" },
  { label: "主题 (topic)", value: "topic" },
  { label: "仪表盘 (dashboard)", value: "dashboard" },
  { label: "管线 (pipeline)", value: "pipeline" },
  { label: "容器 (container)", value: "container" },
  { label: "机器学习模型 (mlmodel)", value: "mlmodel" },
  { label: "存储过程 (storedProcedure)", value: "storedProcedure" },
];

const DIRECTION_OPTIONS = [
  { label: "上游", value: "upstream" },
  { label: "下游", value: "downstream" },
  { label: "未关联", value: "unrelated" },
];

const DIRECTION_LABELS = new Map(DIRECTION_OPTIONS.map((option) => [option.value, option.label]));

const props = defineProps<{
  canEdit: boolean;
  metric: Metric;
}>();

const loading = ref(false);
const items = ref<MetricAssetItem[]>([]);
const total = ref(0);
const offset = ref(0);
const searchDraft = ref("");
const searchQuery = ref("");
const directionFilter = ref<{ label: string; value: string } | null>(null);

const metricId = computed(() => props.metric.id);
const metricFqn = computed(() => props.metric.fullyQualifiedName || props.metric.name);
const addDialogOpen = ref(false);
const addLoading = ref(false);
const addAssetType = ref<{ label: string; value: string } | null>(ASSET_TYPE_OPTIONS[0]);
const addFqnDraft = ref("");

watch(
  metricId,
  () => {
    void loadAssets();
  },
  { immediate: true }
);

watch(searchQuery, () => {
  offset.value = 0;
  void loadAssets();
});

watch(directionFilter, () => {
  offset.value = 0;
  void loadAssets();
});

async function loadAssets() {
  if (!metricId.value) {
    return;
  }
  loading.value = true;
  try {
    const response = await metadataClient.api.metrics.listMetricAssets(metricId.value, {
      direction: directionFilter.value?.value as MetricAssetDirection | undefined,
      limit: PAGE_SIZE,
      offset: offset.value,
      q: searchQuery.value || undefined,
    });
    items.value = response.assets ?? [];
    total.value = response.paging?.total ?? items.value.length;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "挂接资产加载失败");
  } finally {
    loading.value = false;
  }
}

function applySearch() {
  searchQuery.value = searchDraft.value.trim();
}

function goPrevPage() {
  if (offset.value <= 0) {
    return;
  }
  offset.value = Math.max(0, offset.value - PAGE_SIZE);
  void loadAssets();
}

function goNextPage() {
  if (offset.value + PAGE_SIZE >= total.value) {
    return;
  }
  offset.value += PAGE_SIZE;
  void loadAssets();
}

function openAddDialog() {
  addAssetType.value = ASSET_TYPE_OPTIONS[0];
  addFqnDraft.value = "";
  addDialogOpen.value = true;
}

function parseFqnDraft(): string[] {
  return addFqnDraft.value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
}

async function submitAddAssets() {
  const assetType = addAssetType.value?.value;
  if (!assetType) {
    toast.error("请选择资产类型");
    return;
  }
  const fqns = parseFqnDraft();
  if (!fqns.length) {
    toast.error("请输入至少一个资产全限定名");
    return;
  }
  addLoading.value = true;
  try {
    const refs: MetricEntityRef[] = fqns.map((fqn) => ({
      fullyQualifiedName: fqn,
      id: "",
      name: fqn,
      type: assetType,
    }));
    const response = await metadataClient.api.metrics.addMetricAssets(metricFqn.value, refs);
    toast.success(`已挂接 ${response.success?.length ?? 0} 项资产`);
    addDialogOpen.value = false;
    offset.value = 0;
    await loadAssets();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "挂接资产失败");
  } finally {
    addLoading.value = false;
  }
}

function removeAsset(item: MetricAssetItem) {
  if (!props.canEdit) {
    return;
  }
  metadataClient.api.metrics
    .removeMetricAssets(metricFqn.value, [item.asset])
    .then(async (response) => {
      toast.success(`已摘除 ${response.success?.length ?? 0} 项资产`);
      await loadAssets();
    })
    .catch((error) => toast.error(error instanceof Error ? error.message : "摘除资产失败"));
}

function assetDisplayName(ref: MetricEntityRef) {
  return ref.displayName?.trim() || ref.name || ref.fullyQualifiedName;
}
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3">
    <div class="flex flex-wrap items-center gap-2">
      <Input
        v-model="searchDraft"
        class="w-64"
        data-testid="metric-asset-search"
        placeholder="搜索资产名称 / FQN"
        @keydown.enter="applySearch" />
      <Button size="sm" variant="outline" @click="applySearch">搜索</Button>
      <UniversalSelect
        clearable
        class="w-40"
        placeholder="全部方向"
        :model-value="directionFilter"
        :options="DIRECTION_OPTIONS"
        @update:model-value="(option) => (directionFilter = Array.isArray(option) ? null : option ?? null)" />
      <div class="ml-auto flex items-center gap-2">
        <span class="text-sm text-muted-foreground" data-testid="metric-asset-total">共 {{ total }} 项资产</span>
        <Button v-if="canEdit" size="sm" data-testid="metric-asset-add" @click="openAddDialog">
          <PlusIcon class="size-4" />
          挂接资产
        </Button>
      </div>
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div
      class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground"
      v-else-if="!items.length">
      暂无挂接资产，可点击「挂接资产」批量建立指标与数据资产的 appliedTo 关联。
    </div>

    <div class="min-h-0 flex-1 overflow-auto rounded-lg border" v-else>
      <Table data-testid="metric-assets-table">
        <TableHeader>
          <TableRow>
            <TableHead>资产</TableHead>
            <TableHead>类型</TableHead>
            <TableHead>血缘方向</TableHead>
            <TableHead>影响健康度</TableHead>
            <TableHead v-if="canEdit" class="w-20 text-right">操作</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="item in items" :key="item.asset.id || item.asset.fullyQualifiedName">
            <TableCell>
              <div class="flex flex-col">
                <span class="font-medium">{{ assetDisplayName(item.asset) }}</span>
                <span class="text-xs text-muted-foreground">{{ item.asset.fullyQualifiedName }}</span>
              </div>
            </TableCell>
            <TableCell>{{ item.asset.type }}</TableCell>
            <TableCell>
              <Badge variant="outline">{{ DIRECTION_LABELS.get(item.direction) ?? item.direction }}</Badge>
            </TableCell>
            <TableCell>
              <Badge v-if="item.affectsHealth" variant="secondary">影响健康度</Badge>
              <span v-else class="text-muted-foreground">-</span>
            </TableCell>
            <TableCell v-if="canEdit" class="text-right">
              <Button
                size="sm"
                variant="ghost"
                :data-testid="`metric-asset-remove-${item.asset.id || item.asset.fullyQualifiedName}`"
                @click="removeAsset(item)">
                摘除
              </Button>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>

    <div class="flex items-center justify-end gap-2" v-if="total > PAGE_SIZE">
      <Button size="sm" variant="outline" :disabled="offset <= 0" @click="goPrevPage">上一页</Button>
      <span class="text-sm text-muted-foreground">
        {{ offset + 1 }}-{{ Math.min(offset + PAGE_SIZE, total) }} / {{ total }}
      </span>
      <Button size="sm" variant="outline" :disabled="offset + PAGE_SIZE >= total" @click="goNextPage">下一页</Button>
    </div>

    <Dialog :open="addDialogOpen" @update:open="(value) => (addDialogOpen = value)">
      <DialogContent class="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>挂接资产</DialogTitle>
          <DialogDescription>
            批量为指标「{{ metricDisplayName(props.metric) }}」挂接数据资产（每行一个资产全限定名，重复挂接自动忽略）。
          </DialogDescription>
        </DialogHeader>
        <div class="grid gap-4 py-2">
          <div class="grid gap-2">
            <Label>资产类型</Label>
            <UniversalSelect
              placeholder="选择资产类型"
              :disabled="addLoading"
              :model-value="addAssetType"
              :options="ASSET_TYPE_OPTIONS"
              @update:model-value="(option) => (addAssetType = Array.isArray(option) ? null : option ?? null)" />
          </div>
          <div class="grid gap-2">
            <Label>资产全限定名</Label>
            <Textarea
              v-model="addFqnDraft"
              class="min-h-32 font-mono text-sm"
              :disabled="addLoading"
              placeholder="例如：&#10;service.database.schema.orders&#10;service.database.schema.customers" />
          </div>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" :disabled="addLoading" @click="addDialogOpen = false">取消</Button>
          <Button :disabled="addLoading" data-testid="metric-asset-add-confirm" @click="submitAddAssets">
            <Loader2Icon class="size-4 animate-spin" v-if="addLoading" />
            挂接
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </div>
</template>
