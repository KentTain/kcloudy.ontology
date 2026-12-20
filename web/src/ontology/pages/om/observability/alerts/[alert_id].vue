<script lang="ts" setup>
import {
  BellIcon,
  Loader2Icon,
  PencilIcon,
  RefreshCwIcon,
  RotateCwIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { type AlertEventsRecord, type EventSubscription, metadataClient } from "@/ontology/api/om";
import AlertConfiguration from "@/ontology/components/om/observability/alerts/AlertConfiguration.vue";
import AlertDetailsSkeleton from "@/ontology/components/om/observability/alerts/AlertDetailsSkeleton.vue";
import AlertDiagnosticInfo from "@/ontology/components/om/observability/alerts/AlertDiagnosticInfo.vue";
import AlertFormDialog from "@/ontology/components/om/observability/alerts/AlertFormDialog.vue";
import AlertRecentEvents from "@/ontology/components/om/observability/alerts/AlertRecentEvents.vue";
import {
  alertDisplayName,
  isSystemProvider,
  providerLabel,
} from "@/ontology/components/om/observability/alerts/alert-options";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({
  name: "AlertDetailsPage",
});

const route = useRoute();
const router = useRouter();
const messageBox = useMessageBox();
const dialogRef = ref<InstanceType<typeof AlertFormDialog>>();
const alert = ref<EventSubscription>();
const counts = ref<AlertEventsRecord>();
const loading = ref(false);
const refreshing = ref(false);
const syncing = ref(false);
const deleting = ref(false);
const activeTab = ref("configuration");

const alertFqn = computed(() => {
  const value = route.params.alert_id;
  return decodeURIComponent(Array.isArray(value) ? value.join("/") : String(value));
});
const canMutate = computed(() => !isSystemProvider(alert.value?.provider));
const breadcrumbs = computed(() => [
  { label: "通知", to: "/ontology/observability/alerts" },
  { label: alert.value ? alertDisplayName(alert.value) : alertFqn.value },
]);

useAppBreadcrumbs(breadcrumbs);

watch(
  alertFqn,
  () => {
    void fetchDetails(true);
  },
  { immediate: true }
);

async function fetchDetails(initial = false) {
  if (initial) {
    loading.value = true;
  } else {
    refreshing.value = true;
  }

  try {
    alert.value = await metadataClient.api.alerts.getAlertByFqn(alertFqn.value);
    await fetchCounts();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "通知详情加载失败");
    alert.value = undefined;
  } finally {
    loading.value = false;
    refreshing.value = false;
  }
}

async function fetchCounts() {
  if (!alert.value?.fullyQualifiedName) {
    return;
  }

  try {
    counts.value = await metadataClient.api.alerts.getAlertEventsRecord(
      alert.value.fullyQualifiedName
    );
  } catch {
    counts.value = undefined;
  }
}

function openEditDialog() {
  if (!alert.value) {
    return;
  }
  if (!canMutate.value) {
    toast.error("系统通知不允许编辑");
    return;
  }
  dialogRef.value?.openEditDialog(alert.value);
}

async function syncOffset() {
  if (!alert.value?.fullyQualifiedName) {
    return;
  }

  syncing.value = true;
  try {
    await metadataClient.api.alerts.syncOffset(alert.value.fullyQualifiedName);
    toast.success("通知 offset 已同步");
    await fetchDetails(false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "同步通知 offset 失败");
  } finally {
    syncing.value = false;
  }
}

function openDeleteConfirm() {
  if (!alert.value) {
    return;
  }
  if (!canMutate.value) {
    toast.error("系统通知不允许删除");
    return;
  }

  const current = alert.value;
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteAlert(current).finally(done);
    },
    confirmText: "删除",
    content: `确定删除通知「${alertDisplayName(current)}」吗？删除后该订阅将不再处理观测事件。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteAlert(current: EventSubscription) {
  deleting.value = true;
  try {
    await metadataClient.api.alerts.deleteAlert(current.id);
    toast.success("通知已删除");
    await router.push("/ontology/observability/alerts");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除通知失败");
  } finally {
    deleting.value = false;
  }
}

async function onDialogSaved(saved: EventSubscription) {
  alert.value = saved;
  if (saved.fullyQualifiedName && saved.fullyQualifiedName !== alertFqn.value) {
    await router.replace(
      `/ontology/observability/alerts/${encodeURIComponent(saved.fullyQualifiedName)}`
    );
  }
  await fetchDetails(false);
}

function formatCount(value?: number) {
  return value === undefined || value === null ? "--" : String(value);
}
</script>

<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5 px-0 md:px-0">
      <AlertDetailsSkeleton v-if="loading" />

      <div class="flex h-full items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground" v-else-if="!alert">
        通知不存在或无权访问
      </div>

      <template v-else>
        <div class="min-h-0 flex-1 overflow-y-auto bg-background px-4 md:px-5">
          <section class="bg-card">
            <div class="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div class="min-w-0">
                <div class="flex items-center gap-3">
                  <div class="flex size-10 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
                    <BellIcon class="size-5" />
                  </div>
                  <div class="min-w-0">
                    <h1 class="truncate text-xl font-semibold">{{ alertDisplayName(alert) }}</h1>
                    <p class="truncate text-sm text-muted-foreground">{{ alert.fullyQualifiedName ?? alert.name }}</p>
                  </div>
                </div>

                <div class="mt-3 flex flex-wrap items-center gap-2">
                  <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline">提供方：{{ providerLabel(alert.provider) }}</Badge>
                  <Badge class="h-6 px-2 leading-5 rounded-lg" variant="secondary">总事件：{{ formatCount(counts?.totalEventsCount) }}</Badge>
                  <Badge class="border-emerald-200 bg-emerald-50 text-emerald-700 h-6 px-2 leading-5 rounded-lg" variant="outline"
                    >成功：{{ formatCount(counts?.successfulEventsCount) }}</Badge
                  >
                  <Badge class="border-amber-200 bg-amber-50 text-amber-700 h-6 px-2 leading-5 rounded-lg" variant="outline"
                    >待处理：{{ formatCount(counts?.pendingEventsCount) }}</Badge
                  >
                  <Badge class="border-red-200 bg-red-50 text-red-700 h-6 px-2 leading-5 rounded-lg" variant="outline"
                    >失败：{{ formatCount(counts?.failedEventsCount) }}</Badge
                  >
                </div>
                <p class="mt-3 max-w-4xl text-sm text-muted-foreground" v-if="alert.description">
                  {{ alert.description || "暂无描述" }}
                </p>
              </div>

              <div class="flex shrink-0 flex-wrap items-center gap-2">
                <Button type="button" variant="outline" :disabled="refreshing" @click="fetchDetails(false)">
                  <Loader2Icon class="size-4 animate-spin" v-if="refreshing" />
                  <RefreshCwIcon class="size-4" v-else />
                  刷新
                </Button>
                <Button type="button" variant="outline" :disabled="syncing" @click="syncOffset">
                  <Loader2Icon class="size-4 animate-spin" v-if="syncing" />
                  <RotateCwIcon class="size-4" v-else />
                  同步
                </Button>
                <Button type="button" variant="outline" :disabled="!canMutate" @click="openEditDialog">
                  <PencilIcon class="size-4" />
                  编辑
                </Button>
                <Button type="button" variant="outline" :disabled="!canMutate || deleting" @click="openDeleteConfirm">
                  <Loader2Icon class="size-4 animate-spin" v-if="deleting" />
                  <Trash2Icon class="size-4 text-destructive" v-else />
                  删除
                </Button>
              </div>
            </div>
          </section>

          <Tabs class="mt-4 flex flex-col" v-model="activeTab">
            <TabsList class="justify-start min-w-60">
              <TabsTrigger class="font-normal" value="configuration">配置</TabsTrigger>
              <TabsTrigger class="font-normal" value="recent-events">最近事件</TabsTrigger>
              <TabsTrigger class="font-normal" value="diagnostic-info">诊断信息</TabsTrigger>
            </TabsList>

            <div class="bg-background">
              <TabsContent class="m-0" value="configuration">
                <AlertConfiguration :alert="alert" />
              </TabsContent>
              <TabsContent class="m-0" value="recent-events">
                <AlertRecentEvents :alert="alert" />
              </TabsContent>
              <TabsContent class="m-0" value="diagnostic-info">
                <AlertDiagnosticInfo :alert="alert" />
              </TabsContent>
            </div>
          </Tabs>
        </div>
      </template>
    </div>

    <AlertFormDialog ref="dialogRef" @saved="onDialogSaved" />
  </main>
</template>
