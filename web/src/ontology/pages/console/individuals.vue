<template>
  <OntologyPage
    contained
    description="查看应用工作区中的语义实例。实例可以手工创建、由已审核的映射批量生成，也可以直接从底座资产一键生成。"
    title="Individual 实例"
  >
    <section class="flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-hidden">
      <div aria-label="实例目录搜索与操作" class="flex shrink-0 flex-wrap items-center justify-between gap-3" role="group">
        <div class="flex items-center gap-3">
          <div class="relative w-full sm:w-80">
            <SearchIcon aria-hidden="true" class="absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
            <Input aria-label="搜索实例目录" class="pl-9" placeholder="搜索实例名称、URI、业务键或所属类" v-model="query" />
          </div>
          <Button variant="outline" :disabled="!application || busy || individuals.loading.value" @click="refreshAll">
            <RefreshCwIcon class="size-4" :class="{ 'animate-spin': individuals.loading.value }" />刷新
          </Button>
        </div>
        <div class="ml-auto flex flex-wrap items-center gap-2">
          <Button :disabled="!application || busy" @click="createOpen = true"><PlusIcon class="size-4" />手工创建</Button>
          <Button :disabled="!application || busy" @click="assetOpen = true"><DatabaseIcon class="size-4" />从底座资产创建</Button>
          <Button :disabled="!application || busy" @click="generateOpen = true"><LayersIcon class="size-4" />批量生成</Button>
        </div>
      </div>
      <div aria-label="实例概览" class="grid shrink-0 gap-3 sm:grid-cols-3" role="region">
        <StatCard
          v-for="metric in metrics"
          :key="metric.label"
          :aria-label="metric.label"
          :label="metric.label"
          :value="metric.value"
          :description="metric.caption"
          :icon="metric.icon"
          :accent="metric.accent"
        />
      </div>
      <p class="shrink-0 text-xs text-muted-foreground">
        元数据资产创建复制表的描述信息，不读取业务数据库行。批量数据由用户提供，业务键命中已存在实例时跳过（幂等）。
      </p>
      <p class="shrink-0 text-sm text-destructive" role="alert" v-if="classes.error.value || tables.error.value">
        候选加载失败：{{ classes.error.value || tables.error.value }}
      </p>
      <div aria-label="实例表格区域" class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <p role="status" v-if="individuals.loading.value">正在加载实例…</p>
        <p class="text-sm text-destructive" role="alert" v-else-if="individuals.error.value">{{ individuals.error.value }}</p>
        <DataTable v-else class="min-h-0" fixed-layout :data-table="individualTable" />
      </div>
    </section>
    <CreateIndividualDialog
      v-model:open="createOpen"
      :application-name="application"
      :class-options="classOptions"
      :on-submit="createIndividual"
    />
    <CreateAssetIndividualDialog
      v-model:open="assetOpen"
      :application-name="application"
      :class-options="classOptions"
      :on-submit="createAsset"
      :table-options="tableOptions"
      :tables-loading="tables.loading.value"
    />
    <GenerateIndividualsDialog
      v-model:open="generateOpen"
      :application-name="application"
      :class-options="classOptions"
      :on-submit="generate"
    />
    <IndividualDetailDialog ref="detailDialogRef" />
  </OntologyPage>
</template>
<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import {
  BoxesIcon,
  DatabaseIcon,
  LayersIcon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  ShapesIcon,
} from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { toast } from "vue-sonner";

import { Button, DataTable, Input, RowActions, StatCard, useDataTable } from "@/components";
import {
  createIndividual as apiCreate,
  deleteIndividual as apiDelete,
  type CatalogTable,
  type GenerateResult,
  generateIndividuals,
  listCatalogTables,
  listIndividuals,
  type OntologyIndividual,
} from "@/ontology/api/governance/workspaceIndividuals";
import {
  listWorkspaceClasses,
  type WorkspaceClass,
} from "@/ontology/api/governance/workspaceModel";
import CreateAssetIndividualDialog from "@/ontology/components/ontology-console/individuals/CreateAssetIndividualDialog.vue";
import CreateIndividualDialog from "@/ontology/components/ontology-console/individuals/CreateIndividualDialog.vue";
import GenerateIndividualsDialog from "@/ontology/components/ontology-console/individuals/GenerateIndividualDialog.vue";
import IndividualDetailDialog from "@/ontology/components/ontology-console/individuals/IndividualDetailDialog.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";
import {
  useOntologyConfirm,
  useOntologyResource,
  useOntologyWorkspace,
} from "@/ontology/components/ontology-console/use-ontology-workspace";

defineOptions({ name: "OntologyIndividualsPage" });
const { application } = useOntologyWorkspace();
const confirm = useOntologyConfirm();
const query = ref("");
const busy = ref(false);
const createOpen = ref(false);
const assetOpen = ref(false);
const generateOpen = ref(false);
const detailDialogRef = ref<InstanceType<typeof IndividualDetailDialog>>();
const individuals = useOntologyResource(application, (name, signal) =>
  listIndividuals().then((rows) => {
    void signal;
    void name;
    return rows;
  })
);
const classes = useOntologyResource(
  application,
  () => listWorkspaceClasses() as Promise<WorkspaceClass[]>
);
const tables = useOntologyResource(
  application,
  () => listCatalogTables(500) as Promise<CatalogTable[]>
);
const classOptions = computed(() =>
  (classes.data.value || [])
    .filter((row) => row.uri)
    .map((row) => ({ label: `${row.label} · ${row.uri}`, value: row.uri || "" }))
);
const tableOptions = computed(() =>
  (tables.data.value || [])
    .filter((row) => row.fullyQualifiedName)
    .map((row) => ({ label: row.fullyQualifiedName || "", value: row.fullyQualifiedName || "" }))
);
/** 底座资产仅按完整 FQN 与业务键匹配，不根据短名或来源字段推断。 */
function matchedAsset(row: OntologyIndividual) {
  return tables.data.value?.find(
    (table) => table.fullyQualifiedName && table.fullyQualifiedName === row.businessKey
  );
}
/** 概览基于完整已加载集合，筛选和分页不改变统计，失败不能显示零。 */
const metrics = computed(() => {
  const rows = individuals.data.value;
  const unavailable = individuals.loading.value
    ? "加载中…"
    : individuals.error.value
      ? "加载失败"
      : "未提供";
  const linked = rows
    ? tables.loading.value
      ? "加载中…"
      : tables.data.value
        ? rows.filter((row) => matchedAsset(row)).length
        : "未提供"
    : unavailable;
  return [
    {
      accent: "blue" as const,
      caption: "当前应用工作区",
      icon: BoxesIcon,
      label: "实例总数",
      value: rows ? rows.length : unavailable,
    },
    {
      accent: "green" as const,
      caption: "业务键命中元数据资产",
      icon: DatabaseIcon,
      label: "关联底座资产",
      value: linked,
    },
    {
      accent: "purple" as const,
      caption: "覆盖的本体类",
      icon: ShapesIcon,
      label: "模型类型",
      value: rows ? new Set(rows.map((row) => row.class).filter(Boolean)).size : unavailable,
    },
  ];
});
/** 搜索仅匹配可见身份字段及关联 FQN，保留服务记录顺序。 */
const filteredRows = computed(() => {
  const keyword = query.value.trim().toLocaleLowerCase();
  return (individuals.data.value || []).filter(
    (row) =>
      !keyword ||
      [row.name, row.uri, row.class, row.businessKey, matchedAsset(row)?.fullyQualifiedName].some(
        (value) =>
          String(value ?? "")
            .toLocaleLowerCase()
            .includes(keyword)
      )
  );
});
/** 文本列保留完整标识的提示，缺失值与真实零值分别处理。 */
function textCell(value: unknown) {
  const text = value == null || value === "" ? "未提供" : String(value);
  return h("span", { class: "block truncate", title: text }, text);
}
/** 实例列由页面逐列维护，来源信息只用于真实创建参数。 */
const columns: ColumnDef<OntologyIndividual>[] = [
  {
    cell: ({ row }) =>
      h("div", { class: "min-w-0" }, [
        h(
          "span",
          { class: "block truncate font-medium", title: row.original.name },
          row.original.name
        ),
        h(
          "span",
          { class: "block truncate text-xs text-muted-foreground", title: row.original.uri },
          row.original.uri
        ),
        h(
          "span",
          {
            class: "block truncate font-mono text-xs text-muted-foreground",
            title: row.original.businessKey ?? undefined,
          },
          row.original.businessKey || "未提供"
        ),
      ]),
    header: "实例",
    id: "name",
    size: 220,
  },
  {
    accessorKey: "class",
    cell: ({ row }) => textCell(row.original.class),
    header: "所属类 URI",
    size: 200,
  },
  {
    cell: ({ row }) =>
      textCell(tables.data.value ? matchedAsset(row.original)?.fullyQualifiedName : "未提供"),
    header: "关联底座资产",
    id: "asset",
    size: 160,
  },
  {
    accessorKey: "version",
    cell: ({ row }) => textCell(row.original.version),
    header: "版本",
    size: 90,
  },
  {
    cell: ({ row }) =>
      h(RowActions, {
        actions: [
          {
            key: "detail",
            label: "查看详情",
            onClick: () => detailDialogRef.value?.openDetail(row.original),
          },
          {
            key: "delete",
            label: "删除",
            variant: "destructive",
            disabled: busy.value,
            onClick: () => remove(row.original),
          },
        ],
      }),
    header: "操作",
    id: "actions",
    size: 80,
  },
];
const individualTable = useDataTable<OntologyIndividual>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: async ({ page, page_size }) => ({
    data: filteredRows.value.slice((page - 1) * page_size, page * page_size),
    total: filteredRows.value.length,
  }),
});
watch([individuals.data, query, tables.data], () => void individualTable.refresh(true), {
  immediate: true,
});
/** 手动刷新重新读取候选和目录，保留搜索条件。 */
async function refreshAll(): Promise<void> {
  await Promise.all([individuals.refresh(), classes.refresh(), tables.refresh()]);
}
/** 可选空字符串不发送，JSON 内的零值、布尔和原文保留。 */
function cleanPayload<T extends Record<string, unknown>>(payload: T): T {
  return Object.fromEntries(
    Object.entries(payload).filter(([, value]) => typeof value !== "string" || !!value)
  ) as T;
}
/** 手工创建后只刷新发起时的应用目录。 */
async function createIndividual(payload: Record<string, unknown>): Promise<void> {
  await apiCreate(payload as never);
  toast.success("已创建语义实例");
  await individuals.refresh();
}
/** 资产创建保留完整 FQN 和所有负责人，不读取表中的业务行。 */
async function createAsset(payload: { class: string; tableFqn: string }): Promise<void> {
  const table = (tables.data.value || []).find(
    (row) => row.fullyQualifiedName === payload.tableFqn
  );
  if (!table) throw new Error("请选择当前可访问的数据表");
  await apiCreate({
    businessKey: table.fullyQualifiedName,
    class: payload.class,
    name: table.displayName || table.name,
    properties: {
      database: table.database?.fullyQualifiedName || "",
      description: table.description || "",
      name: table.displayName || table.name,
      ...(table.owners?.length
        ? { owners: table.owners.map((owner) => owner.name || owner.displayName).filter(Boolean) }
        : {}),
      tags: (table.tags || []).map((tag) => tag.tagFQN),
    },
    sourceSystem: "OpenMetadata",
  });
  toast.success("已创建元数据资产实例");
  await individuals.refresh();
}
/** 删除保留二次确认和跨应用响应隔离，失败不移除已有行。 */
async function remove(row: OntologyIndividual): Promise<void> {
  if (busy.value) return;
  const name = application.value;
  if (
    !(await confirm(
      "确认删除",
      `应用 ${name}：删除“${row.name}”？服务可能同时清理引用关系，请核对。`
    ))
  )
    return;
  busy.value = true;
  try {
    await apiDelete(row.id);
    toast.success("已删除实例");
    await individuals.refresh();
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : String(cause));
  } finally {
    busy.value = false;
  }
}
/** 批量走同步 generate（C1）；异步任务化随批 E 升级为任务中心提交。 */
async function generate(payload: {
  class: string;
  rows: Record<string, unknown>[];
  businessKeyField?: string | null;
  mappings?: { sourceField: string; targetProperty: string }[];
}): Promise<GenerateResult> {
  const result = await generateIndividuals(cleanPayload(payload) as never);
  toast.success(`批量生成完成：新增 ${result.created}，跳过 ${result.skipped}`);
  await individuals.refresh();
  return result;
}
watch(application, () => {
  query.value = "";
  busy.value = false;
  createOpen.value = false;
  assetOpen.value = false;
  generateOpen.value = false;
});
</script>
