<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, inject, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import {
  ApiError,
  type DatabaseEntity,
  type FeedCountResponse,
  metadataClient,
} from "@/ontology/api/om";
import { CONNECTION_SELECT_NODE_KEY } from "@/ontology/components/om/connections/connection-select-node";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import EntityActivityFeedTab, {
  type FeedCounts,
} from "../../common/activity-feed/EntityActivityFeedTab.vue";
import EntityContractsTab from "../../common/contracts/EntityContractsTab.vue";
import EntityCustomPropertiesTab from "../../common/custom-properties/EntityCustomPropertiesTab.vue";
import DatabaseSchemasTab from "../../common/database-schemas/DatabaseSchemasTab.vue";
import ServiceDetailShell from "../../common/service-detail/ServiceDetailShell.vue";
import DatabaseProfilerSettingsDialog from "../DatabaseProfilerSettingsDialog.vue";
import DatabaseDetailHeader from "./DatabaseDetailHeader.vue";
import DatabaseDetailTabs from "./DatabaseDetailTabs.vue";
import DatabaseEditDialog from "./DatabaseEditDialog.vue";
import DatabaseOverviewTab from "./DatabaseOverviewTab.vue";
import {
  DATABASE_DETAIL_DEFAULT_TAB,
  type DatabaseDetailTab,
  databaseDisplayName,
  databaseServiceDetailPath,
  isDatabaseDetailTab,
  resolveDatabaseDetailPermissions,
  visibleDatabaseDetailTabs,
} from "./database-detail-types";

const props = withDefaults(
  defineProps<{
    /** 嵌入形态（连接库右内容区）：页签本地态，不写路由与面包屑（骨架层统一设置） */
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
const lineageStore = useMetadataLineageStore();
const messageBox = useMessageBox();

const loading = ref(false);
const errorMessage = ref("");
const errorStatus = ref<number>();
const database = ref<DatabaseEntity>();
const schemaCount = ref(0);
const feedCount = ref<FeedCounts>(emptyFeedCounts());
const editOpen = ref(false);
const editFocus = ref<"tags" | "domain" | undefined>(undefined);
/** 嵌入态页签本地值（路由态走 ?detailTab= 同步） */
const embeddedTab = ref<DatabaseDetailTab>(DATABASE_DETAIL_DEFAULT_TAB);
/** 连接库右内容区行选中回调（嵌入形态由骨架层 provide；整页形态为 undefined） */
const selectNode = inject(CONNECTION_SELECT_NODE_KEY, undefined);

function openEdit(focus?: "tags" | "domain") {
  editFocus.value = focus;
  editOpen.value = true;
}

// T10：血缘发起入口——跳独立血缘页并进入编辑模式
function openLineageEdit() {
  lineageStore.isEditMode = true;
  void router.push({
    path: "/ontology/lineage",
    query: { entityType: "database", fqn: databaseFqn.value },
  });
}
const profilerSettingsOpen = ref(false);

const permissions = computed(() =>
  resolveDatabaseDetailPermissions(database.value, userStore.user)
);
const databaseFqn = computed(
  () => database.value?.fullyQualifiedName || database.value?.name || props.fqn
);
const activeDetailTab = computed<DatabaseDetailTab>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    const visibleTabs = visibleDatabaseDetailTabs(permissions.value);
    const firstVisible = visibleTabs[0]?.value ?? DATABASE_DETAIL_DEFAULT_TAB;
    if (!isDatabaseDetailTab(requested)) {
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
      label: database.value?.service ? databaseDisplayName(database.value.service) : "服务详情",
      to: database.value ? databaseServiceDetailPath(database.value) : undefined,
    },
    { label: database.value ? databaseDisplayName(database.value) : props.fqn },
  ]);
}

watch(
  () => props.fqn,
  () => {
    void loadDetails();
  },
  { immediate: true }
);

async function loadDetails() {
  if (!props.fqn) {
    errorMessage.value = "数据库路径不合法";
    database.value = undefined;
    return;
  }

  loading.value = true;
  errorMessage.value = "";
  errorStatus.value = undefined;
  try {
    database.value = await metadataClient.api.database.getDatabaseByFqn(props.fqn);
    void loadFeedCount();
    void loadSchemaCount();
  } catch (error) {
    database.value = undefined;
    errorStatus.value = error instanceof ApiError ? error.status : undefined;
    errorMessage.value = error instanceof Error ? error.message : "数据库详情加载失败";
  } finally {
    loading.value = false;
  }
}

async function loadSchemaCount() {
  try {
    const response = await metadataClient.api.database.listDatabaseSchemas({
      database: databaseFqn.value,
      limit: 0,
    });
    schemaCount.value = response.paging?.total ?? response.data.length;
  } catch {
    schemaCount.value = 0;
  }
}

async function loadFeedCount() {
  try {
    const response = await metadataClient.api.database.getActivityCount({
      entityFqn: databaseFqn.value,
      entityType: "database",
    });
    feedCount.value = normalizeFeedCounts(response);
  } catch {
    feedCount.value = emptyFeedCounts();
  }
}

function confirmDelete() {
  if (!database.value?.id || !permissions.value.Delete) {
    return;
  }
  const name = databaseDisplayName(database.value);
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !database.value?.id) {
        done();
        return;
      }
      metadataClient.api.database
        .deleteDatabase(database.value.id, {
          hardDelete: false,
          recursive: true,
        })
        .then(async () => {
          await loadDetails();
          toast.success("数据库已软删除");
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除失败"))
        .finally(() => done());
    },
    content: `确定删除 ${name} 吗？默认执行软删除并递归影响下级资产，软删除后可以恢复；硬删除能力需在后续独立入口确认。`,
    title: "删除数据库",
    type: "warning",
  });
}

async function restoreDatabase() {
  if (!database.value?.id || !permissions.value.Restore) {
    return;
  }
  try {
    database.value = await metadataClient.api.database.restoreDatabase(database.value.id);
    toast.success("数据库已恢复");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "恢复失败");
  }
}

function onImport() {
  toast.info("数据库 CSV 导入流程待接入，当前不会模拟上传成功");
}

function onFeedCountUpdate(counts: FeedCounts) {
  feedCount.value = counts;
}

function handleProfilerSettingsSaved(config: Record<string, unknown>) {
  if (database.value) {
    database.value = {
      ...database.value,
      databaseProfilerConfig: config,
    };
  }
  void loadDetails();
}

function normalizeFeedCounts(response: FeedCountResponse): FeedCounts {
  const items = response.data?.length ? response.data : [response];
  return items.reduce((acc, item) => {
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
      totalCount:
        item.totalCount ?? item.total ?? item.count ?? conversationCount + totalTasksCount,
      totalTasksCount,
    };
  }, emptyFeedCounts());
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
</script>

<template>
  <!-- 嵌入形态平铺壳（无 Shell 的 overflow-y-auto/min-h-full padding，避免右内容区
      多出页头高度的垂直滚动条）；路由形态保持 ServiceDetailShell -->
  <component :is="props.embedded ? 'div' : ServiceDetailShell" :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : undefined">
    <template v-if="!props.embedded" #header>
      <DatabaseDetailHeader
        v-if="database"
        :database="database"
        :open-task-count="feedCount.openTaskCount"
        :permissions="permissions"
        @delete="confirmDelete"
        @edit="openEdit"
        @edit-lineage="openLineageEdit"
        @import="onImport"
        @profiler-settings="profilerSettingsOpen = true"
        @restore="restoreDatabase" />
    </template>

    <!-- 嵌入态页头行 -->
    <div class="shrink-0 border-b px-4 pb-3 pt-4" v-if="props.embedded">
      <DatabaseDetailHeader
        v-if="database"
        class="min-w-0"
        :database="database"
        :open-task-count="feedCount.openTaskCount"
        :permissions="permissions"
        @delete="confirmDelete"
        @edit="openEdit"
        @edit-lineage="openLineageEdit"
        @import="onImport"
        @profiler-settings="profilerSettingsOpen = true"
        @restore="restoreDatabase" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorStatus === 403" />
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
        <h2 class="mt-3 text-base font-semibold">
          {{ errorStatus === 403 ? "无查看权限" : errorStatus === 404 ? "数据库不存在" : "数据库详情加载失败" }}
        </h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.ViewBasic">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该数据库的基础权限。</p>
      </div>
    </div>

    <DatabaseDetailTabs
      v-else-if="database"
      v-model="activeDetailTab"
      class="min-h-0 flex-1 overflow-hidden px-4 pb-4"
      :feed-count="feedCount.totalCount"
      :permissions="permissions"
      :schema-count="schemaCount">
      <template #overview>
        <DatabaseOverviewTab :database="database" />
      </template>
      <template #schemas>
        <DatabaseSchemasTab
          :database="database"
          :interactive="Boolean(selectNode)"
          :permissions="permissions"
          @count-change="schemaCount = $event"
          @row-activate="(fqn) => selectNode?.('databaseSchema', fqn, 'databases')" />
      </template>
      <template #activity_feed>
        <EntityActivityFeedTab
          entity-type="database"
          :deleted="database.deleted"
          :entity-fqn="databaseFqn"
          :entity-id="database.id"
          :feed-count="feedCount"
          @feed-update="loadFeedCount"
          @update-entity-details="loadDetails"
          @update-feed-count="onFeedCountUpdate" />
      </template>
      <template #contract>
        <EntityContractsTab entity-type="database" :can-edit="permissions.EditAll" :entity-id="database.id" :entity-name="databaseDisplayName(database)" />
      </template>
      <template #custom_properties>
        <EntityCustomPropertiesTab
          entity-type="database"
          :entity="database"
          :has-edit-access="permissions.EditCustomFields"
          :has-permission="permissions.ViewCustomFields"
          @updated="database = { ...database, extension: $event }" />
      </template>
    </DatabaseDetailTabs>

    <DatabaseEditDialog v-model:open="editOpen" :focus="editFocus" :database="database" :permissions="permissions" @saved="database = $event" />

    <DatabaseProfilerSettingsDialog entity-type="database" v-model:open="profilerSettingsOpen" :entity="database" @saved="handleProfilerSettingsSaved" />
  </component>
</template>
