<template>
  <!-- 嵌入形态平铺壳（无 Shell 的 overflow-y-auto/min-h-full padding，避免右内容区
      分页条被滚出界）；路由形态保持 ServiceDetailShell -->
  <component :is="props.embedded ? 'div' : ServiceDetailShell" :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : undefined">
    <template v-if="!props.embedded" #header>
      <ServiceDetailHeader
        entity-type="metadataService"
        service-category="metadataServices"
        v-if="service"
        :permissions="permissions"
        :service="service"
        @delete="confirmDelete"
        @edit="editOpen = true"
        @import="notImplemented('导入')"
        @restore="restoreService" />
    </template>

    <!-- 嵌入态页头行 -->
    <div class="shrink-0 border-b px-4 pb-3 pt-4" v-if="props.embedded">
      <ServiceDetailHeader
        entity-type="metadataService"
        service-category="metadataServices"
        v-if="service"
        class="min-w-0"
        :permissions="permissions"
        :service="service"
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
        <h2 class="mt-3 text-base font-semibold">元数据服务详情加载失败</h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.view">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该元数据服务的权限。</p>
      </div>
    </div>

    <ServiceDetailTabs
      v-else-if="service"
      v-model="activeDetailTab"
      class="min-h-0 flex-1 px-4 pb-4"
      asset-label="同步资产"
      asset-tab="syncAssets"
      :show-agents="false"
      :show-connection="permissions.viewConnection">
      <!-- 概览 -->
      <template #insights>
        <ServiceInsightsTab service-category="metadataServices" :service="service" />
      </template>
      <!-- 同步资产：元数据服务无独立资产面 -->
      <template #syncAssets>
        <div class="flex min-h-80 items-center justify-center rounded-lg border border-dashed p-8 text-center">
          <div>
            <BoxIcon class="mx-auto size-8 text-muted-foreground" />
            <p class="mt-3 text-sm text-muted-foreground">
              元数据服务是外部元数据平台的同步通道，暂无独立资产面；同步的资产归属其来源服务。
            </p>
          </div>
        </div>
      </template>
      <!-- 连接配置 -->
      <template #connection>
        <ServiceConnectionTab service-category="metadataServices" :permissions="permissions" :service="service" @saved="handleServiceSaved" />
      </template>
    </ServiceDetailTabs>

    <ServiceEditDialog service-category="metadataServices" v-model:open="editOpen" :permissions="permissions" :service="service" @saved="handleServiceSaved" />
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, BoxIcon, Loader2Icon, ShieldAlertIcon } from "@lucide/vue";
import { computed, ref, watchEffect } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { metadataClient, type ServiceEntity } from "@/ontology/api/om";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import ServiceConnectionTab from "../common/connection/ServiceConnectionTab.vue";
import ServiceInsightsTab from "../common/insights/ServiceInsightsTab.vue";
import ServiceDetailHeader from "../common/service-detail/ServiceDetailHeader.vue";
import ServiceDetailShell from "../common/service-detail/ServiceDetailShell.vue";
import ServiceDetailTabs from "../common/service-detail/ServiceDetailTabs.vue";
import ServiceEditDialog from "../common/service-detail/ServiceEditDialog.vue";
import {
  DATABASE_SERVICE_FIELDS,
  type ServiceDetailTab,
  serviceDisplayName,
} from "../common/service-detail/service-detail-utils";
import { resolveServiceDetailPermissions } from "../common/service-permissions";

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
const messageBox = useMessageBox();
const loading = ref(false);
const errorMessage = ref("");
const service = ref<ServiceEntity>();
const editOpen = ref(false);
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
    if (requested === "syncAssets" || requested === "connection" || requested === "insights") {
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
  useAppBreadcrumbs(() => [
    { label: "连接库", to: "/ontology/connections" },
    { label: "元数据", to: "/ontology/connections?type=metadata" },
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
    service.value = await metadataClient.api.settingsServices.getServiceByFqn(
      "metadataServices",
      props.fqn,
      {
        fields: DATABASE_SERVICE_FIELDS,
        include: "all",
        includeRelations: "owners:non-deleted,experts:non-deleted",
      }
    );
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
        .deleteService("metadataServices", service.value.id, {
          hardDelete: false,
          recursive: true,
        })
        .then(() => toast.success("元数据服务已删除"))
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除失败"))
        .finally(() => done());
    },
    content: "确定删除该元数据服务吗？软删除后可通过恢复操作还原。",
    title: "删除元数据服务",
    type: "warning",
  });
}

async function restoreService() {
  if (!service.value?.id || !permissions.value.restore) {
    return;
  }
  try {
    service.value = await metadataClient.api.settingsServices.restoreService(
      "metadataServices",
      service.value.id
    );
    toast.success("元数据服务已恢复");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "恢复失败");
  }
}
</script>
