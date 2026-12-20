<template>
  <!-- 嵌入形态平铺壳（无 Shell 的 overflow-y-auto/min-h-full padding，避免右内容区
      分页条被滚出界）；路由形态保持 ServiceDetailShell -->
  <component :is="props.embedded ? 'div' : ServiceDetailShell" :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : undefined">
    <template v-if="!props.embedded" #header>
      <ServiceDetailHeader
        v-if="service"
        :entity-type="config.serviceType"
        :permissions="permissions"
        :service="service"
        :service-category="config.serviceCategory"
        @delete="confirmDelete"
        @edit="editOpen = true"
        @import="notImplemented('导入')"
        @restore="restoreService" />
    </template>

    <!-- 嵌入态页头行 -->
    <div class="shrink-0 border-b px-4 pb-3 pt-4" v-if="props.embedded">
      <ServiceDetailHeader
        v-if="service"
        class="min-w-0"
        :entity-type="config.serviceType"
        :permissions="permissions"
        :service="service"
        :service-category="config.serviceCategory"
        @delete="confirmDelete"
        @edit="editOpen = true"
        @import="notImplemented('导入')"
        @restore="restoreService" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <h2 class="mt-3 text-base font-semibold">服务详情加载失败</h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.view">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该服务的权限。</p>
      </div>
    </div>

    <ServiceDetailTabs
      v-else-if="service"
      v-model="activeDetailTab"
      class="min-h-0 flex-1 px-4 pb-4"
      :agents-count="agentsCount"
      :asset-count="assetCount"
      :asset-label="config.assetLabel"
      :asset-tab="config.assetTab"
      :show-agents="permissions.viewAgents"
      :show-connection="permissions.viewConnection">
      <!-- 概览 -->
      <template #insights>
        <ServiceInsightsTab :pipelines="pipelines" :service="service" :service-category="config.serviceCategory" />
      </template>
      <!-- 资产 -->
      <template #[assetTab]>
        <ServiceAssetListTab
          :asset-label="config.assetLabel"
          :empty-text="config.assetEmptyText"
          :entity-type="config.assetEntityType"
          :icon="config.icon"
          :interactive="Boolean(selectNode)"
          :permissions="permissions"
          :search-index="config.assetSearchIndex"
          :service="service"
          @count-change="assetCount = $event"
          @row-activate="(fqn) => selectNode?.(config.assetEntityType, fqn, config.tab)" />
      </template>
      <!-- 代理 -->
      <template #agents>
        <ServiceAgentsTab :permissions="permissions" :service="service" :service-category="config.serviceCategory" @count-change="agentsCount = $event" @loaded="pipelines = $event" />
      </template>
      <!-- 连接配置 -->
      <template #connection>
        <ServiceConnectionTab :permissions="permissions" :service="service" :service-category="config.serviceCategory" @saved="handleServiceSaved" />
      </template>
    </ServiceDetailTabs>

    <ServiceEditDialog v-model:open="editOpen" :permissions="permissions" :service="service" :service-category="config.serviceCategory" @saved="handleServiceSaved" />
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, inject, ref, watch, watchEffect } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import {
  type IngestionPipelineEntity,
  metadataClient,
  type ServiceEntity,
} from "@/ontology/api/om";
import { CONNECTION_SELECT_NODE_KEY } from "@/ontology/components/om/connections/connection-select-node";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import type { ServiceDetailCategoryConfig } from "../../service-detail-category-configs";
import ServiceAgentsTab from "../agents/ServiceAgentsTab.vue";
import ServiceAssetListTab from "../asset/ServiceAssetListTab.vue";
import ServiceConnectionTab from "../connection/ServiceConnectionTab.vue";
import ServiceInsightsTab from "../insights/ServiceInsightsTab.vue";
import { resolveServiceDetailPermissions } from "../service-permissions";
import ServiceDetailHeader from "./ServiceDetailHeader.vue";
import ServiceDetailShell from "./ServiceDetailShell.vue";
import ServiceDetailTabs from "./ServiceDetailTabs.vue";
import ServiceEditDialog from "./ServiceEditDialog.vue";
import {
  buildServiceAssetSearchQueryFilter,
  DATABASE_SERVICE_FIELDS,
  INGESTION_PIPELINE_FIELDS,
  type ServiceDetailTab,
  searchTotal,
  serviceDisplayName,
} from "./service-detail-utils";

const props = defineProps<{
  config: ServiceDetailCategoryConfig;
  /** 嵌入形态（连接库右内容区）：页签本地态，不写路由与面包屑（骨架层统一设置） */
  embedded?: boolean;
  fqn: string;
}>();

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const messageBox = useMessageBox();
const loading = ref(false);
const errorMessage = ref("");
const service = ref<ServiceEntity>();
const pipelines = ref<IngestionPipelineEntity[]>([]);
const assetCount = ref<number | undefined>();
const agentsCount = ref<number | undefined>();
const editOpen = ref(false);
let countsLoadId = 0;

const assetTab = computed(() => props.config.assetTab);
/** 连接库右内容区行选中回调（嵌入形态由骨架层 provide；整页形态为 undefined） */
const selectNode = inject(CONNECTION_SELECT_NODE_KEY, undefined);
/** 嵌入态页签本地值（路由态走 ?detailTab= 同步） */
const embeddedTab = ref<ServiceDetailTab>("insights");
const permissions = computed(() => resolveServiceDetailPermissions(service.value, userStore.user));
const activeDetailTab = computed<ServiceDetailTab>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    if (
      requested === assetTab.value ||
      requested === "agents" ||
      requested === "connection" ||
      requested === "insights"
    ) {
      if (requested === "agents" && !permissions.value.viewAgents) {
        return "insights";
      }
      if (requested === "connection" && !permissions.value.viewConnection) {
        return "insights";
      }
      return requested;
    }
    return "insights";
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
    { label: props.config.breadcrumbLabel, to: `/ontology/connections?type=${props.config.tab}` },
    { label: service.value ? serviceDisplayName(service.value) : props.fqn },
  ]);
}

watchEffect(async () => {
  if (!props.fqn) {
    errorMessage.value = "服务路径不合法";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    const response = await metadataClient.api.settingsServices.getServiceByFqn(
      props.config.serviceCategory,
      props.fqn,
      {
        fields: DATABASE_SERVICE_FIELDS,
        include: "all",
        includeRelations: "owners:non-deleted,experts:non-deleted",
      }
    );
    service.value = response;
    void prefetchTabCounts(response);
  } catch (error) {
    service.value = undefined;
    errorMessage.value = error instanceof Error ? error.message : "服务详情加载失败";
  } finally {
    loading.value = false;
  }
});

function notImplemented(action: string) {
  toast.info(`${action}能力待接入后端保存流程`);
}

function handleServiceSaved(saved: ServiceEntity) {
  service.value = saved;
  void prefetchTabCounts(saved);
}

async function prefetchTabCounts(serviceEntity: ServiceEntity) {
  const loadId = ++countsLoadId;
  assetCount.value = undefined;
  agentsCount.value = undefined;
  const serviceFqn = serviceEntity.fullyQualifiedName || serviceEntity.name;

  const [assetResult, agentsResult] = await Promise.allSettled([
    props.config.assetSearchIndex
      ? metadataClient.api.settingsServices.searchSettingsEntities({
          deleted: false,
          from: 0,
          limit: 0,
          query: "",
          queryFilter: buildServiceAssetSearchQueryFilter(serviceFqn, ""),
          searchIndex: props.config.assetSearchIndex,
          trackTotalHits: true,
        })
      : Promise.resolve({ hits: { hits: [], total: { value: 0 } } }),
    resolveServiceDetailPermissions(serviceEntity, userStore.user).viewAgents
      ? metadataClient.api.settingsServices.listIngestionPipelines({
          fields: INGESTION_PIPELINE_FIELDS,
          limit: 1,
          service: serviceFqn,
          serviceType: props.config.serviceType,
        })
      : Promise.resolve({ data: [], paging: { total: undefined } }),
  ]);

  if (loadId !== countsLoadId) {
    return;
  }

  if (assetResult.status === "fulfilled") {
    assetCount.value = searchTotal(assetResult.value.hits.total);
  }
  if (agentsResult.status === "fulfilled") {
    agentsCount.value = agentsResult.value.paging?.total ?? agentsResult.value.data.length;
  }
}

function confirmDelete() {
  if (!service.value?.id || !permissions.value.delete) {
    return;
  }
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !service.value?.id) {
        done();
        return;
      }
      metadataClient.api.settingsServices
        .deleteService(props.config.serviceCategory, service.value.id, {
          hardDelete: false,
          recursive: true,
        })
        .then(async () => {
          service.value = await metadataClient.api.settingsServices.getServiceByFqn(
            props.config.serviceCategory,
            props.fqn,
            {
              fields: DATABASE_SERVICE_FIELDS,
              include: "all",
              includeRelations: "owners:non-deleted,experts:non-deleted",
            }
          );
          toast.success("服务已删除");
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除失败"))
        .finally(() => done());
    },
    content: "确定删除该服务吗？软删除后可通过恢复操作还原。",
    title: "删除服务",
    type: "warning",
  });
}

async function restoreService() {
  if (!service.value?.id || !permissions.value.restore) {
    return;
  }
  try {
    service.value = await metadataClient.api.settingsServices.restoreService(
      props.config.serviceCategory,
      service.value.id
    );
    toast.success("服务已恢复");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "恢复失败");
  }
}
</script>
