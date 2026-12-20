<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { type FeedCountResponse, type GlossaryTerm, metadataClient } from "@/ontology/api/om";
import AssetSelectionModal from "@/ontology/components/om/asset-manager/AssetSelectionModal.vue";
import type { AssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-types";
import { assetToEntityReference } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import EntityActivityFeedTab, {
  type FeedCounts,
} from "@/ontology/components/om/settings/services/common/activity-feed/EntityActivityFeedTab.vue";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import GlossaryTermFormDialog from "../GlossaryTermFormDialog.vue";
import {
  glossaryDisplayName,
  glossaryReferenceFqn,
  normalizeGlossaryFqn,
} from "../glossary-utils";
import GlossaryTermAssetsTab from "./GlossaryTermAssetsTab.vue";
import GlossaryTermChildrenTab from "./GlossaryTermChildrenTab.vue";
import GlossaryTermCustomPropertiesTab from "./GlossaryTermCustomPropertiesTab.vue";
import GlossaryTermDataObservabilityTab from "./GlossaryTermDataObservabilityTab.vue";
import GlossaryTermDetailHeader from "./GlossaryTermDetailHeader.vue";
import GlossaryTermDetailTabs from "./GlossaryTermDetailTabs.vue";
import GlossaryTermOverviewTab from "./GlossaryTermOverviewTab.vue";
import GlossaryTermRelationGraphTab from "./GlossaryTermRelationGraphTab.vue";
import {
  buildGlossaryTermAssetCountSearchParams,
  escapeHtml,
  GLOSSARY_TERM_ASSET_SELECTION_EXCLUDED_ENTITY_TYPES,
  GLOSSARY_TERM_ASSET_SELECTION_SEARCH_INDEX,
  GLOSSARY_TERM_DETAIL_DEFAULT_TAB,
  type GlossaryTermDetailTab,
  resolveGlossaryTermDetailPermissions,
  termDetailPath,
  termDisplayName,
  termFqn,
} from "./glossary-term-detail-types";
import { useGlossaryTermDetail } from "./use-glossary-term-detail";

const props = defineProps<{
  fqn: string;
  tab: GlossaryTermDetailTab;
  /** 合并页左侧树收起后，头部开关按钮保证侧栏可再展开 */
  showToggle?: boolean;
  sideBarOpen?: boolean;
}>();

const emit = defineEmits<{
  "structure-changed": [glossaryFqn: string];
  "toggle-sidebar": [];
}>();

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const messageBox = useMessageBox();
const termDialogRef = ref<InstanceType<typeof GlossaryTermFormDialog>>();
const childrenTabRef = ref<InstanceType<typeof GlossaryTermChildrenTab>>();
const assetCount = ref<number>();
const feedCount = ref<FeedCounts>(emptyFeedCounts());
const feedCountKnown = ref(false);
const deleting = ref(false);
const addingAssets = ref(false);
const assetSelectionOpen = ref(false);
const assetRefreshKey = ref(0);
let assetCountRequestId = 0;
let feedCountRequestId = 0;

const {
  applySavedTerm,
  entityFqn,
  errorMessage,
  errorStatus,
  glossary,
  glossaryFqn,
  loadDetails,
  loading,
  refreshDetails,
  term,
  updateChildrenCount,
} = useGlossaryTermDetail(() => props.fqn);

const permissions = computed(() =>
  resolveGlossaryTermDetailPermissions(term.value, glossary.value, userStore.user)
);
const busy = computed(() => deleting.value || addingAssets.value);
const termGlossaryId = computed(() => {
  if (glossary.value?.id) {
    return glossary.value.id;
  }
  const reference = term.value?.glossary;
  return reference && typeof reference !== "string" ? reference.id : undefined;
});
const activeDetailTab = computed<GlossaryTermDetailTab>({
  get: () => props.tab || GLOSSARY_TERM_DETAIL_DEFAULT_TAB,
  set(value) {
    void router.replace({
      path: termDetailPath(entityFqn.value || props.fqn, value),
      query: route.query,
    });
  },
});

// 页级面包屑：数据治理 > 业务术语 > 所属库 > 当前术语（面板卸载即清空，回库模式无面包屑）
useAppBreadcrumbs(() => [
  { label: "数据治理" },
  { label: "业务术语", to: "/ontology/governance/glossary" },
  {
    label: glossary.value ? glossaryDisplayName(glossary.value) : glossaryFqn.value || "所属业务术语",
    to: glossaryFqn.value
      ? `/ontology/governance/glossary?glossary=${encodeURIComponent(glossaryFqn.value)}`
      : "/ontology/governance/glossary",
  },
  { label: term.value ? termDisplayName(term.value) : "术语详情" },
]);

watch(
  () => entityFqn.value,
  (nextFqn, previousFqn) => {
    if (previousFqn !== undefined && nextFqn !== previousFqn) {
      assetCount.value = undefined;
      feedCount.value = emptyFeedCounts();
      feedCountKnown.value = false;
    }
    void loadAssetCount(nextFqn);
    void loadFeedCount(nextFqn);
    if (nextFqn && nextFqn !== props.fqn) {
      void router.replace({
        path: termDetailPath(nextFqn, activeDetailTab.value),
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
      buildGlossaryTermAssetCountSearchParams(fqnValue)
    );
    if (requestId === assetCountRequestId && entityFqn.value === fqnValue) {
      assetCount.value = response.hits.total.value;
    }
  } catch {
    if (requestId === assetCountRequestId) {
      assetCount.value = undefined;
    }
  }
}

async function loadFeedCount(fqnValue = entityFqn.value) {
  const requestId = ++feedCountRequestId;
  if (!fqnValue) {
    feedCount.value = emptyFeedCounts();
    feedCountKnown.value = false;
    return;
  }
  try {
    const response = await metadataClient.api.feed.getActivityCount({
      entityFqn: fqnValue,
      entityType: "glossaryTerm",
    });
    if (requestId === feedCountRequestId && entityFqn.value === fqnValue) {
      feedCount.value = normalizeFeedCounts(response);
      feedCountKnown.value = true;
    }
  } catch {
    if (feedCountRequestId === requestId && entityFqn.value === fqnValue) {
      feedCount.value = emptyFeedCounts();
      feedCountKnown.value = false;
    }
  }
}

function openEditDialog(target = term.value) {
  if (!target) {
    return;
  }
  const editingCurrent = target.id === term.value?.id;
  if (editingCurrent && !permissions.value.EditAll) {
    toast.error("当前术语不可编辑");
    return;
  }
  void termDialogRef.value?.openEditDialog(target);
}

function openCreateChild(parent: GlossaryTerm) {
  if (!glossary.value || glossary.value.disabled) {
    toast.warning("所属业务术语已禁用，无法新增子术语");
    return;
  }
  void termDialogRef.value?.openCreateDialog(parent);
}

function openCreateCurrentChild() {
  if (!term.value || !permissions.value.Create) {
    toast.error("当前术语无法新增子术语");
    return;
  }
  openCreateChild(term.value);
}

function openAssetSelection() {
  if (!term.value?.id || !permissions.value.EditAll) {
    toast.error("当前术语无法添加资产");
    return;
  }
  assetSelectionOpen.value = true;
}

async function handleAssetsSelected(assets: AssetRecord[]) {
  const currentTerm = term.value;
  if (!currentTerm?.id || assets.length === 0 || addingAssets.value) {
    return;
  }
  if (!permissions.value.EditAll) {
    toast.error("当前术语无法添加资产");
    return;
  }

  addingAssets.value = true;
  try {
    await metadataClient.api.glossary.addAssetsToGlossaryTerm(
      currentTerm.id,
      assets.map(assetToEntityReference)
    );
    toast.success(`已添加 ${assets.length} 个资产`);
    assetSelectionOpen.value = false;
    await Promise.all([refreshDetails(), loadAssetCount()]);
    assetRefreshKey.value += 1;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "添加资产失败");
  } finally {
    addingAssets.value = false;
  }
}

async function handleTermSaved(
  saved: GlossaryTerm,
  mode: "create" | "edit",
  parent?: GlossaryTerm
) {
  const isCurrentTerm =
    mode === "edit" &&
    Boolean(term.value && (saved.id === term.value.id || termFqn(saved) === entityFqn.value));
  if (isCurrentTerm) {
    applySavedTerm(saved);
    await Promise.all([
      refreshDetails(),
      loadFeedCount(termFqn(saved)),
      loadAssetCount(termFqn(saved)),
    ]);
    assetRefreshKey.value += 1;
    notifyStructureChanged();
    return;
  }

  if (mode === "edit") {
    childrenTabRef.value?.applyTermSaved(saved);
    notifyStructureChanged();
    return;
  }
  if (parent) {
    await childrenTabRef.value?.applyChildTermSaved(parent, saved);
    notifyStructureChanged();
  }
}

function confirmDeleteCurrent() {
  const target = term.value;
  if (!target?.id || !permissions.value.Delete) {
    toast.error("当前术语无法删除");
    return;
  }
  confirmDelete(target, true);
}

function confirmDeleteChild(target: GlossaryTerm) {
  if (!target.id || glossary.value?.disabled || target.provider === "system") {
    toast.error("当前子术语无法删除");
    return;
  }
  confirmDelete(target, false);
}

function confirmDelete(target: GlossaryTerm, current: boolean) {
  const targetId = target.id;
  if (!targetId) {
    return;
  }
  const targetName = escapeHtml(termDisplayName(target));
  const returnGlossaryFqn =
    normalizeGlossaryFqn(glossary.value) || glossaryReferenceFqn(target.glossary);
  messageBox.value?.open({
    beforeClose: (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }
      void (async () => {
        deleting.value = true;
        try {
          await metadataClient.api.glossary.deleteGlossaryTerm(targetId);
          toast.success("术语已删除");
          done();
          if (returnGlossaryFqn) {
            emit("structure-changed", returnGlossaryFqn);
          }
          if (current) {
            assetCountRequestId += 1;
            feedCountRequestId += 1;
            await router.replace({
              path: "/ontology/governance/glossary",
              query: returnGlossaryFqn ? { glossary: returnGlossaryFqn } : undefined,
            });
          } else {
            childrenTabRef.value?.applyTermDeleted(target);
          }
        } catch (error) {
          toast.error(error instanceof Error ? error.message : "删除术语失败");
          done();
        } finally {
          deleting.value = false;
        }
      })();
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确认删除术语 <strong>${targetName}</strong>？该操作会递归删除其子术语，且不可恢复。`,
    title: "删除术语",
    type: "warning",
  });
}

/** 术语增删改后通知合并页刷新左侧树的对应子树 */
function notifyStructureChanged() {
  if (glossaryFqn.value) {
    emit("structure-changed", glossaryFqn.value);
  }
}

function handleExtensionUpdated(extension: Record<string, unknown> | undefined) {
  if (term.value) {
    applySavedTerm({ ...term.value, extension });
  }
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
  <section class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg bg-background shadow-xs">
    <GlossaryTermFormDialog ref="termDialogRef" :glossary="glossary" @saved="handleTermSaved" />

    <AssetSelectionModal
      title="为当前术语添加资产"
      v-model:open="assetSelectionOpen"
      :exclude-tag-fqn="entityFqn"
      :excluded-entity-types="GLOSSARY_TERM_ASSET_SELECTION_EXCLUDED_ENTITY_TYPES"
      :search-index="GLOSSARY_TERM_ASSET_SELECTION_SEARCH_INDEX"
      :submitting="addingAssets"
      @submit="handleAssetsSelected" />

    <div class="flex min-h-full min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
      <GlossaryTermDetailHeader
        v-if="term"
        class="shrink-0"
        :glossary="glossary"
        :operating="busy"
        :permissions="permissions"
        :show-sidebar-toggle="showToggle"
        :side-bar-open="sideBarOpen"
        :term="term"
        @add-asset="openAssetSelection"
        @add-term="openCreateCurrentChild"
        @delete="confirmDeleteCurrent"
        @edit="openEditDialog()"
        @toggle-sidebar="emit('toggle-sidebar')" />

      <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
        <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
      </div>

      <div class="flex min-h-40 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
        <div>
          <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorStatus === 403" />
          <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
          <h2 class="mt-3 text-base font-semibold">
            {{ errorStatus === 403 ? "无查看权限" : errorStatus === 404 ? "术语不存在或已被删除" : "术语详情加载失败" }}
          </h2>
          <p class="mt-2 max-w-xl break-all text-sm text-muted-foreground">{{ errorMessage }}</p>
          <div class="mt-4 flex justify-center gap-2">
            <button class="text-sm text-primary hover:underline" type="button" @click="loadDetails()">重试</button>
            <RouterLink class="text-sm text-muted-foreground hover:text-primary hover:underline" to="/ontology/governance/glossary">返回业务术语</RouterLink>
          </div>
        </div>
      </div>

      <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.ViewBasic">
        <div>
          <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
          <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
          <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该术语详情的基础权限。</p>
        </div>
      </div>

      <GlossaryTermDetailTabs
        v-else-if="term"
        v-model="activeDetailTab"
        :asset-count="assetCount"
        :children-count="term.childrenCount"
        :feed-count="feedCountKnown ? feedCount.totalCount : undefined">
        <template #overview>
          <GlossaryTermOverviewTab
            :editable="permissions.EditAll"
            :glossary="glossary"
            :term="term"
            @relations-changed="refreshDetails" />
        </template>
        <template #glossary_terms>
          <GlossaryTermChildrenTab
            v-if="glossary"
            ref="childrenTabRef"
            :glossary="glossary"
            :term="term"
            @add="openCreateChild"
            @delete="confirmDeleteChild"
            @edit="openEditDialog"
            @root-count-change="updateChildrenCount" />
          <div class="flex min-h-64 items-center justify-center rounded-lg border border-dashed text-sm text-muted-foreground" v-else>
            正在解析所属业务术语，暂时无法加载子术语。
          </div>
        </template>
        <template #assets>
          <GlossaryTermAssetsTab
            :refresh-key="assetRefreshKey"
            :term-fqn="entityFqn"
            :term-id="term.id"
            @asset-count-change="assetCount = $event"
            @error="(error) => toast.error(error instanceof Error ? error.message : '术语资产加载失败')" />
        </template>
        <template #activity_feed>
          <EntityActivityFeedTab
            entity-label="当前术语"
            entity-type="glossaryTerm"
            :deleted="term.deleted"
            :entity-fqn="entityFqn"
            :entity-id="term.id"
            :feed-count="feedCount"
            @feed-update="loadFeedCount"
            @update-entity-details="refreshDetails"
            @update-feed-count="feedCount = $event; feedCountKnown = true" />
        </template>
        <template #relations_graph>
          <GlossaryTermRelationGraphTab :glossary-id="termGlossaryId" :term-id="term.id" />
        </template>
        <template #custom_properties>
          <GlossaryTermCustomPropertiesTab :has-permission="permissions.ViewCustomFields" :term="term" @updated="handleExtensionUpdated" />
        </template>
        <template #data_observability>
          <GlossaryTermDataObservabilityTab :term-fqn="entityFqn" :term-name="termDisplayName(term)" />
        </template>
      </GlossaryTermDetailTabs>
    </div>
  </section>
</template>
