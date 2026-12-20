<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, inject, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { ApiError, type DatabaseSchemaEntity, metadataClient } from "@/ontology/api/om";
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
import DatabaseTablesTab from "../../common/database-table/DatabaseTablesTab.vue";
import ServiceDetailShell from "../../common/service-detail/ServiceDetailShell.vue";
import StoredProcedureTab from "../../common/stored-procedure/StoredProcedureTab.vue";
import DatabaseProfilerSettingsDialog from "../DatabaseProfilerSettingsDialog.vue";
import DatabaseSchemaDetailHeader from "./DatabaseSchemaDetailHeader.vue";
import DatabaseSchemaDetailTabs from "./DatabaseSchemaDetailTabs.vue";
import DatabaseSchemaEditDialog from "./DatabaseSchemaEditDialog.vue";
import DatabaseSchemaOverviewTab from "./DatabaseSchemaOverviewTab.vue";
import {
  DATABASE_SCHEMA_DETAIL_DEFAULT_TAB,
  type DatabaseSchemaDetailTab,
  databaseDetailPathFromSchema,
  databaseSchemaDisplayName,
  databaseSchemaServiceDetailPath,
  emptyFeedCounts,
  isDatabaseSchemaDetailTab,
  normalizeFeedCounts,
  resolveDatabaseSchemaDetailPermissions,
  visibleDatabaseSchemaDetailTabs,
} from "./database-schema-detail-types";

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
const databaseSchema = ref<DatabaseSchemaEntity>();
const tableCount = ref(0);
const storedProcedureCount = ref(0);
const feedCount = ref<FeedCounts>(emptyFeedCounts());
const editOpen = ref(false);
const editFocus = ref<"tags" | "domain" | undefined>(undefined);
/** 嵌入态页签本地值（路由态走 ?detailTab= 同步） */
const embeddedTab = ref<DatabaseSchemaDetailTab>(DATABASE_SCHEMA_DETAIL_DEFAULT_TAB);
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
    query: { entityType: "databaseSchema", fqn: databaseSchemaFqn.value },
  });
}
const profilerSettingsOpen = ref(false);

const permissions = computed(() =>
  resolveDatabaseSchemaDetailPermissions(databaseSchema.value, userStore.user)
);
const databaseSchemaFqn = computed(
  () => databaseSchema.value?.fullyQualifiedName || databaseSchema.value?.name || props.fqn
);
const activeDetailTab = computed<DatabaseSchemaDetailTab>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    const visibleTabs = visibleDatabaseSchemaDetailTabs(permissions.value);
    const firstVisible = visibleTabs[0]?.value ?? DATABASE_SCHEMA_DETAIL_DEFAULT_TAB;
    if (!isDatabaseSchemaDetailTab(requested)) {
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
      label: databaseSchema.value?.service
        ? databaseSchemaDisplayName(databaseSchema.value.service)
        : "服务详情",
      to: databaseSchema.value ? databaseSchemaServiceDetailPath(databaseSchema.value) : undefined,
    },
    {
      label: databaseSchema.value?.database
        ? databaseSchemaDisplayName(databaseSchema.value.database)
        : "数据库详情",
      to: databaseSchema.value ? databaseDetailPathFromSchema(databaseSchema.value) : undefined,
    },
    {
      label: databaseSchema.value ? databaseSchemaDisplayName(databaseSchema.value) : props.fqn,
    },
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
    errorMessage.value = "数据库结构路径不合法";
    databaseSchema.value = undefined;
    return;
  }

  loading.value = true;
  errorMessage.value = "";
  errorStatus.value = undefined;
  try {
    databaseSchema.value = await metadataClient.api.database.getDatabaseSchemaByFqn(props.fqn);
    void loadFeedCount();
    void loadTableCount();
    void loadStoredProcedureCount();
  } catch (error) {
    databaseSchema.value = undefined;
    errorStatus.value = error instanceof ApiError ? error.status : undefined;
    errorMessage.value = error instanceof Error ? error.message : "数据库结构详情加载失败";
  } finally {
    loading.value = false;
  }
}

async function loadTableCount() {
  try {
    const response = await metadataClient.api.database.listTables({
      databaseSchema: databaseSchemaFqn.value,
      limit: 0,
    });
    tableCount.value = response.paging?.total ?? response.data.length;
  } catch {
    tableCount.value = 0;
  }
}

async function loadStoredProcedureCount() {
  try {
    const response = await metadataClient.api.database.listStoredProcedures({
      databaseSchema: databaseSchemaFqn.value,
      limit: 0,
    });
    storedProcedureCount.value = response.paging?.total ?? response.data.length;
  } catch {
    storedProcedureCount.value = 0;
  }
}

async function loadFeedCount() {
  try {
    const response = await metadataClient.api.database.getActivityCount({
      entityFqn: databaseSchemaFqn.value,
      entityType: "databaseSchema",
    });
    feedCount.value = normalizeFeedCounts(response);
  } catch {
    feedCount.value = emptyFeedCounts();
  }
}

function confirmDelete() {
  if (!databaseSchema.value?.id || !permissions.value.Delete) {
    return;
  }
  const name = databaseSchemaDisplayName(databaseSchema.value);
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !databaseSchema.value?.id) {
        done();
        return;
      }
      metadataClient.api.database
        .deleteDatabaseSchema(databaseSchema.value.id, {
          hardDelete: false,
          recursive: true,
        })
        .then(async () => {
          await loadDetails();
          toast.success("数据库结构已软删除");
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除失败"))
        .finally(() => done());
    },
    content: `确定删除 ${name} 吗？默认执行软删除并递归影响下级资产，软删除后可以恢复；硬删除能力需在后续独立入口确认。`,
    title: "删除数据库结构",
    type: "warning",
  });
}

async function restoreDatabaseSchema() {
  if (!databaseSchema.value?.id || !permissions.value.Restore) {
    return;
  }
  try {
    databaseSchema.value = await metadataClient.api.database.restoreDatabaseSchema(
      databaseSchema.value.id
    );
    toast.success("数据库结构已恢复");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "恢复失败");
  }
}

function onImport() {
  toast.info("数据库结构 CSV 导入流程待接入，当前不会模拟上传成功");
}

function onFeedCountUpdate(counts: FeedCounts) {
  feedCount.value = counts;
}

function handleDatabaseSchemaSaved(updatedDatabaseSchema: DatabaseSchemaEntity) {
  databaseSchema.value = databaseSchema.value
    ? { ...databaseSchema.value, ...updatedDatabaseSchema }
    : updatedDatabaseSchema;
}

function handleProfilerSettingsSaved(config: Record<string, unknown>) {
  if (databaseSchema.value) {
    databaseSchema.value = {
      ...databaseSchema.value,
      databaseSchemaProfilerConfig: config,
    };
  }
  void loadDetails();
}
</script>

<template>
  <!-- 嵌入形态平铺壳（无 Shell 的 overflow-y-auto/min-h-full padding，避免右内容区
      多出页头高度的垂直滚动条）；路由形态保持 ServiceDetailShell -->
  <component :is="props.embedded ? 'div' : ServiceDetailShell" :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : undefined">
    <template v-if="!props.embedded" #header>
      <DatabaseSchemaDetailHeader
        v-if="databaseSchema"
        :database-schema="databaseSchema"
        :open-task-count="feedCount.openTaskCount"
        :permissions="permissions"
        @delete="confirmDelete"
        @edit="openEdit"
        @edit-lineage="openLineageEdit"
        @import="onImport"
        @profiler-settings="profilerSettingsOpen = true"
        @restore="restoreDatabaseSchema" />
    </template>

    <!-- 嵌入态页头行 -->
    <div class="shrink-0 border-b px-4 pb-3 pt-4" v-if="props.embedded">
      <DatabaseSchemaDetailHeader
        v-if="databaseSchema"
        class="min-w-0"
        :database-schema="databaseSchema"
        :open-task-count="feedCount.openTaskCount"
        :permissions="permissions"
        @delete="confirmDelete"
        @edit="openEdit"
        @edit-lineage="openLineageEdit"
        @import="onImport"
        @profiler-settings="profilerSettingsOpen = true"
        @restore="restoreDatabaseSchema" />
    </div>

    <DatabaseSchemaEditDialog v-model:open="editOpen" :focus="editFocus" :database-schema="databaseSchema" :permissions="permissions" @saved="handleDatabaseSchemaSaved" />

    <DatabaseProfilerSettingsDialog
      entity-type="databaseSchema"
      v-model:open="profilerSettingsOpen"
      :entity="databaseSchema"
      @saved="handleProfilerSettingsSaved" />

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorStatus === 403" />
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
        <h2 class="mt-3 text-base font-semibold">
          {{ errorStatus === 403 ? "无查看权限" : errorStatus === 404 ? "数据库结构不存在" : "数据库结构详情加载失败" }}
        </h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.ViewBasic">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该数据库结构的基础权限。</p>
      </div>
    </div>

    <DatabaseSchemaDetailTabs
      v-else-if="databaseSchema"
      v-model="activeDetailTab"
      class="min-h-0 flex-1 overflow-hidden px-4 pb-4"
      :feed-count="feedCount.totalCount"
      :permissions="permissions"
      :stored-procedure-count="storedProcedureCount"
      :table-count="tableCount">
      <template #overview>
        <DatabaseSchemaOverviewTab :database-schema="databaseSchema" :permissions="permissions" />
      </template>
      <template #tables>
        <DatabaseTablesTab
          :database-schema="databaseSchema"
          :interactive="Boolean(selectNode)"
          :permissions="permissions"
          @count-change="tableCount = $event"
          @row-activate="(fqn) => selectNode?.('table', fqn, 'databases')" />
      </template>
      <template #stored_procedure>
        <StoredProcedureTab :database-schema="databaseSchema" :permissions="permissions" @count-change="storedProcedureCount = $event" />
      </template>
      <template #activity_feed>
        <EntityActivityFeedTab
          entity-type="databaseSchema"
          :deleted="databaseSchema.deleted"
          :entity-fqn="databaseSchemaFqn"
          :entity-id="databaseSchema.id"
          :feed-count="feedCount"
          @feed-update="loadFeedCount"
          @update-entity-details="loadDetails"
          @update-feed-count="onFeedCountUpdate" />
      </template>
      <template #contract>
        <EntityContractsTab
          entity-type="databaseSchema"
          :can-edit="permissions.EditAll"
          :entity-id="databaseSchema.id"
          :entity-name="databaseSchemaDisplayName(databaseSchema)" />
      </template>
      <template #custom_properties>
        <EntityCustomPropertiesTab
          entity-type="databaseSchema"
          :entity="databaseSchema"
          :has-edit-access="permissions.EditCustomFields && !databaseSchema.deleted"
          :has-permission="permissions.ViewCustomFields"
          @updated="databaseSchema = { ...databaseSchema, extension: $event }" />
      </template>
    </DatabaseSchemaDetailTabs>
  </component>
</template>
