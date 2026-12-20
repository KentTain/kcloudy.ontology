<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5 md:pb-0">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between" v-if="false">
        <div class="flex min-w-0 items-start gap-3">
          <div class="min-w-0 space-y-1">
            <h1 class="truncate text-lg font-semibold tracking-normal">{{ category.title }}</h1>
            <p class="max-w-3xl text-sm text-muted-foreground">{{ category.description }}</p>
          </div>
        </div>
      </header>

      <section class="flex min-h-0 flex-1 items-center justify-center rounded-lg border bg-background p-8 text-center" v-if="!permissions.view">
        <div>
          <ShieldAlertIcon class="mx-auto size-9 text-muted-foreground" />
          <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
          <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看 {{ category.title }} 的权限。</p>
        </div>
      </section>

      <section class="flex min-h-0 flex-1 flex-col overflow-hidden bg-background" v-else>
        <Tabs class="min-h-0 flex-1 gap-0" :model-value="activeTab" @update:model-value="handleTabChange">
          <div class="shrink-0  pb-3">
            <TabsList class="grid w-fit" :style="{ gridTemplateColumns: `repeat(${allowedTabs.length}, minmax(120px, 1fr))` }">
              <TabsTrigger value="services" v-if="allowedTabs.includes('services')">服务</TabsTrigger>
              <TabsTrigger value="pipelines" v-if="allowedTabs.includes('pipelines')">工作流</TabsTrigger>
            </TabsList>
          </div>

          <div class="flex min-h-0 flex-1 items-center justify-center p-8 text-center" v-if="allowedTabs.length === 0">
            <div>
              <ShieldAlertIcon class="mx-auto size-9 text-muted-foreground" />
              <h2 class="mt-3 text-sm font-semibold">暂无可用功能</h2>
              <p class="mt-2 text-sm text-muted-foreground">当前用户无权查看该服务类别下的 tabs。</p>
            </div>
          </div>
          <TabsContent class="flex min-h-0 flex-1 flex-col overflow-hidden px-1" value="services" v-if="canShowServices">
            <ServicesTable :category="categoryWithServiceCategory" :permissions="permissions" />
          </TabsContent>
          <TabsContent class="flex min-h-0 flex-1 flex-col overflow-hidden px-1" value="pipelines" v-if="allowedTabs.includes('pipelines')">
            <PipelinesTable :default-service-type="defaultPipelineServiceType" :permissions="permissions" />
          </TabsContent>
        </Tabs>
      </section>
    </div>
  </main>
</template>

<script lang="ts" setup>
import { ShieldAlertIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ServiceCategory, SettingsServiceTab } from "@/ontology/api/om";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import PipelinesTable from "./PipelinesTable.vue";
import ServicesTable from "./ServicesTable.vue";
import {
  getServiceCategoryOption,
  pipelineServiceTypeForTab,
  resolveServicePermissions,
  type ServiceCategoryOption,
  serviceCategoryOptions,
} from "./services-options";

const props = defineProps<{
  tab: SettingsServiceTab;
  /** 嵌入形态（连接库右内容区）：面包屑由骨架层统一设置，此处不再注册 */
  embedded?: boolean;
}>();

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const fallbackCategory = serviceCategoryOptions[1] as ServiceCategoryOption;

const category = computed(() => getServiceCategoryOption(props.tab) ?? fallbackCategory);
const permissions = computed(() => resolveServicePermissions(userStore.user));
const allowedTabs = computed<Array<"services" | "pipelines">>(() => {
  if (!category.value) {
    return [];
  }

  if (props.tab === "data-observability") {
    return permissions.value.viewPipelines ? ["pipelines"] : [];
  }

  return ["services", ...(permissions.value.viewPipelines ? (["pipelines"] as const) : [])];
});
/** 嵌入态页签本地值（路由态走 ?tab= 同步） */
const embeddedTab = ref<"pipelines" | "services">("services");
const activeTab = computed(() => {
  if (props.embedded) {
    return allowedTabs.value.includes(embeddedTab.value)
      ? embeddedTab.value
      : (allowedTabs.value[0] ?? "");
  }
  const requested = Array.isArray(route.query.tab) ? route.query.tab[0] : route.query.tab;
  const fallback = allowedTabs.value[0] ?? "";

  return allowedTabs.value.includes(requested as "services" | "pipelines")
    ? String(requested)
    : fallback;
});
const canShowServices = computed(
  () => Boolean(category.value?.serviceCategory) && allowedTabs.value.includes("services")
);
/** 工作流列表预置数据源类型：跟随左侧选中类目（数据观测 = 检查组），可清除看全量 */
const defaultPipelineServiceType = computed(() => pipelineServiceTypeForTab(props.tab));
const categoryWithServiceCategory = computed(
  () =>
    category.value as ServiceCategoryOption & {
      serviceCategory: ServiceCategory;
    }
);

// 路由态才同步 ?tab=（嵌入态页签本地化，路由归骨架层管）
if (!props.embedded) {
  watch(
    [activeTab, allowedTabs],
    ([tab]) => {
      if (!tab) {
        return;
      }
      if (route.query.tab !== tab) {
        void router.replace({
          path: route.path,
          query: { ...route.query, tab },
        });
      }
    },
    { immediate: true }
  );

  useAppBreadcrumbs(() => [
    { label: "连接库", to: "/ontology/connections" },
    { label: category.value.label },
  ]);
}

function handleTabChange(value: string | number) {
  const nextTab = String(value);
  if (!allowedTabs.value.includes(nextTab as "services" | "pipelines")) {
    return;
  }

  if (props.embedded) {
    embeddedTab.value = nextTab as "pipelines" | "services";
    return;
  }

  void router.replace({
    path: route.path,
    query: { ...route.query, tab: nextTab },
  });
}
</script>
