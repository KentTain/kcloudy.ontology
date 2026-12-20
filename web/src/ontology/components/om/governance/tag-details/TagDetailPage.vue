<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { type FeedCountResponse, metadataClient, type Tag } from "@/ontology/api/om";
import AssetSelectionModal from "@/ontology/components/om/asset-manager/AssetSelectionModal.vue";
import type { AssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-types";
import { assetToEntityReference } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import TagFormDialog from "@/ontology/components/om/governance/categories/TagFormDialog.vue";
import EntityActivityFeedTab, {
  type FeedCounts,
} from "@/ontology/components/om/settings/services/common/activity-feed/EntityActivityFeedTab.vue";
import ServiceDetailShell from "@/ontology/components/om/settings/services/common/service-detail/ServiceDetailShell.vue";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import TagAssetsTab from "./TagAssetsTab.vue";
import TagDataObservabilityTab from "./TagDataObservabilityTab.vue";
import TagDetailHeader from "./TagDetailHeader.vue";
import TagDetailTabs from "./TagDetailTabs.vue";
import TagOverviewTab from "./TagOverviewTab.vue";
import {
  buildTagAssetCountSearchParams,
  escapeHtml,
  isSystemProvider,
  resolveTagDetailPermissions,
  TAG_DETAIL_DEFAULT_TAB,
  type TagDetailTab,
  tagDetailPath,
  tagDisplayName,
  tagFqn,
} from "./tag-detail-types";
import { useTagDetail } from "./use-tag-detail";

const props = defineProps<{
  fqn: string;
  tab: TagDetailTab;
}>();

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const messageBox = useMessageBox();
const tagDialogRef = ref<InstanceType<typeof TagFormDialog>>();
const assetCount = ref<number | undefined>();
const feedCount = ref<FeedCounts>(emptyFeedCounts());
const deleting = ref(false);
const addingAssets = ref(false);
const assetSelectionOpen = ref(false);
const assetRefreshKey = ref(0);
let assetCountRequestId = 0;

const {
  entityFqn,
  errorMessage,
  errorStatus,
  loadDetails,
  loading,
  operating,
  parentClassification,
  parentFqn,
  refreshDetails,
  applySavedTag,
  tag,
  toggleDisabled,
} = useTagDetail(() => props.fqn);

const permissions = computed(() =>
  resolveTagDetailPermissions(tag.value, parentClassification.value, userStore.user)
);
const busy = computed(() => operating.value || deleting.value || addingAssets.value);
const activeDetailTab = computed<TagDetailTab>({
  get() {
    return props.tab || TAG_DETAIL_DEFAULT_TAB;
  },
  set(value) {
    void router.replace({
      path: tagDetailPath(entityFqn.value || props.fqn, value),
      query: route.query,
    });
  },
});

watch(
  () => [tag.value?.id, entityFqn.value] as const,
  () => {
    void loadFeedCount();
  }
);

watch(
  () => entityFqn.value,
  (nextFqn, previousFqn) => {
    if (previousFqn !== undefined && nextFqn !== previousFqn) {
      assetCount.value = undefined;
    }
    void loadAssetCount(nextFqn);
    if (nextFqn && nextFqn !== props.fqn) {
      void router.replace({
        path: tagDetailPath(nextFqn, activeDetailTab.value),
        query: route.query,
      });
    }
  },
  { immediate: true }
);

async function loadAssetCount(fqnValue = entityFqn.value) {
  const requestId = ++assetCountRequestId;
  if (!fqnValue) {
    assetCount.value = undefined;
    return;
  }

  try {
    const response = await metadataClient.api.search.query(
      buildTagAssetCountSearchParams(fqnValue)
    );
    if (requestId === assetCountRequestId) {
      assetCount.value = response.hits.total.value;
    }
  } catch {
    if (requestId === assetCountRequestId) {
      assetCount.value = undefined;
    }
  }
}

useAppBreadcrumbs(() => [
  { label: "数据治理" },
  { label: "分类", to: "/ontology/governance/categories" },
  {
    label: parentClassification.value
      ? tagDisplayName(parentClassification.value)
      : parentFqn.value || "所属分类",
    to: parentFqn.value
      ? `/ontology/governance/categories?classification=${encodeURIComponent(parentFqn.value)}`
      : "/ontology/governance/categories",
  },
  { label: tag.value ? tagDisplayName(tag.value) : "标签详情" },
]);

async function loadFeedCount() {
  if (!entityFqn.value) {
    feedCount.value = emptyFeedCounts();
    return;
  }
  try {
    const response = await metadataClient.api.feed.getActivityCount({
      entityFqn: entityFqn.value,
      entityType: "tag",
    });
    feedCount.value = normalizeFeedCounts(response);
  } catch {
    feedCount.value = emptyFeedCounts();
  }
}

function openEditDialog() {
  if (!tag.value || !permissions.value.EditAll) {
    toast.error("当前标签不可编辑");
    return;
  }
  tagDialogRef.value?.openEditDialog(tag.value);
}

async function handleTagSaved(saved: Tag) {
  applySavedTag(saved);
  const nextFqn = tagFqn(saved);
  if (nextFqn && nextFqn !== props.fqn) {
    await router.replace({
      path: tagDetailPath(nextFqn, activeDetailTab.value),
      query: route.query,
    });
    return;
  }
  await refreshDetails();
}

async function handleToggleDisabled() {
  if (!permissions.value.ToggleDisabled) {
    toast.error("当前标签无法更新状态");
    return;
  }
  await toggleDisabled();
}

async function handleAssetsSelected(assets: AssetRecord[]) {
  const currentTag = tag.value;
  if (!currentTag?.id || assets.length === 0) {
    return;
  }

  addingAssets.value = true;
  try {
    await metadataClient.api.categories.addAssetsToTag(
      currentTag.id,
      assets.map(assetToEntityReference)
    );
    toast.success(`已添加 ${assets.length} 个资产`);
    assetSelectionOpen.value = false;
    await refreshDetails();
    await loadAssetCount();
    assetRefreshKey.value += 1;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "添加资产失败");
  } finally {
    addingAssets.value = false;
  }
}

function confirmDelete() {
  const currentTag = tag.value;
  if (!currentTag?.id || !permissions.value.Delete) {
    toast.error("当前标签无法删除");
    return;
  }
  if (isSystemProvider(currentTag)) {
    toast.warning("系统标签不允许删除");
    return;
  }

  const tagId = currentTag.id;
  const name = escapeHtml(tagDisplayName(currentTag));
  messageBox.value?.open({
    beforeClose: (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }

      void (async () => {
        deleting.value = true;
        try {
          await metadataClient.api.categories.deleteTag(tagId);
          toast.success("标签已删除");
          done();
          await router.replace({
            path: "/ontology/governance/categories",
            query: parentFqn.value ? { classification: parentFqn.value } : undefined,
          });
        } catch (error) {
          toast.error(error instanceof Error ? error.message : "删除标签失败");
          done();
        } finally {
          deleting.value = false;
        }
      })();
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确认删除标签 <strong>${name}</strong>？该操作不可恢复。`,
    title: "删除标签",
    type: "warning",
  });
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

void [
  AlertTriangleIcon,
  AssetSelectionModal,
  EntityActivityFeedTab,
  Loader2Icon,
  ServiceDetailShell,
  ShieldAlertIcon,
  TagAssetsTab,
  TagDataObservabilityTab,
  TagDetailHeader,
  TagDetailTabs,
  TagFormDialog,
  TagOverviewTab,
  activeDetailTab,
  addingAssets,
  assetCount,
  assetRefreshKey,
  assetSelectionOpen,
  busy,
  confirmDelete,
  entityFqn,
  errorMessage,
  errorStatus,
  feedCount,
  handleAssetsSelected,
  handleTagSaved,
  handleToggleDisabled,
  loadAssetCount,
  loadDetails,
  loading,
  openEditDialog,
  parentClassification,
  permissions,
  refreshDetails,
  tag,
];
</script>

<template>
  <ServiceDetailShell>
    <template #header>
      <TagDetailHeader
        v-if="tag"
        :operating="busy"
        :parent-classification="parentClassification"
        :permissions="permissions"
        :tag="tag"
        @add-asset="assetSelectionOpen = true"
        @delete="confirmDelete"
        @edit="openEditDialog"
        @toggle-disabled="handleToggleDisabled" />
    </template>

    <TagFormDialog ref="tagDialogRef" :classification="parentClassification" @saved="handleTagSaved" />

    <AssetSelectionModal v-model:open="assetSelectionOpen" :exclude-tag-fqn="entityFqn" :submitting="addingAssets" @submit="handleAssetsSelected" />

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorStatus === 403" />
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
        <h2 class="mt-3 text-base font-semibold">
          {{ errorStatus === 403 ? "无查看权限" : errorStatus === 404 ? "标签不存在或已被删除" : "标签详情加载失败" }}
        </h2>
        <p class="mt-2 max-w-xl break-all text-sm text-muted-foreground">{{ errorMessage }}</p>
        <div class="mt-4 flex justify-center gap-2">
          <button class="text-sm text-primary hover:underline" type="button" @click="loadDetails()">重试</button>
          <RouterLink class="text-sm text-muted-foreground hover:text-primary hover:underline" to="/ontology/governance/categories"> 返回分类 </RouterLink>
        </div>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.ViewBasic">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
        <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该标签详情的基础权限。</p>
      </div>
    </div>

    <TagDetailTabs v-else-if="tag" v-model="activeDetailTab" :asset-count="assetCount" :feed-count="feedCount.totalCount">
      <template #overview>
        <TagOverviewTab :parent-classification="parentClassification" :tag="tag" />
      </template>
      <template #assets>
        <TagAssetsTab
          :refresh-key="assetRefreshKey"
          :tag-fqn="entityFqn"
          :tag-id="tag.id"
          @asset-count-change="assetCount = $event"
          @error="(error) => toast.error(error instanceof Error ? error.message : '标签资产加载失败')" />
      </template>
      <template #activity_feed>
        <EntityActivityFeedTab
          entity-label="当前标签"
          entity-type="tag"
          :deleted="tag.deleted"
          :entity-fqn="entityFqn"
          :entity-id="tag.id"
          :feed-count="feedCount"
          @feed-update="loadFeedCount"
          @update-entity-details="refreshDetails"
          @update-feed-count="feedCount = $event" />
      </template>
      <template #data_observability>
        <TagDataObservabilityTab :tag="tag" />
      </template>
    </TagDetailTabs>
  </ServiceDetailShell>
</template>
