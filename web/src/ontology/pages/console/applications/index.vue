<template>
  <OntologyPage
    collection
    description="用一个可审计的工作区，把业务概念、元数据、规则和数据质量连接成可发布的企业语义资产。"
    title="本体应用"
  >
    <template #actions>
      <Tabs v-model="view">
        <TabsList aria-label="应用展示模式">
          <TabsTrigger value="table"><Table2 class="size-4" />表格</TabsTrigger>
          <TabsTrigger value="cards"><LayoutGrid class="size-4" />卡片</TabsTrigger>
        </TabsList>
      </Tabs>
    </template>
    <div aria-label="本体应用搜索与操作" class="mb-3 flex flex-wrap items-center justify-between gap-3" role="group">
      <div class="relative w-full sm:w-80">
        <Search class="absolute left-2.5 top-2.5 size-4 text-muted-foreground" />
        <Input aria-label="搜索应用" class="pl-9" placeholder="搜索应用名称或标识" v-model="query" />
      </div>
      <div class="ml-auto flex shrink-0 items-center gap-2">
        <Button @click="openCreate"><Plus class="size-4" />新增应用</Button>
        <Button variant="outline" :disabled="store.loading" @click="store.load(true)"><RefreshCw class="size-4" />刷新</Button>
      </div>
    </div>
    <p role="status" v-if="store.loading">正在加载应用…</p>
    <p class="text-destructive" role="alert" v-else-if="store.error">{{ store.error }}</p>
    <template v-else>
      <div v-show="view === 'table'" class="min-h-0 flex-1">
        <DataTable fixed-layout :data-table="appDataTable" />
      </div>
      <div
        class="grid gap-4 md:grid-cols-2 xl:grid-cols-3"
        v-show="view === 'cards'"
      >
        <article class="flex min-w-0 flex-col gap-3 rounded-lg border p-4" v-for="app in filtered" :key="app.id">
          <div class="flex min-w-0 items-center gap-3">
            <ApplicationIcon
              class="size-9 rounded-xl text-sm"
              :icon="app.config?.iconKey ?? ''"
              :icon-file-id="app.config?.iconFileId ?? ''"
              :name="app.displayName || app.name || ''"
            />
            <div class="min-w-0">
              <h2 class="truncate font-medium">{{ app.displayName || app.name }}</h2>
              <p class="mt-1 break-all text-xs text-muted-foreground">{{ app.name }}</p>
            </div>
          </div>
          <p class="wrap-break-word text-sm text-muted-foreground">{{ app.description || "未提供说明" }}</p>
          <div class="flex items-start gap-2 text-sm">
            <span class="shrink-0 text-muted-foreground">业务域：</span>
            <ApplicationAssociationBadges :value="app.config?.productDomains" />
          </div>
          <div class="mt-auto flex items-center gap-3 border-t pt-2">
            <Button class="p-0" variant="link" @click="openEdit(app)">编辑</Button>
            <Button as-child class="p-0" variant="link"><RouterLink :to="detailLink(app)">应用总览</RouterLink></Button>
          </div>
        </article>
        <p class="text-sm text-muted-foreground" v-if="!filtered.length">没有匹配的应用，可以创建应用。</p>
      </div>
    </template>
    <CreateApplicationDialog v-model:open="formOpen" :application="editingApplication" @saved="onSaved" />
  </OntologyPage>
</template>
<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { LayoutGrid, Plus, RefreshCw, Search, Table2 } from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";

import {
  Button,
  DataTable,
  Input,
  RowActions,
  Tabs,
  TabsList,
  TabsTrigger,
  useDataTable,
} from "@/components";
import type { OntologyApplication } from "@/ontology/api/governance/workspaceApplications";
import ApplicationAssociationBadges from "@/ontology/components/ontology-console/applications/ApplicationAssociationBadges.vue";
import ApplicationIcon from "@/ontology/components/ontology-console/applications/ApplicationIcon.vue";
import CreateApplicationDialog from "@/ontology/components/ontology-console/applications/CreateApplicationDialog.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";
import { useOntologyApplicationStore } from "@/ontology/stores/ontology-application";

defineOptions({ name: "OntologyApplicationsPage" });
const store = useOntologyApplicationStore();
const router = useRouter();
const formOpen = ref(false);
const editingApplication = ref<OntologyApplication>();
const query = ref("");
const view = ref("table");
const filtered = computed(() => {
  const keyword = query.value.trim().toLocaleLowerCase();
  return store.applications.filter(
    (app) =>
      !keyword || `${app.displayName || ""} ${app.name || ""}`.toLocaleLowerCase().includes(keyword)
  );
});
/** 标识和说明仅省略时以 title 展示完整文本。 */
function textCell(value?: string | null) {
  const text = value || "未提供";
  return h("span", { class: "block min-w-0 truncate", title: text }, text);
}
const columns: ColumnDef<OntologyApplication>[] = [
  {
    accessorKey: "displayName",
    cell: ({ row }) =>
      h(
        RouterLink,
        {
          class: "block min-w-0 text-left font-medium hover:underline",
          to: detailLink(row.original),
        },
        () =>
          h("span", { class: "flex min-w-0 items-center gap-2" }, [
            h(ApplicationIcon, {
              class: "size-8 rounded-lg text-sm",
              icon: row.original.config?.iconKey ?? "",
              iconFileId: row.original.config?.iconFileId ?? "",
              name: row.original.displayName || row.original.name || "",
            }),
            h("span", { class: "flex min-w-0 flex-col" }, [
              h("span", { class: "truncate" }, row.original.displayName || row.original.name),
              h(
                "span",
                { class: "text-muted-foreground font-mono text-xs font-normal" },
                row.original.name
              ),
            ]),
          ])
      ),
    header: "应用名称",
    size: 260,
  },
  {
    accessorKey: "description",
    cell: ({ row }) => textCell(row.original.description),
    header: "说明",
    size: 240,
  },
  {
    cell: ({ row }) =>
      h(ApplicationAssociationBadges, {
        compact: true,
        value: row.original.config?.productDomains,
      }),
    header: "业务域",
    id: "productDomains",
    size: 180,
  },
  {
    cell: ({ row }) =>
      h(RowActions, {
        actions: [
          { key: "edit", label: "编辑", onClick: () => openEdit(row.original) },
          {
            key: "overview",
            label: "总览",
            onClick: () => router.push(detailLink(row.original)),
          },
        ],
      }),
    header: "操作",
    id: "actions",
    size: 130,
  },
];
const appDataTable = useDataTable<OntologyApplication>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: async ({ page, page_size }) => ({
    data: filtered.value.slice((page - 1) * page_size, page * page_size),
    total: filtered.value.length,
  }),
});
watch(query, () => void appDataTable.refresh(true));
watch(
  () => store.applications,
  () => void appDataTable.refresh(),
  { immediate: true }
);
/** 详情路由使用稳定应用名。 */
function detailLink(app: OntologyApplication): string {
  return `/ontology/console/applications/${encodeURIComponent(app.name || "")}`;
}
/** 新增与编辑共用标准表单，打开前清理上一编辑对象。 */
function openCreate(): void {
  editingApplication.value = undefined;
  formOpen.value = true;
}
/** 行和卡片编辑使用同一应用身份。 */
function openEdit(app: OntologyApplication): void {
  editingApplication.value = app;
  formOpen.value = true;
}
/** 保存/创建后强制刷新候选与列表。 */
function onSaved(): void {
  void store.load(true);
}
</script>
