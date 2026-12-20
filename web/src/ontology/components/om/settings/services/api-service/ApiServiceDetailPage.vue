<template>
  <!-- 嵌入形态平铺壳（无 Shell 的 overflow-y-auto/min-h-full padding，避免右内容区
      分页条被滚出界）；路由形态保持 ServiceDetailShell -->
  <component :is="props.embedded ? 'div' : ServiceDetailShell" :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : undefined">
    <template v-if="!props.embedded" #header>
      <ServiceDetailHeader
        entity-type="apiService"
        service-category="apiServices"
        v-if="service && permissions.view"
        :permissions="permissions"
        :service="service"
        @delete="confirmDelete"
        @edit="editOpen = true"
        @register-tool="openRegisterToolDialog"
        @restore="restoreService" />
    </template>

    <!-- 嵌入态页头行 -->
    <div class="shrink-0 border-b px-4 pb-3 pt-4" v-if="props.embedded">
      <ServiceDetailHeader
        entity-type="apiService"
        service-category="apiServices"
        v-if="service && permissions.view"
        class="min-w-0"
        :permissions="permissions"
        :service="service"
        @delete="confirmDelete"
        @edit="editOpen = true"
        @register-tool="openRegisterToolDialog"
        @restore="restoreService" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <h2 class="mt-3 text-base font-semibold">API 服务详情加载失败</h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.view">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该 API 服务的权限。</p>
      </div>
    </div>

    <ServiceDetailTabs
      asset-label="API 集合"
      asset-tab="apiCollections"
      v-else-if="service"
      v-model="activeDetailTab"
      class="min-h-0 flex-1 px-4 pb-4"
      :agents-count="agentsCount"
      :api-collections-count="apiCollectionsCount"
      :show-agents="permissions.viewAgents"
      :show-connection="permissions.viewConnection">
      <template #insights>
        <ServiceInsightsTab service-category="apiServices" :pipelines="pipelines" :service="service" />
      </template>

      <template #apiCollections>
        <ServiceApiCollectionsTab
          :interactive="Boolean(selectNode)"
          :permissions="permissions"
          :service="service"
          @count-change="apiCollectionsCount = $event"
          @row-activate="(fqn) => selectNode?.('apiCollection', fqn, 'api')" />
      </template>

      <template #agents>
        <ServiceAgentsTab
          service-category="apiServices"
          :permissions="permissions"
          :service="service"
          @count-change="agentsCount = $event"
          @loaded="pipelines = $event" />
      </template>

      <template #connection>
        <ServiceConnectionTab service-category="apiServices" :permissions="permissions" :service="service" @saved="handleServiceSaved" />
      </template>
    </ServiceDetailTabs>

    <ServiceEditDialog service-category="apiServices" v-model:open="editOpen" :permissions="permissions" :service="service" @saved="handleServiceSaved" />
    <RegisterApiToolDialog
      :collections="registerToolCollections"
      :service="service"
      v-if="service"
      v-model:open="registerToolOpen" />
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, inject, ref, watch } from "vue";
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
import ServiceAgentsTab from "../common/agents/ServiceAgentsTab.vue";
import ServiceApiCollectionsTab from "../common/api-collections/ServiceApiCollectionsTab.vue";
import ServiceConnectionTab from "../common/connection/ServiceConnectionTab.vue";
import ServiceInsightsTab from "../common/insights/ServiceInsightsTab.vue";
import ServiceDetailHeader from "../common/service-detail/ServiceDetailHeader.vue";
import ServiceDetailShell from "../common/service-detail/ServiceDetailShell.vue";
import ServiceDetailTabs from "../common/service-detail/ServiceDetailTabs.vue";
import ServiceEditDialog from "../common/service-detail/ServiceEditDialog.vue";
import {
  API_COLLECTION_FIELDS,
  INGESTION_PIPELINE_FIELDS,
  type ServiceDetailTab,
  serviceDisplayName,
} from "../common/service-detail/service-detail-utils";
import { resolveServiceDetailPermissions } from "../common/service-permissions";
import RegisterApiToolDialog from "./RegisterApiToolDialog.vue";

const props = defineProps<{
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
const apiCollectionsCount = ref<number | undefined>();
const agentsCount = ref<number | undefined>();
const editOpen = ref(false);
const registerToolOpen = ref(false);
const registerToolCollections = ref<string[]>([]);
let serviceLoadId = 0;
let countsLoadId = 0;
/** 嵌入态页签本地值（路由态走 ?detailTab= 同步） */
const embeddedTab = ref<ServiceDetailTab>("insights");
/** 连接库右内容区行选中回调（嵌入形态由骨架层 provide；整页形态为 undefined） */
const selectNode = inject(CONNECTION_SELECT_NODE_KEY, undefined);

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
      requested === "apiCollections" ||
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
    { label: "APIs", to: "/ontology/connections?type=api" },
    { label: service.value ? serviceDisplayName(service.value) : props.fqn },
  ]);
}

watch(
  () => props.fqn,
  async (fqn) => {
    const loadId = ++serviceLoadId;
    if (!fqn) {
      service.value = undefined;
      errorMessage.value = "服务路径不合法";
      return;
    }

    loading.value = true;
    errorMessage.value = "";
    try {
      const response = await metadataClient.api.settingsServices.getServiceByFqn(
        "apiServices",
        fqn,
        {
          fields: "owners,tags,followers,dataProducts,domains,connection",
          include: "all",
          includeRelations: "owners:non-deleted,experts:non-deleted",
        }
      );
      if (loadId !== serviceLoadId) {
        return;
      }
      service.value = response;
      void prefetchTabCounts(response);
    } catch (error) {
      if (loadId !== serviceLoadId) {
        return;
      }
      service.value = undefined;
      errorMessage.value = error instanceof Error ? error.message : "API 服务详情加载失败";
    } finally {
      if (loadId === serviceLoadId) {
        loading.value = false;
      }
    }
  },
  { immediate: true }
);

function handleServiceSaved(saved: ServiceEntity) {
  service.value = saved;
  void prefetchTabCounts(saved);
}

async function prefetchTabCounts(serviceEntity: ServiceEntity) {
  const loadId = ++countsLoadId;
  apiCollectionsCount.value = undefined;
  agentsCount.value = undefined;
  const serviceFqn = serviceEntity.fullyQualifiedName || serviceEntity.name;

  const [collectionResult, agentsResult] = await Promise.allSettled([
    metadataClient.api.settingsServices.listApiCollections({
      fields: API_COLLECTION_FIELDS,
      include: "non-deleted",
      limit: 1,
      service: serviceFqn,
    }),
    resolveServiceDetailPermissions(serviceEntity, userStore.user).viewAgents
      ? metadataClient.api.settingsServices.listIngestionPipelines({
          fields: INGESTION_PIPELINE_FIELDS,
          limit: 1,
          service: serviceFqn,
          serviceType: "apiService",
        })
      : Promise.resolve({ data: [], paging: { total: undefined } }),
  ]);

  if (loadId !== countsLoadId) {
    return;
  }

  if (collectionResult.status === "fulfilled") {
    apiCollectionsCount.value =
      collectionResult.value.paging?.total ?? collectionResult.value.data.length;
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
        .deleteService("apiServices", service.value.id, {
          hardDelete: false,
          recursive: true,
        })
        .then(async () => {
          const refreshed = await metadataClient.api.settingsServices.getServiceByFqn(
            "apiServices",
            props.fqn,
            {
              fields: "owners,tags,followers,dataProducts,domains,connection",
              include: "all",
              includeRelations: "owners:non-deleted,experts:non-deleted",
            }
          );
          service.value = refreshed;
          void prefetchTabCounts(refreshed);
          toast.success("API 服务已删除");
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除失败"))
        .finally(() => done());
    },
    content: "确定删除该 API 服务吗？软删除后可通过恢复操作还原。",
    title: "删除 API 服务",
    type: "warning",
  });
}

async function restoreService() {
  if (!service.value?.id || !permissions.value.restore) {
    return;
  }
  try {
    await metadataClient.api.settingsServices.restoreService("apiServices", service.value.id);
    service.value = await metadataClient.api.settingsServices.getServiceByFqn(
      "apiServices",
      props.fqn,
      {
        fields: "owners,tags,followers,dataProducts,domains,connection",
        include: "all",
        includeRelations: "owners:non-deleted,experts:non-deleted",
      }
    );
    toast.success("API 服务已恢复");
    void prefetchTabCounts(service.value);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "恢复失败");
  }
}

/** 打开「注册为智能体工具」弹窗并预取集合名（include_tags 收窄选项） */
async function openRegisterToolDialog() {
  registerToolOpen.value = true;
  const serviceFqn = service.value?.fullyQualifiedName || service.value?.name;
  if (!serviceFqn) {
    registerToolCollections.value = [];
    return;
  }
  try {
    const result = await metadataClient.api.settingsServices.listApiCollections({
      fields: "name",
      include: "non-deleted",
      limit: 100,
      service: serviceFqn,
    });
    registerToolCollections.value = result.data
      .map((item) => item.name)
      .filter((name): name is string => Boolean(name));
  } catch {
    registerToolCollections.value = [];
  }
}

void [
  AlertTriangleIcon,
  Loader2Icon,
  ShieldAlertIcon,
  RegisterApiToolDialog,
  ServiceAgentsTab,
  ServiceApiCollectionsTab,
  ServiceConnectionTab,
  ServiceDetailHeader,
  ServiceDetailShell,
  ServiceDetailTabs,
  ServiceEditDialog,
  ServiceInsightsTab,
  confirmDelete,
  editOpen,
  handleServiceSaved,
  openRegisterToolDialog,
  pipelines,
  registerToolCollections,
  registerToolOpen,
  restoreService,
];
</script>
