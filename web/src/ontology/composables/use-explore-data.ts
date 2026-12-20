import { ref } from "vue";
import { useRoute } from "vue-router";
import { toast } from "vue-sonner";

import { metadataClient } from "@/ontology/api/om";
import { isMetadataAssetType } from "@/ontology/api/om/models/metadata-asset";
import type { ExploreTreeNode, MetadataAsset, TagLabel } from "@/ontology/api/om/schemas";
import { toRecentlyViewedItem } from "@/ontology/components/om/my-data/my-data-utils";
import { addRecentlyViewedItem } from "@/ontology/components/om/my-data/recently-viewed";

export function useExploreData() {
  const route = useRoute();
  const treeNodes = ref<ExploreTreeNode[]>([]);
  const selectedNode = ref<ExploreTreeNode>();
  const searchKeyword = ref(typeof route.query.search === "string" ? route.query.search : "");
  const sortField = ref("updatedAt");
  const sortOrder = ref<"asc" | "desc">("desc");
  const showDeleted = ref(false);

  const treeLoading = ref(false);
  const treeError = ref("");
  const detailLoading = ref(false);
  const detailError = ref("");
  const editSubmitting = ref(false);
  const metadataSubmitting = ref(false);
  const detailAsset = ref<MetadataAsset>();

  let detailRequestId = 0;

  async function loadTree() {
    treeLoading.value = true;
    treeError.value = "";

    try {
      const nodes = await metadataClient.api.explore.getTreeRoots();
      treeNodes.value = nodes;
      if (!selectedNode.value && nodes[0]) {
        selectedNode.value = nodes[0];
      }
    } catch (error) {
      treeError.value = error instanceof Error ? error.message : "左侧树加载失败";
    } finally {
      treeLoading.value = false;
    }
  }

  async function loadTreeChildren(node: ExploreTreeNode) {
    try {
      return await metadataClient.api.explore.getTreeChildren(node);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "树节点加载失败");
      return [];
    }
  }

  function selectNode(node: ExploreTreeNode) {
    selectedNode.value = node;
  }

  async function openDetail(asset: MetadataAsset) {
    const requestId = ++detailRequestId;
    detailLoading.value = true;
    detailError.value = "";
    detailAsset.value = asset;

    const assetType = String(asset.entityType ?? asset.type ?? "");
    const fqn = asset.fullyQualifiedName;
    if (!isMetadataAssetType(assetType) || !fqn) {
      detailError.value = "缺少资产类型或 fullyQualifiedName，无法加载详情";
      detailLoading.value = false;
      return;
    }

    try {
      const detail = await metadataClient.api.explore.getAssetDetail(assetType, fqn);
      if (requestId === detailRequestId) {
        const normalizedDetail = {
          ...detail,
          entityType: detail.entityType ?? assetType,
          type: detail.type ?? assetType,
        };
        detailAsset.value = normalizedDetail;
        addRecentlyViewedItem(toRecentlyViewedItem(normalizedDetail));
      }
    } catch (error) {
      if (requestId === detailRequestId) {
        detailError.value = error instanceof Error ? error.message : "资产详情加载失败";
      }
    } finally {
      if (requestId === detailRequestId) {
        detailLoading.value = false;
      }
    }
  }

  async function updateDisplayName(asset: MetadataAsset, displayName: string) {
    editSubmitting.value = true;

    try {
      const updated = await metadataClient.api.explore.updateDisplayName(asset, displayName.trim());
      if (detailAsset.value?.id === updated.id) {
        detailAsset.value = updated;
      }
      toast.success("显示名称已更新");
      return updated;
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "显示名称更新失败");
      throw error;
    } finally {
      editSubmitting.value = false;
    }
  }

  async function updateTags(asset: MetadataAsset, tags: TagLabel[]) {
    metadataSubmitting.value = true;

    try {
      const updated = await metadataClient.api.explore.updateMetadata(asset, { tags });
      if (detailAsset.value?.id === updated.id) {
        detailAsset.value = updated;
      }
      toast.success("元数据已更新");
      return updated;
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "元数据更新失败");
      throw error;
    } finally {
      metadataSubmitting.value = false;
    }
  }

  return {
    detailAsset,
    detailError,
    detailLoading,
    editSubmitting,
    loadTree,
    loadTreeChildren,
    metadataSubmitting,
    openDetail,
    searchKeyword,
    selectedNode,
    selectNode,
    showDeleted,
    sortField,
    sortOrder,
    treeError,
    treeLoading,
    treeNodes,
    updateDisplayName,
    updateTags,
  };
}
