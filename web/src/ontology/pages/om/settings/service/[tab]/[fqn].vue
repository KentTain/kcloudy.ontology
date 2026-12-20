<template>
  <ApiServiceDetailPage v-if="tab === 'api'" :fqn="fqn" />
  <DatabaseServiceDetailPage v-if="tab === 'databases'" :fqn="fqn" />
  <component :is="detailConfig?.detailComponent" v-else-if="detailConfig?.detailComponent" :fqn="fqn" />
  <GenericServiceDetailPage v-else-if="detailConfig" :config="detailConfig" :fqn="fqn" />

  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background" v-if="tab !== 'api' && tab !== 'databases' && !detailConfig">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5 md:pb-0">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div class="flex min-w-0 items-start gap-3">
          <div class="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <component class="size-5" :is="category.icon" />
          </div>
          <div class="min-w-0 space-y-1">
            <p class="text-xs font-medium text-muted-foreground">设置 / {{ category.label }}</p>
            <h1 class="truncate text-xl font-semibold tracking-normal">{{ displayName }}</h1>
            <p class="max-w-3xl text-sm text-muted-foreground">{{ service?.description || "服务详情基础页，更多资产、采集和连接配置能力待接入。" }}</p>
          </div>
        </div>
      </header>

      <section class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border bg-background p-4">
        <div class="flex min-h-80 items-center justify-center" v-if="loading">
          <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
        </div>

        <div class="flex min-h-80 items-center justify-center text-center" v-else-if="errorMessage">
          <div>
            <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
            <h2 class="mt-3 text-base font-semibold">服务详情加载失败</h2>
            <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
          </div>
        </div>

        <div class="grid max-w-4xl gap-4" v-else>
          <div class="grid gap-4 md:grid-cols-2">
            <div class="rounded-md border p-4">
              <p class="text-xs text-muted-foreground">服务类别</p>
              <p class="mt-1 text-sm font-medium">{{ category.title }}</p>
            </div>
            <div class="rounded-md border p-4">
              <p class="text-xs text-muted-foreground">服务类型</p>
              <p class="mt-1 text-sm font-medium">{{ service?.serviceType || "-" }}</p>
            </div>
            <div class="rounded-md border p-4">
              <p class="text-xs text-muted-foreground">FQN</p>
              <p class="mt-1 break-all text-sm font-medium">{{ service?.fullyQualifiedName || fqn }}</p>
            </div>
            <div class="rounded-md border p-4">
              <p class="text-xs text-muted-foreground">负责人</p>
              <p class="mt-1 text-sm font-medium">{{ owners || "-" }}</p>
            </div>
            <div class="rounded-md border p-4" v-if="service?.serviceType && !service.serviceType.startsWith('Custom')">
              <p class="text-xs text-muted-foreground">连接器依赖</p>
              <p class="mt-1">
                <ConnectorStatusBadge :connector="connectorNameForServiceType(service?.serviceType)" :connectors="ledgerConnectors" />
              </p>
            </div>
          </div>

          <div class="rounded-md border border-dashed p-4 text-sm text-muted-foreground">
            该服务类别的完整详情（资产、代理、连接配置）待接入；当前可先在列表页管理服务与采集任务。
          </div>
        </div>
      </section>
    </div>
  </main>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon } from "lucide-vue-next";
import { computed, ref, watch, watchEffect } from "vue";
import { useRoute, useRouter } from "vue-router";

import { metadataClient, type ServiceEntity, type SettingsServiceTab } from "@/ontology/api/om";
import ConnectorStatusBadge from "@/ontology/components/catalog/ConnectorStatusBadge.vue";
import ApiServiceDetailPage from "@/ontology/components/om/settings/services/api-service/ApiServiceDetailPage.vue";
import GenericServiceDetailPage from "@/ontology/components/om/settings/services/common/service-detail/GenericServiceDetailPage.vue";
import { decodeFqnRouteParam } from "@/ontology/components/om/settings/services/common/service-detail/service-detail-utils";
import DatabaseServiceDetailPage from "@/ontology/components/om/settings/services/database-service/DatabaseServiceDetailPage.vue";
import { serviceDetailCategoryConfigs } from "@/ontology/components/om/settings/services/service-detail-category-configs";
import {
  getServiceCategoryOption,
  ownerNames,
  serviceCategoryOptions,
  serviceDisplayName,
} from "@/ontology/components/om/settings/services/services-options";
import {
  connectorNameForServiceType,
  useConnectorLedger,
} from "@/ontology/components/om/settings/services/use-connector-ledger";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";

defineOptions({
  name: "SettingsServiceDetailPage",
});

const route = useRoute();
const router = useRouter();
const loading = ref(false);
const errorMessage = ref("");
const service = ref<ServiceEntity>();
const tab = computed(() => String(route.params.tab ?? "") as SettingsServiceTab);
const fqn = computed(() => decodeFqnRouteParam(route.params.fqn));
const fallbackCategory = serviceCategoryOptions[1] as NonNullable<
  (typeof serviceCategoryOptions)[number]
>;
const category = computed(() => getServiceCategoryOption(tab.value) ?? fallbackCategory);
const detailConfig = computed(() => serviceDetailCategoryConfigs[tab.value]);
const displayName = computed(() => (service.value ? serviceDisplayName(service.value) : fqn.value));
const owners = computed(() => ownerNames(service.value?.owners));
const { connectors: ledgerConnectors } = useConnectorLedger();

// 旧整页深链兼容（数据库族）：重定向连接库左树形态（?node=service::{fqn}）；
// 其余类型保持现整页形态（二期逐类接入左树后再迁移）
watch(
  [tab, fqn],
  ([nextTab, nextFqn]) => {
    if (nextTab === "databases" && nextFqn) {
      void router.replace({
        path: "/ontology/connections",
        query: { type: "databases", node: `service::${nextFqn}` },
      });
    }
  },
  { immediate: true }
);

useAppBreadcrumbs(() => {
  const base = [{ label: "连接库", to: "/ontology/connections" }];
  if (tab.value === "api") {
    return [
      ...base,
      { label: "APIs", to: "/ontology/connections?type=api" },
      { label: displayName.value },
    ];
  }
  return [
    ...base,
    {
      label: category.value.label,
      to: `/ontology/connections?type=${category.value.tab}`,
    },
    { label: displayName.value },
  ];
});

watchEffect(async () => {
  if (tab.value === "api" || tab.value === "databases" || detailConfig.value) {
    return;
  }
  if (!category.value.serviceCategory || !fqn.value) {
    errorMessage.value = "服务类别或 FQN 不合法";
    return;
  }

  loading.value = true;
  errorMessage.value = "";
  try {
    service.value = await metadataClient.api.settingsServices.getServiceByFqn(
      category.value.serviceCategory,
      fqn.value
    );
  } catch (error) {
    service.value = undefined;
    errorMessage.value = error instanceof Error ? error.message : "服务详情加载失败";
  } finally {
    loading.value = false;
  }
});

void [
  AlertTriangleIcon,
  ApiServiceDetailPage,
  ConnectorStatusBadge,
  DatabaseServiceDetailPage,
  GenericServiceDetailPage,
  Loader2Icon,
  owners,
];
</script>
