<template>
  <div class="flex h-full min-h-0 flex-col gap-4">
    <div class="flex items-center justify-between gap-2">
      <div>
        <h2 class="text-sm font-semibold">字段语义映射</h2>
        <p class="text-xs text-muted-foreground">
          将表字段映射到工作区本体属性；推荐按钮按确定性评分给出候选，采纳后以 DRAFT 落盘。
        </p>
      </div>
      <div v-if="canWrite" class="flex items-center gap-2">
        <Button
          v-if="tableFqn && columns.length > 0"
          size="sm"
          variant="outline"
          data-testid="semantic-suggest"
          @click="openSuggest"
        >
          <SparklesIcon class="size-4" />
          推荐
        </Button>
        <Button size="sm" data-testid="semantic-mapping-create" @click="openCreate">
          <PlusIcon class="size-4" />
          新建映射
        </Button>
      </div>
    </div>

    <div class="min-h-0 flex-1 overflow-y-auto rounded-md border">
      <Table data-testid="semantic-mapping-table">
        <TableHeader>
          <TableRow>
            <TableHead>源字段</TableHead>
            <TableHead>目标属性</TableHead>
            <TableHead class="w-24">状态</TableHead>
            <TableHead class="w-20 text-right">置信度</TableHead>
            <TableHead class="w-16 text-right">版本</TableHead>
            <TableHead class="w-24 text-right">操作</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-if="mappings.length === 0">
            <TableCell colspan="6" class="h-16 text-center text-muted-foreground">
              {{ loading ? "加载中..." : "暂无映射，点击「推荐」或「新建映射」开始" }}
            </TableCell>
          </TableRow>
          <TableRow v-for="item in mappings" :key="item.id">
            <TableCell class="font-medium">{{ item.sourceField }}</TableCell>
            <TableCell class="text-muted-foreground">{{ displayTarget(item) }}</TableCell>
            <TableCell>
              <StatusBadge
                :label="MAPPING_STATUS_META[item.status]?.label ?? item.status"
                :tone="MAPPING_STATUS_META[item.status]?.tone ?? 'secondary'"
                :description="MAPPING_STATUS_META[item.status]?.description" />
            </TableCell>
            <TableCell class="text-right text-muted-foreground">
              {{ item.confidence === null ? "—" : item.confidence.toFixed(2) }}
            </TableCell>
            <TableCell class="text-right text-muted-foreground">v{{ item.version }}</TableCell>
            <TableCell class="text-right">
              <RowActions :actions="rowActions(item)" />
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>

    <SemanticMappingFormDialog ref="formDialogRef" :property-options="properties" :table-fqn="tableFqn" @saved="refresh" />
    <SemanticMappingSuggestDialog ref="suggestDialogRef" :table-fqn="tableFqn" :columns="columns" @saved="refresh" />
    <MappingReviewDialog ref="reviewDialogRef" @reviewed="refresh" />
    <MappingDetailDrawer :can-write="canWrite" ref="detailDrawerRef" @edit="openEdit" />
  </div>
</template>

<script lang="ts" setup>
import { PencilIcon, PlusIcon, SparklesIcon } from "@lucide/vue";
import { computed, onMounted, ref, shallowRef } from "vue";
import { toast } from "vue-sonner";

import { RowActions, StatusBadge, type RowAction } from "@/components";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useUserStore } from "@/framework/stores";
import {
  deleteWorkspaceMapping,
  listWorkspaceMappings,
  type WorkspaceMapping,
} from "@/ontology/api/governance/workspaceMappings";
import {
  listWorkspaceProperties,
  type WorkspaceProperty,
} from "@/ontology/api/governance/workspaceModel";
import type { TableColumn } from "@/ontology/api/om/schemas/table";
import MappingDetailDrawer from "@/ontology/components/om/governance/ontology/MappingDetailDrawer.vue";
import MappingReviewDialog from "@/ontology/components/om/governance/ontology/MappingReviewDialog.vue";
import { MAPPING_STATUS_META } from "@/ontology/components/om/governance/ontology/mappingStatusMeta";
import SemanticMappingFormDialog from "@/ontology/components/om/governance/ontology/SemanticMappingFormDialog.vue";
import SemanticMappingSuggestDialog from "@/ontology/components/om/governance/ontology/SemanticMappingSuggestDialog.vue";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({ name: "SemanticMappingPanel" });

const props = withDefaults(
  defineProps<{
    /** 表 FQN：传入则按前缀过滤该表映射；缺省（console 全景页）显示当前应用全部映射 */
    tableFqn?: string;
    columns?: TableColumn[];
  }>(),
  { columns: () => [] }
);

const userStore = useUserStore();
const messageBox = useMessageBox();
const canWrite = computed(() => userStore.hasPermission("ontology:mapping:write"));

const mappings = ref<WorkspaceMapping[]>([]);
const properties = ref<WorkspaceProperty[]>([]);
const loading = ref(false);
const operatingIds = shallowRef(new Set<string>());
const formDialogRef = ref<InstanceType<typeof SemanticMappingFormDialog>>();
const suggestDialogRef = ref<InstanceType<typeof SemanticMappingSuggestDialog>>();
const reviewDialogRef = ref<InstanceType<typeof MappingReviewDialog>>();
const detailDrawerRef = ref<InstanceType<typeof MappingDetailDrawer>>();

/** 行操作按 canWrite 与状态裁剪：已采纳不显示采纳，已驳回不显示驳回 */
function rowActions(item: WorkspaceMapping): RowAction[] {
  const actions: RowAction[] = [
    {
      key: "detail",
      label: "查看详情",
      onClick: () => detailDrawerRef.value?.openDetail(item),
    },
  ];
  if (canWrite.value) {
    if (item.status !== "ACCEPTED") {
      actions.push({
        key: "accept",
        label: "采纳",
        onClick: () => reviewDialogRef.value?.openReview(item, "ACCEPTED"),
        disabled: operatingIds.value.has(item.id),
      });
    }
    if (item.status !== "REJECTED") {
      actions.push({
        key: "reject",
        label: "驳回",
        onClick: () => reviewDialogRef.value?.openReview(item, "REJECTED"),
        disabled: operatingIds.value.has(item.id),
      });
    }
    actions.push(
      {
        key: "edit",
        label: "编辑",
        icon: PencilIcon,
        onClick: () => openEdit(item),
        disabled: operatingIds.value.has(item.id),
      },
      {
        key: "delete",
        label: "删除",
        onClick: () => openDelete(item),
        disabled: operatingIds.value.has(item.id),
        variant: "destructive",
      }
    );
  }
  return actions;
}

function displayTarget(item: WorkspaceMapping): string {
  const matched = properties.value.find((option) => option.id === item.targetPropertyId);
  return matched ? matched.label : item.targetProperty;
}

async function refresh() {
  loading.value = true;
  try {
    const [allMappings, allProperties] = await Promise.all([
      listWorkspaceMappings(),
      properties.value.length ? Promise.resolve(properties.value) : listWorkspaceProperties(),
    ]);
    properties.value = allProperties;
    mappings.value = props.tableFqn
      ? allMappings.filter((item) => item.sourceField.startsWith(`${props.tableFqn}.`))
      : allMappings;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "映射列表加载失败");
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  formDialogRef.value?.openCreateDialog();
}

function openEdit(target: WorkspaceMapping) {
  formDialogRef.value?.openEditDialog(target);
}

function openSuggest() {
  suggestDialogRef.value?.openDialog();
}

function setOperating(id: string, operating: boolean) {
  const next = new Set(operatingIds.value);
  if (operating) {
    next.add(id);
  } else {
    next.delete(id);
  }
  operatingIds.value = next;
}

function openDelete(target: WorkspaceMapping) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void remove(target).finally(done);
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确定删除映射「${target.sourceField}」吗？`,
    title: "确认删除",
    type: "warning",
  });
}

async function remove(target: WorkspaceMapping) {
  setOperating(target.id, true);
  try {
    await deleteWorkspaceMapping(target.id);
    toast.success("映射已删除");
    await refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除失败");
  } finally {
    setOperating(target.id, false);
  }
}

onMounted(() => {
  void refresh();
});
</script>
