<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { ApiError, type FeedCountResponse, type Metric, metadataClient } from "@/ontology/api/om";
import MetricAnnouncementDrawer from "@/ontology/components/om/governance/metrics/MetricAnnouncementDrawer.vue";
import MetricDialog from "@/ontology/components/om/governance/metrics/MetricDialog.vue";
import EntityActivityFeedTab, {
  type FeedCounts,
} from "@/ontology/components/om/settings/services/common/activity-feed/EntityActivityFeedTab.vue";
import EntityCustomPropertiesTab from "@/ontology/components/om/settings/services/common/custom-properties/EntityCustomPropertiesTab.vue";
import EntityLineageTab from "@/ontology/components/om/settings/services/common/lineage/EntityLineageTab.vue";
import ServiceDetailShell from "@/ontology/components/om/settings/services/common/service-detail/ServiceDetailShell.vue";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import MetricAssetsTab from "./MetricAssetsTab.vue";
import MetricDetailHeader from "./MetricDetailHeader.vue";
import MetricDetailTabs from "./MetricDetailTabs.vue";
import MetricExpressionTab from "./MetricExpressionTab.vue";
import MetricObservabilityTab from "./MetricObservabilityTab.vue";
import MetricOverviewTab from "./MetricOverviewTab.vue";
import {
  isMetricDetailTab,
  METRIC_DETAIL_DEFAULT_TAB,
  type MetricDetailTab,
  metricDetailPath,
  metricDisplayName,
  metricFqn,
  resolveMetricDetailPermissions,
  visibleMetricDetailTabs,
} from "./metric-detail-types";

const props = defineProps<{
  fqn: string;
}>();

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const messageBox = useMessageBox();

const loading = ref(false);
const errorMessage = ref("");
const errorStatus = ref<number>();
const metric = ref<Metric>();
const feedCount = ref<FeedCounts>(emptyFeedCounts());
const announcementOpen = ref(false);
const dialogRef = ref<InstanceType<typeof MetricDialog>>();

const permissions = computed(() => resolveMetricDetailPermissions(metric.value, userStore.user));
const entityFqn = computed(
  () => metric.value?.fullyQualifiedName || metric.value?.name || props.fqn
);
const activeDetailTab = computed<MetricDetailTab>({
  get() {
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    const visibleTabs = visibleMetricDetailTabs(permissions.value);
    const firstVisible = visibleTabs[0]?.value ?? METRIC_DETAIL_DEFAULT_TAB;
    if (!isMetricDetailTab(requested)) {
      return firstVisible;
    }
    return visibleTabs.some((tab) => tab.value === requested) ? requested : firstVisible;
  },
  set(value) {
    void router.replace({
      path: route.path,
      query: { ...route.query, detailTab: value },
    });
  },
});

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

watch(
  () => props.fqn,
  () => {
    void loadDetails();
  },
  { immediate: true }
);

watch(
  () => [metric.value?.id, entityFqn.value] as const,
  () => {
    void loadFeedCount();
  }
);

useAppBreadcrumbs(() => [
  { label: "数据治理" },
  { label: "指标", to: "/ontology/governance/metrics" },
  { label: metric.value ? metricDisplayName(metric.value) : props.fqn },
]);

async function loadDetails(
  options: { clearOnError?: boolean; showLoading?: boolean; silent?: boolean } = {}
) {
  if (!props.fqn) {
    errorMessage.value = "指标路径不合法";
    metric.value = undefined;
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
    metric.value = await metadataClient.api.metrics.getMetricByFqn(props.fqn, {
      fields: [
        "owners",
        "followers",
        "tags",
        "domains",
        "dataProducts",
        "votes",
        "extension",
        "relatedMetrics",
        "reviewers",
        "certification",
      ],
      include: "all",
    });
  } catch (error) {
    if (clearOnError) {
      metric.value = undefined;
    }
    if (!silent) {
      errorStatus.value = error instanceof ApiError ? error.status : undefined;
      errorMessage.value = error instanceof Error ? error.message : "指标详情加载失败";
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
  if (!entityFqn.value) {
    feedCount.value = emptyFeedCounts();
    return;
  }
  try {
    const response = await metadataClient.api.database.getActivityCount({
      entityFqn: entityFqn.value,
      entityType: "metric",
    });
    feedCount.value = normalizeFeedCounts(response);
  } catch {
    feedCount.value = emptyFeedCounts();
  }
}

function openEditDialog() {
  if (!metric.value || metric.value.deleted || !permissions.value.EditAll) {
    return;
  }
  dialogRef.value?.openEditDialog(metric.value);
}

function openAnnouncementDrawer() {
  if (!metric.value || metric.value.deleted || !permissions.value.ViewAll) {
    return;
  }
  announcementOpen.value = true;
}

function confirmDelete() {
  if (!metric.value?.id || !permissions.value.Delete) {
    return;
  }
  const name = metricDisplayName(metric.value);
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !metric.value?.id) {
        done();
        return;
      }
      metadataClient.api.metrics
        .deleteMetric(metric.value.id, {
          hardDelete: false,
          recursive: true,
        })
        .then(async () => {
          toast.success("指标已删除");
          await reloadAfterDelete();
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除指标失败"))
        .finally(() => done());
    },
    confirmText: "删除",
    content: `确定删除 ${name} 吗？默认执行软删除，软删除后可以恢复。`,
    title: "删除指标",
    type: "warning",
  });
}

async function reloadAfterDelete() {
  try {
    await loadDetails({
      clearOnError: false,
      showLoading: false,
      silent: true,
    });
    if (metric.value) {
      metric.value = { ...metric.value, deleted: true };
    }
  } catch {
    await router.replace("/ontology/governance/metrics");
  }
}

async function handleMetricSaved(updatedMetric: Metric) {
  metric.value = metric.value ? { ...metric.value, ...updatedMetric } : updatedMetric;
  const nextFqn = metricFqn(updatedMetric);
  if (nextFqn && nextFqn !== props.fqn) {
    await router.replace({
      path: metricDetailPath(updatedMetric),
      query: route.query,
    });
    return;
  }
  await refreshDetails();
}

function onFeedCountUpdate(counts: FeedCounts) {
  feedCount.value = counts;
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

function normalizeFeedCounts(response: FeedCountResponse): FeedCounts {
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
      totalCount:
        item.totalCount ?? item.total ?? item.count ?? conversationCount + totalTasksCount,
      totalTasksCount,
    };
  }, emptyFeedCounts());
}
</script>

<template>
  <ServiceDetailShell>
    <template #header>
      <MetricDetailHeader
        v-if="metric"
        :metric="metric"
        :permissions="permissions"
        @announcement="openAnnouncementDrawer"
        @delete="confirmDelete"
        @edit="openEditDialog" />
    </template>

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorStatus === 403" />
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
        <h2 class="mt-3 text-base font-semibold">
          {{ errorStatus === 403 ? "无查看权限" : errorStatus === 404 ? "指标不存在" : "指标详情加载失败" }}
        </h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.ViewBasic">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该指标的基础权限。</p>
      </div>
    </div>

    <MetricDetailTabs v-else-if="metric" v-model="activeDetailTab" :feed-count="feedCount.totalCount" :permissions="permissions">
      <template #overview>
        <MetricOverviewTab :metric="metric" />
      </template>
      <template #expression>
        <MetricExpressionTab :can-edit="permissions.EditAll && !metric.deleted" :metric="metric" @saved="handleMetricSaved" />
      </template>
      <template #assets>
        <MetricAssetsTab :can-edit="permissions.EditAll && !metric.deleted" :metric="metric" />
      </template>
      <template #observability>
        <MetricObservabilityTab :metric="metric" />
      </template>
      <template #activity_feed>
        <EntityActivityFeedTab
          entity-type="metric"
          :deleted="metric.deleted"
          :entity-fqn="entityFqn"
          :entity-id="metric.id"
          :feed-count="feedCount"
          @feed-update="loadFeedCount"
          @update-entity-details="refreshDetails"
          @update-feed-count="onFeedCountUpdate" />
      </template>
      <template #lineage>
        <EntityLineageTab entity-type="metric" :entity="metric" :permissions="permissions" />
      </template>
      <template #custom_properties>
        <EntityCustomPropertiesTab
          entity-type="metric"
          :entity="metric"
          :has-edit-access="permissions.EditCustomFields && !metric.deleted"
          :has-permission="permissions.ViewCustomFields"
          @updated="metric = { ...metric, extension: $event }" />
      </template>
    </MetricDetailTabs>

    <MetricDialog ref="dialogRef" @saved="handleMetricSaved" />
    <MetricAnnouncementDrawer v-model:open="announcementOpen" :metric="metric" />
  </ServiceDetailShell>
</template>
