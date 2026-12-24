<script lang="ts" setup>
/**
 * 业务术语·关系类型 Tab 面板（T2 自配置组迁入）：
 * system 12 类只读（systemDefined 禁改删）+ 自定义类型 CRUD，
 * 删除在用类型按使用次数拦截；注册表约束不变。
 */
import type { ColumnDef } from "@/components";
import {
  CheckIcon,
  LockKeyholeIcon,
  MoreHorizontalIcon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  Trash2Icon,
  XIcon,
} from "lucide-vue-next";
import { computed, h, nextTick, onMounted, ref, shallowRef, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import {
  type GlossaryTermRelationType,
  metadataClient,
  RelationCardinality,
  type SuccessExtra,
} from "@/ontology/api/om";
import GlossaryTermRelationDialog from "@/ontology/components/om/settings/governance/GlossaryTermRelationDialog.vue";
import {
  deriveCardinality,
  getCardinalityLabel,
  getCategoryLabel,
  getColorLabel,
  getEffectiveRelationColor,
} from "@/ontology/components/om/settings/governance/glossary-term-relation-options";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

defineOptions({
  name: "GlossaryTermRelationsPanel",
});

const userStore = useMetadataUserStore();
const messageBox = useMessageBox();
const dialogRef = ref<InstanceType<typeof GlossaryTermRelationDialog>>();
const initialized = ref(false);
const refreshing = ref(false);
const usageCountsLoaded = ref(false);
const searchTerm = ref("");
const allRelations = ref<GlossaryTermRelationType[]>([]);
const usageCounts = ref<Record<string, number>>({});
const operatingNames = shallowRef(new Set<string>());

const canWrite = computed(() => isAdminUser(userStore.user));

const columns: ColumnDef<GlossaryTermRelationType>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 190,
  },
  {
    accessorKey: "displayName",
    cell: ({ row }) => renderEllipsisText(row.original.displayName || "--", "truncate text-sm"),
    header: "显示名称",
    size: 160,
  },
  {
    accessorKey: "category",
    cell: ({ row }) => renderCategoryCell(row.original),
    header: "分类",
    size: 110,
  },
  {
    accessorKey: "isSymmetric",
    cell: ({ row }) => renderBooleanCell(Boolean(row.original.isSymmetric), "对称"),
    header: "对称",
    size: 90,
  },
  {
    accessorKey: "isTransitive",
    cell: ({ row }) => renderBooleanCell(Boolean(row.original.isTransitive), "传递"),
    header: "传递",
    size: 90,
  },
  {
    accessorKey: "isCrossGlossaryAllowed",
    cell: ({ row }) => renderBooleanCell(Boolean(row.original.isCrossGlossaryAllowed), "跨词汇表"),
    header: "跨词汇表",
    size: 110,
  },
  {
    accessorKey: "cardinality",
    cell: ({ row }) => renderCardinalityCell(row.original),
    header: "基数",
    size: 150,
  },
  {
    accessorKey: "color",
    cell: ({ row }) => renderColorCell(row.original),
    header: "颜色",
    size: 130,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const relationTable = useDataTable<GlossaryTermRelationType>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  enabled: () => initialized.value,
  remoteFetchFn: fetchRows,
});

watch(searchTerm, () => {
  if (initialized.value) {
    void refreshTable(true);
  }
});

onMounted(() => {
  void refreshFromServer();
});

async function fetchRows({
  page,
  page_size,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<GlossaryTermRelationType[]>> {
  const filtered = filterRelations(allRelations.value, searchTerm.value);
  const start = (page - 1) * page_size;

  return {
    data: filtered.slice(start, start + page_size),
    page,
    page_size,
    total: filtered.length,
  };
}

function filterRelations(relations: GlossaryTermRelationType[], keyword: string) {
  const normalizedKeyword = keyword.trim().toLowerCase();
  if (!normalizedKeyword) {
    return relations;
  }

  return relations.filter((relation) => {
    const fields = [relation.name, relation.displayName, relation.description].filter(Boolean);
    return fields.some((field) => String(field).toLowerCase().includes(normalizedKeyword));
  });
}

async function refreshFromServer(firstPage = false) {
  if (refreshing.value) {
    return;
  }

  refreshing.value = true;
  try {
    const settings = await metadataClient.api.settings.getGlossaryTermRelationSettings();
    allRelations.value = settings.relationTypes ?? [];

    try {
      usageCounts.value = await metadataClient.api.settings.getRelationTypeUsageCounts();
      usageCountsLoaded.value = true;
    } catch (error) {
      usageCounts.value = {};
      usageCountsLoaded.value = false;
      toast.error(
        error instanceof Error ? error.message : "关系类型使用次数加载失败，删除操作已暂时禁用"
      );
    }

    if (!initialized.value) {
      initialized.value = true;
    } else {
      await refreshTable(firstPage);
    }
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "术语关系列表加载失败");
    if (!initialized.value) {
      initialized.value = true;
    }
    await refreshTable(true);
  } finally {
    refreshing.value = false;
  }
}

async function refreshTable(firstPage = false) {
  await nextTick();
  await relationTable.refresh(firstPage);
}

function openCreateDialog() {
  if (!canWrite.value) {
    toast.error("当前用户没有管理术语关系类型的权限");
    return;
  }

  dialogRef.value?.openCreateDialog();
}

function openEditDialog(relation: GlossaryTermRelationType) {
  if (!canWrite.value) {
    toast.error("当前用户没有管理术语关系类型的权限");
    return;
  }
  if (relation.isSystemDefined) {
    toast.error("系统内置关系类型不允许编辑");
    return;
  }

  dialogRef.value?.openEditDialog(relation);
}

function renderNameCell(relation: GlossaryTermRelationType) {
  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    relation.isSystemDefined
      ? h(LockKeyholeIcon, {
          "aria-label": "系统内置关系类型",
          class: "size-4 shrink-0 text-muted-foreground",
        })
      : undefined,
    renderEllipsisText(relation.name, "truncate font-semibold text-foreground"),
  ]);
}

function renderCategoryCell(relation: GlossaryTermRelationType) {
  const classNameByCategory: Record<string, string> = {
    associative: "border-sky-200 bg-sky-50 text-sky-700",
    equivalence: "border-violet-200 bg-violet-50 text-violet-700",
    hierarchical: "border-emerald-200 bg-emerald-50 text-emerald-700",
  };

  return h(
    Badge,
    {
      class: `h-6 rounded-md px-2 ${classNameByCategory[relation.category] ?? "border-muted bg-muted text-muted-foreground"}`,
      variant: "outline",
    },
    () => getCategoryLabel(relation.category)
  );
}

function renderBooleanCell(value: boolean, label: string) {
  return h(
    "div",
    {
      class: "flex items-center justify-start",
      title: `${label}: ${value ? "是" : "否"}`,
    },
    value
      ? h(CheckIcon, {
          "aria-label": `${label}: 是`,
          class: "size-4 text-emerald-600",
        })
      : h(XIcon, {
          "aria-label": `${label}: 否`,
          class: "size-4 text-destructive",
        })
  );
}

function renderCardinalityCell(relation: GlossaryTermRelationType) {
  const cardinality =
    relation.cardinality ?? deriveCardinality(relation.sourceMax, relation.targetMax);

  if (cardinality !== RelationCardinality.Custom) {
    return h(Badge, { class: "h-6 rounded-md px-2", variant: "outline" }, () =>
      getCardinalityLabel(cardinality)
    );
  }

  return h("div", { class: "flex min-w-0 flex-col gap-1" }, [
    h(Badge, { class: "h-6 w-fit rounded-md px-2", variant: "outline" }, () =>
      getCardinalityLabel(cardinality)
    ),
    h(
      "span",
      { class: "truncate text-xs text-muted-foreground" },
      `源: ${relation.sourceMax ?? "无限制"}, 目标: ${relation.targetMax ?? "无限制"}`
    ),
  ]);
}

function renderColorCell(relation: GlossaryTermRelationType) {
  const color = getEffectiveRelationColor(relation);
  if (!color) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    h("span", {
      class: "size-3 shrink-0 rounded-full border",
      style: { backgroundColor: color },
    }),
    renderEllipsisText(getColorLabel(color), "truncate text-sm text-muted-foreground"),
  ]);
}

function renderActionsCell(relation: GlossaryTermRelationType) {
  const operating = isOperating(relation);
  const editDisabled =
    operating || refreshing.value || !canWrite.value || Boolean(relation.isSystemDefined);
  const deleteDisabled = editDisabled || getDeleteBlockReason(relation) !== "";

  return h("div", { class: "flex items-center gap-1" }, [
    h(
      Button,
      {
        class: "h-8 px-0",
        disabled: editDisabled,
        onClick: () => openEditDialog(relation),
        type: "button",
        variant: "link",
      },
      () => "编辑"
    ),
    h(DropdownMenu, null, () => [
      h(DropdownMenuTrigger, { asChild: true }, () =>
        h(
          Button,
          {
            "aria-label": `更多操作 ${relation.displayName || relation.name}`,
            class: "size-8 p-0",
            disabled: operating || refreshing.value,
            type: "button",
            variant: "ghost",
          },
          () => h(MoreHorizontalIcon, { class: "size-4" })
        )
      ),
      h(DropdownMenuContent, { align: "end" }, () => [
        h(
          DropdownMenuItem,
          {
            disabled: deleteDisabled,
            onClick: () => openDeleteConfirm(relation),
            title: getDeleteBlockReason(relation) || "删除",
            variant: "destructive",
          },
          () => [h(Trash2Icon, { class: "size-4" }), "删除"]
        ),
      ]),
    ]),
  ]);
}

function renderEllipsisText(text: string, className: string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 ${className}`,
      content: escapeTooltipContent(text),
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () => text
  );
}

function escapeTooltipContent(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function getDeleteBlockReason(relation: GlossaryTermRelationType) {
  if (!canWrite.value) {
    return "当前用户没有管理术语关系类型的权限";
  }
  if (relation.isSystemDefined) {
    return "系统内置关系类型不允许删除";
  }
  if (!usageCountsLoaded.value) {
    return "使用次数校验失败，请刷新后重试";
  }

  const count = usageCounts.value[relation.name] ?? 0;
  if (count > 0) {
    return `该关系类型被 ${count} 个术语关系使用，不能删除`;
  }

  return "";
}

function isOperating(relation: GlossaryTermRelationType) {
  return operatingNames.value.has(relation.name);
}

function setOperating(relation: GlossaryTermRelationType, operating: boolean) {
  const next = new Set(operatingNames.value);
  if (operating) {
    next.add(relation.name);
  } else {
    next.delete(relation.name);
  }
  operatingNames.value = next;
}

function openDeleteConfirm(relation: GlossaryTermRelationType) {
  const blockReason = getDeleteBlockReason(relation);
  if (blockReason) {
    toast.error(blockReason);
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void deleteRelation(relation).finally(done);
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确定删除关系类型「${relation.displayName || relation.name}」吗？删除后可能影响术语关系配置。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteRelation(relation: GlossaryTermRelationType) {
  setOperating(relation, true);
  try {
    const updatedRelations = allRelations.value.filter((item) => item.name !== relation.name);
    await metadataClient.api.settings.updateGlossaryTermRelationSettings({
      relationTypes: updatedRelations,
    });
    allRelations.value = updatedRelations;
    toast.success("关系类型已删除");
    await refreshTable(true);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除关系类型失败");
    await refreshFromServer(false);
  } finally {
    setOperating(relation, false);
  }
}

function onDialogSaved(relations: GlossaryTermRelationType[]) {
  allRelations.value = relations;
  void refreshTable(true);
}
</script>

<template>
  <div class="flex h-full min-h-0 min-w-0 flex-col gap-4">
    <div class="flex shrink-0 flex-wrap items-center justify-between gap-2">
      <div class="relative min-w-64 flex-1 sm:max-w-sm">
        <SearchIcon class="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="pl-9" placeholder="搜索名称" v-model="searchTerm" />
      </div>

      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <Button aria-label="刷新术语关系列表" type="button" variant="outline" :disabled="refreshing" @click="refreshFromServer(false)">
          <RefreshCwIcon class="size-4" :class="{ 'animate-spin': refreshing }" />
          刷新
        </Button>
        <Button type="button" :disabled="!canWrite" @click="openCreateDialog">
          <PlusIcon class="size-4" />
          新增关系类型
        </Button>
      </div>
    </div>

    <div class="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800" v-if="!usageCountsLoaded && initialized">
      关系类型使用次数未完成校验，删除操作已暂时禁用。请刷新后重试。
    </div>

    <DataTable fixed-layout :data-table="relationTable" />

    <GlossaryTermRelationDialog ref="dialogRef" :existing-relations="allRelations" @saved="onDialogSaved" />
  </div>
</template>
