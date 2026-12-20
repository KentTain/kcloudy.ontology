<template>
  <main class="relative h-full overflow-hidden bg-muted/60">
    <div class="flex h-full min-h-0 overflow-hidden p-4">
      <AnimatePresence>
        <Motion
          as="div"
          class="h-full overflow-hidden"
          exit="closed"
          :animate="sideBarOpen ? 'open' : 'closed'"
          :initial="false"
          :variants="{ closed: { width: 0 }, open: { width: 316 } }">
          <div class="flex h-full w-79 min-w-79">
            <DataProductSideNav
              ref="sideNavRef"
              :deleting="deleting"
              :selected-fqn="currentFqn"
              @add="openCreateDialog"
              @delete="openRowDeleteConfirm"
              @edit="openListEditDialog"
              @rows-change="handleRowsChange"
              @select="handleSelect" />
            <div class="w-4"></div>
          </div>
        </Motion>
      </AnimatePresence>

      <section class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg bg-background shadow-xs">
        <div class="flex min-h-full min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
          <div class="flex min-h-40 flex-1 items-center justify-center" v-if="!currentFqn">
            <div class="text-center">
              <div class="flex items-center justify-center gap-2">
                <Button
                  v-if="!sideBarOpen"
                  aria-label="展开数据产品菜单"
                  size="icon-sm"
                  type="button"
                  variant="ghost"
                  @click="toggleSidebar">
                  <MenuIcon class="size-5" />
                </Button>
                <h1 class="text-xl font-semibold">数据产品详情</h1>
              </div>
              <p class="mt-3 rounded-md border border-dashed p-8 text-sm text-muted-foreground">请从左侧选择数据产品查看详情。</p>
            </div>
          </div>

          <div class="flex min-h-40 flex-1 items-center justify-center" v-else-if="loading">
            <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
          </div>

          <div class="flex min-h-40 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
            <div>
              <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" v-if="errorStatus === 403" />
              <AlertTriangleIcon class="mx-auto size-8 text-amber-500" v-else />
              <h2 class="mt-3 text-base font-semibold">
                {{ errorStatus === 403 ? "无查看权限" : errorStatus === 404 ? "数据产品不存在" : "数据产品详情加载失败" }}
              </h2>
              <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
            </div>
          </div>

          <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!permissions.ViewBasic">
            <div>
              <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
              <h2 class="mt-3 text-sm font-semibold">无查看权限</h2>
              <p class="mt-2 text-sm text-muted-foreground">当前用户没有查看该数据产品的基础权限。</p>
            </div>
          </div>

          <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!dataProduct">
            <div>
              <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
              <h2 class="mt-3 text-sm font-semibold">数据产品不存在</h2>
              <p class="mt-2 text-sm text-muted-foreground">没有找到对应的数据产品，请从左侧列表重新选择。</p>
            </div>
          </div>

          <DataProductDetails
            v-else
            :active-tab="activeDetailTab"
            :asset-count="assetCount"
            :data-product="dataProduct"
            :deleting="detailDeleting"
            :feed-count="feedCount.totalCount"
            :input-ports-count="inputPortsCount"
            :loading="loading || addingAssets"
            :output-ports-count="outputPortsCount"
            :permissions="permissions"
            :show-sidebar-toggle="true"
            :side-bar-open="sideBarOpen"
            @add-asset="openAssetPicker"
            @announcement="openAnnouncementDrawer"
            @delete="confirmDeleteCurrentProduct"
            @edit="openDetailEditDialog"
            @toggle-sidebar="toggleSidebar"
            @update:active-tab="activeDetailTab = $event">
            <template #overview>
              <DataProductOverviewTab :data-product="dataProduct" />
            </template>
            <template #activity-feed>
              <EntityActivityFeedTab
                entity-type="dataProduct"
                :deleted="dataProduct.deleted"
                :entity-fqn="entityFqn"
                :entity-id="dataProduct.id"
                :entity-label="entityName"
                :feed-count="feedCount"
                @feed-update="loadFeedCount"
                @update-entity-details="refreshDetails"
                @update-feed-count="feedCount = $event" />
            </template>
            <template #input-output-ports>
              <DataProductInputOutputPortsTab
                :asset-count="assetCount"
                :can-edit="permissions.EditAll"
                :data-product="dataProduct"
                :data-product-fqn="entityFqn"
                :refresh-key="portsRefreshKey"
                @count-change="handlePortsCountChange"
                @error="(error) => toast.error(error instanceof Error ? error.message : '端口数据加载失败')"
                @refresh="handlePortsRefresh" />
            </template>
            <template #assets>
              <DataProductAssetsTab
                :can-edit="permissions.EditAll"
                :data-product="dataProduct"
                :data-product-fqn="entityFqn"
                :refresh-key="assetsRefreshKey"
                @add="openAssetPicker"
                @count-change="handleAssetCountChange"
                @error="(error) => toast.error(error instanceof Error ? error.message : '资产数据加载失败')"
                @refresh="handleAssetRefresh" />
            </template>
            <template #contract>
              <EntityContractsTab
                entity-type="dataProduct"
                :can-edit="permissions.EditAll"
                :entity-fqn="entityFqn"
                :entity-id="dataProduct.id"
                :entity-name="entityName" />
            </template>
            <template #custom-properties>
              <EntityCustomPropertiesTab
                entity-type="dataProduct"
                :entity="dataProduct"
                :has-edit-access="permissions.EditCustomFields && !dataProduct.deleted"
                :has-permission="permissions.ViewCustomFields"
                @updated="dataProduct = { ...dataProduct, extension: $event }" />
            </template>
          </DataProductDetails>
        </div>
      </section>
    </div>

    <DataProductFormDialog v-model:open="formOpen" :data-product="editingDataProduct" :mode="formMode" @saved="handleFormSaved" />
    <DataProductFormDialog mode="edit" v-model:open="detailEditOpen" :data-product="dataProduct" @saved="handleDetailSaved" />

    <AssetSelectionModal
      title="添加数据产品资产"
      v-model:open="assetPickerOpen"
      :query-filter="assetPickerFilter"
      :submitting="addingAssets"
      @submit="addAssets" />

    <AnnouncementDrawer
      entity-type="dataProduct"
      :can-create="permissions.EditAll && !dataProduct?.deleted"
      :can-delete="permissions.EditAll && !dataProduct?.deleted"
      :can-edit="permissions.EditAll && !dataProduct?.deleted"
      :entity-deleted="dataProduct?.deleted"
      :entity-fqn="entityFqn"
      :entity-name="entityName"
      :open="announcementOpen"
      @update:open="announcementOpen = $event" />
  </main>
</template>
<script lang="ts" setup>
import {
  AlertTriangleIcon,
  Loader2Icon,
  MenuIcon,
  ShieldAlertIcon,
} from "lucide-vue-next";
import { AnimatePresence, Motion } from "motion-v";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  type DataProduct,
  type FeedCountResponse,
  metadataClient,
  type SearchQueryFilter,
} from "@/ontology/api/om";
import AnnouncementDrawer from "@/ontology/components/om/announcement/AnnouncementDrawer.vue";
import AssetSelectionModal from "@/ontology/components/om/asset-manager/AssetSelectionModal.vue";
import { assetToEntityReference } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import DataProductAssetsTab from "@/ontology/components/om/data-marketplace/data-product/DataProductAssetsTab.vue";
import DataProductDetails from "@/ontology/components/om/data-marketplace/data-product/DataProductDetails.vue";
import DataProductFormDialog from "@/ontology/components/om/data-marketplace/data-product/DataProductFormDialog.vue";
import DataProductInputOutputPortsTab from "@/ontology/components/om/data-marketplace/data-product/DataProductInputOutputPortsTab.vue";
import DataProductOverviewTab from "@/ontology/components/om/data-marketplace/data-product/DataProductOverviewTab.vue";
import DataProductSideNav from "@/ontology/components/om/data-marketplace/data-product/DataProductSideNav.vue";
import {
  buildDataProductAssetPickerFilter,
  buildDataProductAssetRelationFilter,
  type DataProductDetailPermissions,
  type DataProductDetailTab,
  dataProductDetailPath,
  dataProductDisplayName,
  dataProductFqn,
  parseDataProductRouteParam,
  resolveDataProductDetailPermissions,
} from "@/ontology/components/om/data-marketplace/data-product/data-product-detail-types";
import EntityActivityFeedTab, {
  type FeedCounts,
} from "@/ontology/components/om/settings/services/common/activity-feed/EntityActivityFeedTab.vue";
import EntityContractsTab from "@/ontology/components/om/settings/services/common/contracts/EntityContractsTab.vue";
import EntityCustomPropertiesTab from "@/ontology/components/om/settings/services/common/custom-properties/EntityCustomPropertiesTab.vue";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

defineOptions({
  name: "DataProductPage",
});

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const messageBox = useMessageBox();

// ---------------------------------------------------------------------------
// 左侧数据产品列表（categories 式侧栏 + 折叠动画）
// ---------------------------------------------------------------------------

const sideNavRef = ref<InstanceType<typeof DataProductSideNav>>();
const sideBarOpen = ref(true);

function toggleSidebar() {
  sideBarOpen.value = !sideBarOpen.value;
}

const formOpen = ref(false);
const formMode = ref<"create" | "edit">("create");
const editingDataProduct = ref<DataProduct>();
const deleting = ref(false);

/** URL 无选中项时自动选中第一个数据产品 */
function handleRowsChange(rows: DataProduct[]) {
  if (currentFqn.value || rows.length === 0) {
    return;
  }
  const first = rows.find((row) => row.fullyQualifiedName || row.name);
  if (!first) {
    return;
  }
  void router.replace(dataProductDetailPath(first));
}

function handleSelect(fqn: string) {
  void router.push(dataProductDetailPath(fqn));
}

function openCreateDialog() {
  formMode.value = "create";
  editingDataProduct.value = undefined;
  formOpen.value = true;
}

function openListEditDialog(dataProduct: DataProduct) {
  formMode.value = "edit";
  editingDataProduct.value = dataProduct;
  formOpen.value = true;
}

async function handleFormSaved() {
  await sideNavRef.value?.refresh();
}

function openRowDeleteConfirm(dataProduct: DataProduct) {
  if (deleting.value) {
    return;
  }
  if (!dataProduct.id) {
    toast.error("缺少数据产品 ID，无法删除");
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteProduct(dataProduct).finally(done);
    },
    confirmText: "删除",
    content: `确定删除数据产品「${dataProductDisplayName(dataProduct)}」吗？删除后不可恢复。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteProduct(target: DataProduct) {
  if (!target.id) {
    return;
  }
  deleting.value = true;
  try {
    await metadataClient.api.dataProduct.deleteDataProduct(target.id, {
      hardDelete: true,
      recursive: false,
    });
    toast.success("数据产品已删除");
    if (currentFqn.value && dataProductFqn(target) === currentFqn.value) {
      await router.replace("/ontology/data-marketplace/data-product");
    }
    await sideNavRef.value?.refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据产品删除失败");
  } finally {
    deleting.value = false;
  }
}

// ---------------------------------------------------------------------------
// 右侧详情面板
// ---------------------------------------------------------------------------

const loading = ref(false);
const errorMessage = ref("");
const errorStatus = ref<number>();
const dataProduct = ref<DataProduct>();
const feedCount = ref<FeedCounts>(emptyFeedCounts());
const assetCount = ref(0);
const inputPortsCount = ref(0);
const outputPortsCount = ref(0);
const detailEditOpen = ref(false);
const assetPickerOpen = ref(false);
const announcementOpen = ref(false);
const detailDeleting = ref(false);
const addingAssets = ref(false);
const assetsRefreshKey = ref(0);
const portsRefreshKey = ref(0);
const permissionOverrides = ref<Partial<DataProductDetailPermissions>>({});
let detailController: AbortController | undefined;
let permissionController: AbortController | undefined;
let requestSequence = 0;

const parsedRoute = computed(() =>
  parseDataProductRouteParam(route.params.fqn as string | string[] | undefined)
);
const currentFqn = computed(() => parsedRoute.value.fqn);
const activeDetailTab = computed<DataProductDetailTab>({
  get: () => parsedRoute.value.tab,
  set: (value) => {
    if (!currentFqn.value) {
      return;
    }
    void router.replace(dataProductDetailPath(currentFqn.value, value));
  },
});
const permissions = computed<DataProductDetailPermissions>(() => ({
  ...resolveDataProductDetailPermissions(dataProduct.value, userStore.user),
  ...permissionOverrides.value,
}));
const entityFqn = computed(() => dataProductFqn(dataProduct.value) || currentFqn.value);
const entityName = computed(() => dataProductDisplayName(dataProduct.value));
const assetPickerFilter = computed<SearchQueryFilter>(() =>
  buildDataProductAssetPickerFilter(entityFqn.value, dataProduct.value?.domains)
);

watch(
  currentFqn,
  (fqn) => {
    if (!fqn) {
      detailController?.abort();
      permissionController?.abort();
      dataProduct.value = undefined;
      errorMessage.value = "";
      errorStatus.value = undefined;
      loading.value = false;
      feedCount.value = emptyFeedCounts();
      assetCount.value = 0;
      inputPortsCount.value = 0;
      outputPortsCount.value = 0;
      permissionOverrides.value = {};
      return;
    }
    void loadDetails();
  },
  { immediate: true }
);

watch(
  () => [dataProduct.value?.id, userStore.user?.name] as const,
  () => {
    void loadEntityPermissions();
  },
  { immediate: true }
);

async function loadDetails(
  options: { clearOnError?: boolean; showLoading?: boolean; silent?: boolean } = {}
) {
  if (!currentFqn.value) {
    dataProduct.value = undefined;
    errorStatus.value = undefined;
    errorMessage.value = "数据产品 FQN 不合法";
    return;
  }

  const sequence = ++requestSequence;
  const showLoading = options.showLoading ?? true;
  const clearOnError = options.clearOnError ?? true;
  const silent = options.silent ?? false;
  detailController?.abort();
  const controller = new AbortController();
  detailController = controller;

  if (showLoading) {
    loading.value = true;
  }
  if (!silent) {
    errorMessage.value = "";
    errorStatus.value = undefined;
  }

  try {
    const result = await metadataClient.api.dataProduct.getDataProductByFqn(currentFqn.value, {
      signal: controller.signal,
    });
    if (sequence !== requestSequence) {
      return;
    }
    dataProduct.value = result;
    await Promise.all([
      loadFeedCount(controller.signal, sequence),
      loadAssetCount(controller.signal, sequence),
      loadPortCounts(controller.signal, sequence),
    ]);
  } catch (error) {
    if (isAbortError(error) || sequence !== requestSequence) {
      return;
    }
    if (clearOnError) {
      dataProduct.value = undefined;
    }
    if (!silent) {
      errorStatus.value = error instanceof ApiError ? error.status : undefined;
      errorMessage.value = error instanceof Error ? error.message : "数据产品详情加载失败";
    }
  } finally {
    if (showLoading && sequence === requestSequence) {
      loading.value = false;
    }
  }
}

async function refreshDetails() {
  await loadDetails({
    clearOnError: false,
    showLoading: false,
    silent: true,
  });
}

async function loadEntityPermissions() {
  permissionController?.abort();
  permissionOverrides.value = {};

  const entity = dataProduct.value;
  const currentUser = userStore.user;
  if (!entity?.id || !currentUser?.name || isAdminUser(currentUser) || entity.deleted) {
    return;
  }

  const controller = new AbortController();
  permissionController = controller;
  const checks = [
    ["ViewBasic", "ViewBasic"],
    ["ViewAll", "ViewAll"],
    ["ViewCustomFields", "ViewCustomFields"],
    ["EditAll", "EditAll"],
    ["EditCustomFields", "EditCustomFields"],
    ["Delete", "Delete"],
  ] as const;

  const results = await Promise.allSettled(
    checks.map(([, operation]) =>
      metadataClient.api.access.evaluatePermission(
        {
          operation,
          resource: "dataProduct",
          resourceId: entity.id,
          user: currentUser.name,
        },
        { signal: controller.signal }
      )
    )
  );

  if (
    controller.signal.aborted ||
    entity.id !== dataProduct.value?.id ||
    currentUser.name !== userStore.user?.name
  ) {
    return;
  }

  const nextOverrides: Partial<DataProductDetailPermissions> = {};
  checks.forEach(([key], index) => {
    const result = results[index];
    if (result?.status === "fulfilled") {
      nextOverrides[key] = Boolean(result.value.allowed);
    }
  });
  permissionOverrides.value = nextOverrides;
}

async function loadFeedCount(signal?: AbortSignal, expectedSequence?: number) {
  if (!entityFqn.value) {
    feedCount.value = emptyFeedCounts();
    return;
  }
  try {
    const response = await metadataClient.api.feed.getActivityCount({
      entityFqn: entityFqn.value,
      entityType: "dataProduct",
      signal,
    });
    if (expectedSequence !== undefined && expectedSequence !== requestSequence) {
      return;
    }
    feedCount.value = normalizeFeedCounts(response);
  } catch (error) {
    if (!isAbortError(error)) {
      feedCount.value = emptyFeedCounts();
    }
  }
}

async function loadAssetCount(signal?: AbortSignal, expectedSequence?: number) {
  if (!entityFqn.value) {
    assetCount.value = 0;
    return;
  }
  try {
    const response = await metadataClient.api.explore.search(
      {
        deleted: false,
        index: "all",
        page: 1,
        query: "",
        queryFilter: buildDataProductAssetRelationFilter(entityFqn.value),
        size: 0,
        trackTotalHits: true,
      },
      { signal }
    );
    if (expectedSequence !== undefined && expectedSequence !== requestSequence) {
      return;
    }
    assetCount.value = response.hits.total.value;
  } catch (error) {
    if (!isAbortError(error)) {
      assetCount.value = 0;
    }
  }
}

async function loadPortCounts(signal?: AbortSignal, expectedSequence?: number) {
  if (!entityFqn.value) {
    inputPortsCount.value = 0;
    outputPortsCount.value = 0;
    return;
  }
  try {
    const response = await metadataClient.api.dataProduct.getDataProductPortsView(entityFqn.value, {
      inputLimit: 1,
      outputLimit: 1,
      signal,
    });
    if (expectedSequence !== undefined && expectedSequence !== requestSequence) {
      return;
    }
    inputPortsCount.value = response.inputPorts?.paging?.total ?? 0;
    outputPortsCount.value = response.outputPorts?.paging?.total ?? 0;
  } catch (error) {
    if (!isAbortError(error)) {
      inputPortsCount.value = 0;
      outputPortsCount.value = 0;
    }
  }
}

function openAssetPicker() {
  if (!permissions.value.EditAll || !dataProduct.value || dataProduct.value.deleted) {
    return;
  }
  activeDetailTab.value = "assets";
  assetPickerOpen.value = true;
}

async function addAssets(assets: Parameters<typeof assetToEntityReference>[0][]) {
  if (!assets.length || !entityFqn.value || addingAssets.value) {
    return;
  }

  addingAssets.value = true;
  try {
    await metadataClient.api.dataProduct.addAssetsToDataProduct(entityFqn.value, {
      assets: assets.map(assetToEntityReference),
    });
    toast.success(`已添加 ${assets.length} 个资产`);
    assetPickerOpen.value = false;
    assetsRefreshKey.value += 1;
    await refreshDetails();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "添加资产失败");
  } finally {
    addingAssets.value = false;
  }
}

function openDetailEditDialog() {
  if (!dataProduct.value || !permissions.value.EditAll) {
    return;
  }
  detailEditOpen.value = true;
}

async function handleDetailSaved(saved: DataProduct) {
  dataProduct.value = dataProduct.value ? { ...dataProduct.value, ...saved } : saved;
  await refreshDetails();
  await sideNavRef.value?.refresh();
}

function openAnnouncementDrawer() {
  if (!dataProduct.value || dataProduct.value.deleted || !permissions.value.ViewAll) {
    return;
  }
  announcementOpen.value = true;
}

function confirmDeleteCurrentProduct() {
  if (!dataProduct.value?.id || !permissions.value.Delete || detailDeleting.value) {
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void deleteCurrentProduct().finally(done);
    },
    confirmText: "删除",
    content: `确定删除数据产品「${entityName.value}」吗？删除后不可恢复。`,
    title: "删除数据产品",
    type: "warning",
  });
}

async function deleteCurrentProduct() {
  if (!dataProduct.value?.id) {
    return;
  }
  detailDeleting.value = true;
  try {
    await metadataClient.api.dataProduct.deleteDataProduct(dataProduct.value.id, {
      hardDelete: true,
      recursive: false,
    });
    toast.success("数据产品已删除");
    await router.replace("/ontology/data-marketplace/data-product");
    await sideNavRef.value?.refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据产品删除失败");
  } finally {
    detailDeleting.value = false;
  }
}

function handleAssetCountChange(count: number) {
  assetCount.value = count;
}

async function handleAssetRefresh() {
  await refreshDetails();
}

async function handlePortsRefresh() {
  portsRefreshKey.value += 1;
  await refreshDetails();
}

function handlePortsCountChange(counts: { input: number; output: number }) {
  inputPortsCount.value = counts.input;
  outputPortsCount.value = counts.output;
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

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}

onBeforeUnmount(() => {
  detailController?.abort();
  permissionController?.abort();
});
</script>
