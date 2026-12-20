<script lang="ts" setup>
/**
 * 数据表详情面板（整页路由与连接库右内容区共用）
 *
 * - 路由形态（默认）：ServiceDetailShell 页壳 + 面包屑 + detailTab 路由同步
 * - 嵌入形态（embedded）：无面包屑（骨架层统一设置）、页签本地态、页头附
 *   「整页打开」入口（跳 /ontology/database-table/{fqn}）
 *
 * 两形态共享同一份 body（页头行/编辑弹窗/加载与错误态/九页签），仅外壳不同：
 * 路由态套 ServiceDetailShell（页头走 #header 插槽），嵌入态自带头部行。
 */
import { AlertTriangleIcon, ExternalLinkIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { type Component, computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { Button } from "@/components/ui/button";
import { useUserStore as useFrameworkUserStore } from "@/framework/stores";
import { ApiError, metadataClient, type TableDetailEntity } from "@/ontology/api/om";
import AssetMetricsBlock from "@/ontology/components/om/governance/metrics/AssetMetricsBlock.vue";
import EntityActivityFeedTab, {
  type FeedCounts,
} from "@/ontology/components/om/settings/services/common/activity-feed/EntityActivityFeedTab.vue";
import EntityContractsTab from "@/ontology/components/om/settings/services/common/contracts/EntityContractsTab.vue";
import EntityCustomPropertiesTab from "@/ontology/components/om/settings/services/common/custom-properties/EntityCustomPropertiesTab.vue";
import EntityLineageTab from "@/ontology/components/om/settings/services/common/lineage/EntityLineageTab.vue";
import EntitySampleDataTab from "@/ontology/components/om/settings/services/common/sample-data/EntitySampleDataTab.vue";
import ServiceDetailShell from "@/ontology/components/om/settings/services/common/service-detail/ServiceDetailShell.vue";
import TableQueriesTab from "@/ontology/components/om/settings/services/common/table-queries/TableQueriesTab.vue";
import DatabaseTableDetailHeader from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableDetailHeader.vue";
import DatabaseTableDetailTabs from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableDetailTabs.vue";
import DatabaseTableEditDialog from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableEditDialog.vue";
import DatabaseTableOverviewTab from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableOverviewTab.vue";
import DatabaseTableSchemaTab from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableSchemaTab.vue";
import {
  type DatabaseTableDetailTab,
  databaseDisplayName,
  isDatabaseTableDetailTab,
  resolveDatabaseTableDetailPermissions,
  TABLE_DETAIL_DEFAULT_TAB,
  visibleDatabaseTableDetailTabs,
} from "@/ontology/components/om/settings/services/database-service/database-table-details/database-table-detail-types";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

defineOptions({
  name: "DatabaseTableDetailPanel",
});

const props = withDefaults(
  defineProps<{
    embedded?: boolean;
    fqn: string;
  }>(),
  {
    embedded: false,
  }
);

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const frameworkUserStore = useFrameworkUserStore();
const lineageStore = useMetadataLineageStore();
const messageBox = useMessageBox();

const loading = ref(false);
const errorMessage = ref("");
const errorStatus = ref<number>();
const rdfEnabled = ref(false);
const table = ref<TableDetailEntity>();
const feedCount = ref<FeedCounts>(emptyFeedCounts());
const queryCount = ref(0);
const editOpen = ref(false);
const editFocus = ref<"tags" | "domain" | undefined>(undefined);
/** 嵌入态页签本地值（路由态走 ?detailTab= 同步） */
const embeddedTab = ref<DatabaseTableDetailTab>(TABLE_DETAIL_DEFAULT_TAB);

/** 外壳：路由态 ServiceDetailShell 页壳；嵌入态平铺容器 */
const shellComponent = computed<Component | string>(() =>
  props.embedded ? "div" : ServiceDetailShell
);
const shellClass = computed(() =>
  props.embedded ? "flex h-full min-h-0 flex-col overflow-hidden" : undefined
);

function openEdit(focus?: "tags" | "domain") {
  editFocus.value = focus;
  editOpen.value = true;
}

// T10：血缘发起入口——切血缘 Tab 并直接进入编辑模式
async function openLineageEdit() {
  // store 持有的是其他实体的血缘（上次编辑会话残留）时，先复位并加载当前表，
  // 否则加载守卫会拦截，展示上一个表的编辑页
  if (lineageStore.entityFqn !== tableFqn.value) {
    lineageStore.isEditMode = false;
    lineageStore.resetLineageEditState();
    await lineageStore.loadEntityLineage("table", tableFqn.value);
  }
  lineageStore.isEditMode = true;
  activeDetailTab.value = "lineage";
}

// T18 语义映射已迁本体中心「映射与推荐」（双中心遗留②）：跳转并携带 source 前缀过滤
function goToConsoleMappings() {
  void router.push({ path: "/ontology/console/mappings", query: { source: tableFqn.value } });
}

function openFullPage() {
  void router.push(`/ontology/database-table/${encodeURIComponent(tableFqn.value)}`);
}

const permissions = computed(() =>
  resolveDatabaseTableDetailPermissions(table.value, userStore.user)
);
// T18 语义 Tab：走框架权限码（ontology:mapping:read），与 OM permissions 体系并行
const canViewSemantic = computed(() => frameworkUserStore.hasPermission("ontology:mapping:read"));
const tableFqn = computed(() => table.value?.fullyQualifiedName || table.value?.name || props.fqn);
const columnCount = computed(() => countColumns(table.value?.columns));
const activeDetailTab = computed<DatabaseTableDetailTab>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    const visibleTabs = visibleDatabaseTableDetailTabs(
      permissions.value,
      rdfEnabled.value,
      canViewSemantic.value
    );
    const firstVisible = visibleTabs[0]?.value ?? TABLE_DETAIL_DEFAULT_TAB;
    if (!isDatabaseTableDetailTab(requested)) {
      return firstVisible;
    }
    return visibleTabs.some((tab) => tab.value === requested) ? requested : firstVisible;
  },
  set(value) {
    if (props.embedded) {
      embeddedTab.value = value;
      return;
    }
    void router.replace({
      path: route.path,
      query: { ...route.query, detailTab: value },
    });
  },
});

if (!props.embedded) {
  watch(
    activeDetailTab,
    (value) => {
      if (route.query.detailTab !== value) {
        void router.replace({
          path: route.path,
          query: { ...route.query, detailTab: value },
        });
      }
    },
    { immediate: true }
  );

  useAppBreadcrumbs(() => [
    { label: "连接库", to: "/ontology/connections" },
    { label: "数据库", to: "/ontology/connections?type=databases" },
    {
      label: table.value?.service ? databaseDisplayName(table.value.service) : "服务详情",
      to: table.value ? buildServicePath(table.value) : undefined,
    },
    {
      label: table.value?.database ? databaseDisplayName(table.value.database) : "数据库详情",
      to: table.value ? buildDatabasePath(table.value) : undefined,
    },
    {
      label: table.value?.databaseSchema
        ? databaseDisplayName(table.value.databaseSchema)
        : "数据库结构详情",
      to: table.value ? buildDatabaseSchemaPath(table.value) : undefined,
    },
    { label: table.value ? databaseDisplayName(table.value) : props.fqn },
  ]);
}

watch(
  () => props.fqn,
  () => {
    void loadDetails();
  },
  { immediate: true }
);

watch(
  () => [table.value?.id, tableFqn.value] as const,
  () => {
    void loadFeedCount();
  }
);

watch(
  () =>
    [table.value?.id, tableFqn.value, permissions.value.ViewQueries, table.value?.deleted] as const,
  () => {
    void loadQueryCount();
  },
  { immediate: true }
);

watch(
  () => table.value?.fullyQualifiedName,
  () => {
    void loadRdfEnabled();
  }
);

async function loadDetails(
  options: { showLoading?: boolean; clearOnError?: boolean; silent?: boolean } = {}
) {
  if (!props.fqn) {
    errorMessage.value = "数据表 FQN 不合法";
    table.value = undefined;
    return;
  }

  const showLoading = options.showLoading ?? true;
  const clearOnError = options.clearOnError ?? true;
  const silent = options.silent ?? false;
  if (showLoading) {
    loading.value = true;
  }
  if (!silent) {
    errorMessage.value = "";
    errorStatus.value = undefined;
  }
  try {
    table.value = await metadataClient.api.table.getByFqn(props.fqn);
  } catch (error) {
    if (clearOnError) {
      table.value = undefined;
    }
    if (!silent) {
      errorStatus.value = error instanceof ApiError ? error.status : undefined;
      errorMessage.value = error instanceof Error ? error.message : "数据表详情加载失败";
    }
  } finally {
    if (showLoading) {
      loading.value = false;
    }
  }
}

async function refreshDetails() {
  await loadDetails({ clearOnError: false, showLoading: false, silent: true });
}

async function loadFeedCount() {
  if (!tableFqn.value) {
    feedCount.value = emptyFeedCounts();
    return;
  }
  try {
    const response = await metadataClient.api.database.getActivityCount({
      entityFqn: tableFqn.value,
      entityType: "table",
    });
    feedCount.value = normalizeFeedCounts(response);
  } catch {
    feedCount.value = emptyFeedCounts();
  }
}

async function loadQueryCount() {
  if (
    !table.value?.id ||
    !tableFqn.value ||
    !permissions.value.ViewQueries ||
    table.value?.deleted
  ) {
    queryCount.value = 0;
    return;
  }
  try {
    const response = await metadataClient.api.table.listQueries({
      limit: 1,
      query: "*",
      tableFqn: tableFqn.value,
      tableId: table.value.id,
      trackTotalHits: true,
    });
    queryCount.value = response.total;
  } catch {
    queryCount.value = 0;
  }
}

async function loadRdfEnabled() {
  try {
    rdfEnabled.value = await metadataClient.api.ontology.checkRdfEnabled();
  } catch {
    rdfEnabled.value = false;
  }
}

function confirmDelete() {
  if (!table.value?.id || !permissions.value.Delete) {
    return;
  }
  const name = databaseDisplayName(table.value);
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !table.value?.id) {
        done();
        return;
      }
      metadataClient.api.table
        .deleteById(table.value.id, {
          hardDelete: false,
          recursive: true,
        })
        .then(async () => {
          await loadDetails();
          toast.success("数据表已软删除");
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除失败"))
        .finally(() => done());
    },
    content: `确定删除 ${name} 吗？默认执行软删除并递归影响下级资产，软删除后可以恢复。`,
    title: "删除数据表",
    type: "warning",
  });
}

async function restoreTable() {
  if (!table.value?.id || !permissions.value.Restore) {
    return;
  }
  try {
    table.value = await metadataClient.api.table.restore(table.value.id);
    toast.success("数据表已恢复");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "恢复失败");
  }
}

function handleTableSaved(updatedTable: TableDetailEntity) {
  table.value = table.value ? { ...table.value, ...updatedTable } : updatedTable;
}

function onImport() {
  toast.info("数据表导入流程待接入，当前不会模拟上传成功");
}

function countColumns(columns?: TableDetailEntity["columns"]): number {
  if (!columns?.length) {
    return 0;
  }
  return columns.reduce((total, column) => total + 1 + countColumns(column.children), 0);
}

function emptyFeedCounts(): FeedCounts {
  return {
    closedTaskCount: 0,
    conversationCount: 0,
    mentionCount: 0,
    openTaskCount: 0,
    totalCount: 0,
    totalTasksCount: 0,
  };
}

function normalizeFeedCounts(response: {
  data?: Array<{
    conversationCount?: number;
    count?: number;
    closedTaskCount?: number;
    openTaskCount?: number;
    totalCount?: number;
    totalTaskCount?: number;
    totalTasksCount?: number;
    mentionCount?: number;
  }>;
  conversationCount?: number;
  count?: number;
  closedTaskCount?: number;
  openTaskCount?: number;
  totalCount?: number;
  totalTaskCount?: number;
  totalTasksCount?: number;
  mentionCount?: number;
}): FeedCounts {
  const items = response.data?.length ? response.data : [response];
  return items.reduce<FeedCounts>((acc, item) => {
    const conversationCount = acc.conversationCount + (item.conversationCount ?? 0);
    const totalTasksCount =
      acc.totalTasksCount + (item.totalTasksCount ?? item.totalTaskCount ?? 0);
    const openTaskCount = acc.openTaskCount + (item.openTaskCount ?? 0);
    const closedTaskCount = acc.closedTaskCount + (item.closedTaskCount ?? 0);
    const mentionCount = acc.mentionCount + (item.mentionCount ?? 0);
    return {
      closedTaskCount,
      conversationCount,
      mentionCount,
      openTaskCount,
      totalCount: item.totalCount ?? item.count ?? conversationCount + totalTasksCount,
      totalTasksCount,
    };
  }, emptyFeedCounts());
}

function buildServicePath(tableEntity: TableDetailEntity) {
  const fqn =
    tableEntity.service?.fullyQualifiedName || tableEntity.service?.name || tableEntity.service?.id;
  return fqn ? `/ontology/settings/service/databases/${encodeURIComponent(fqn)}` : undefined;
}

function buildDatabasePath(tableEntity: TableDetailEntity) {
  const fqn =
    tableEntity.database?.fullyQualifiedName ||
    tableEntity.database?.name ||
    tableEntity.database?.id;
  return fqn ? `/ontology/database/${encodeURIComponent(fqn)}` : undefined;
}

function buildDatabaseSchemaPath(tableEntity: TableDetailEntity) {
  const fqn =
    tableEntity.databaseSchema?.fullyQualifiedName ||
    tableEntity.databaseSchema?.name ||
    tableEntity.databaseSchema?.id;
  return fqn ? `/ontology/database-schema/${encodeURIComponent(fqn)}` : undefined;
}
</script>

<template>
  <component :is="shellComponent" :class="shellClass">
    <template v-if="!embedded" #header>
      <DatabaseTableDetailHeader
        v-if="table"
        :permissions="permissions"
        :table="table"
        @delete="confirmDelete"
        @edit="openEdit"
        @edit-lineage="openLineageEdit"
        @import="onImport"
        @restore="restoreTable" />
    </template>

    <!-- 嵌入态页头行：header + 整页打开 -->
    <div class="flex shrink-0 items-start justify-between gap-3 border-b px-4 pb-3 pt-4" v-if="embedded">
      <DatabaseTableDetailHeader
        v-if="table"
        class="min-w-0 flex-1"
        :permissions="permissions"
        :table="table"
        @delete="confirmDelete"
        @edit="openEdit"
        @edit-lineage="openLineageEdit"
        @import="onImport"
        @restore="restoreTable" />
      <Button size="sm" variant="outline" data-testid="table-open-full-page" @click="openFullPage">
        <ExternalLinkIcon class="size-4" />
        整页打开
      </Button>
    </div>

    <DatabaseTableEditDialog v-model:open="editOpen" :focus="editFocus" :permissions="permissions" :table="table" @saved="handleTableSaved" />

    <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorStatus === 403" />
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
        <h2 class="mt-3 text-base font-semibold">
          {{ errorStatus === 403 ? "无查看权限" : errorStatus === 404 ? "数据表不存在" : "数据表详情加载失败" }}
        </h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.ViewBasic">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该数据表的基础权限。</p>
      </div>
    </div>

    <DatabaseTableDetailTabs
      v-else-if="table"
      v-model="activeDetailTab"
      :class="embedded ? 'min-h-0 flex-1 overflow-y-auto' : undefined"
      :activity-count="feedCount.totalCount"
      :column-count="columnCount"
      :permissions="permissions"
      :query-count="queryCount"
      :rdf-enabled="rdfEnabled"
      :semantic-enabled="canViewSemantic">
      <template #overview>
        <DatabaseTableOverviewTab :table="table" />
      </template>
      <template #columns>
        <DatabaseTableSchemaTab :permissions="permissions" :table="table" @count-change="() => undefined" />
      </template>
      <template #activity_feed>
        <EntityActivityFeedTab
          entity-type="table"
          :deleted="table.deleted"
          :entity-fqn="tableFqn"
          :entity-id="table.id"
          :feed-count="feedCount"
          @feed-update="loadFeedCount"
          @update-entity-details="refreshDetails"
          @update-feed-count="feedCount = $event" />
      </template>
      <template #sample_data>
        <EntitySampleDataTab :permissions="permissions" :table="table" />
      </template>
      <template #table_queries>
        <TableQueriesTab :permissions="permissions" :table="table" @count-change="queryCount = $event" />
      </template>
      <!-- <template #profiler>
        <TableDataObservabilityTab :permissions="permissions" :table="table" />
      </template> -->
      <template #lineage>
        <EntityLineageTab :permissions="permissions" :table="table" />
      </template>
      <!-- T18 语义 Tab（权限 ontology:mapping:read 门控）：映射管理已迁本体中心「映射与推荐」（双中心遗留②），此处留引导入口 -->
      <template #semantic>
        <div class="flex min-h-40 flex-1 flex-col items-center justify-center gap-3 rounded-lg border border-dashed p-8 text-center">
          <p class="max-w-md text-sm text-muted-foreground">
            字段语义映射与推荐已迁至本体中心「映射与推荐」，按当前应用统一管理；前往后将自动按本表前缀过滤。
          </p>
          <Button size="sm" variant="outline" data-testid="semantic-goto-console" @click="goToConsoleMappings">
            前往映射与推荐
          </Button>
        </div>
      </template>
      <!-- 批3 回挂：知识图谱组件族
      <template #knowledge_graph>
        <EntityKnowledgeGraphTab :table="table" />
      </template> -->
      <template #metrics>
        <AssetMetricsBlock collection="table" :asset-ref="tableFqn" />
      </template>
      <template #contract>
        <EntityContractsTab
          entity-type="table"
          :can-edit="permissions.EditAll"
          :columns="table.columns"
          :entity-fqn="tableFqn"
          :entity-id="table.id"
          :entity-name="databaseDisplayName(table)" />
      </template>
      <template #custom_properties>
        <EntityCustomPropertiesTab
          entity-type="table"
          :entity="table"
          :has-edit-access="permissions.EditCustomFields && !table.deleted"
          :has-permission="permissions.ViewCustomFields"
          @updated="table = { ...table, extension: $event }" />
      </template>
    </DatabaseTableDetailTabs>
  </component>
</template>
