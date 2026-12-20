import { computed, ref } from "vue";
import { toast } from "vue-sonner";

import type {
  EntityReference,
  JsonPatchOperation,
  MetadataAsset,
  ServiceCategory,
  TagLabel,
} from "@/ontology/api/om";
import { metadataClient } from "@/ontology/api/om";
import type {
  AssetEntityType,
  AssetMetadataEditValues,
  AssetPageResult,
  AssetQuery,
  AssetSortOrder,
} from "./asset-manager-types";
import {
  createAssetMetadataPatchValues,
  createAssetSearchParams,
  getEditableAssetType,
  mergeAssetQuery,
  normalizeAssetRecord,
} from "./asset-manager-utils";

export function useAssetManager(options: {
  defaultEntityTypes?: AssetEntityType[];
  query?: () => AssetQuery | undefined;
}) {
  const keyword = ref("");
  const selectedEntityType = ref<AssetEntityType | "all">("all");
  const includeDeleted = ref(false);
  const sortField = ref("totalVotes");
  const sortOrder = ref<AssetSortOrder>("desc");
  const saving = ref(false);

  const query = computed<AssetQuery>(() => {
    const externalQuery = options.query?.() ?? {};
    const localEntityTypes =
      selectedEntityType.value === "all" ? options.defaultEntityTypes : [selectedEntityType.value];

    return mergeAssetQuery(externalQuery, {
      entityTypes: localEntityTypes,
      includeDeleted: includeDeleted.value || externalQuery.includeDeleted,
      keyword: keyword.value || externalQuery.keyword,
      sortField: sortField.value || externalQuery.sortField,
      sortOrder: sortOrder.value || externalQuery.sortOrder,
    });
  });

  async function fetchAssets(
    page: number,
    pageSize: number,
    signal: AbortSignal
  ): Promise<AssetPageResult> {
    try {
      const searchParams = createAssetSearchParams(query.value, page, pageSize);
      const response = await metadataClient.api.explore.search(searchParams, {
        signal,
      });

      return {
        items: response.hits.hits.map((hit) => normalizeAssetRecord(hit._source)),
        page,
        pageSize,
        total: response.hits.total.value,
      };
    } catch (error) {
      if (!isAbortError(error)) {
        toast.error(error instanceof Error ? error.message : "资产列表加载失败");
      }
      throw error;
    }
  }

  async function saveMetadata(assetId: string, values: AssetMetadataEditValues) {
    saving.value = true;
    try {
      const currentAsset = lastSeenAssets.value.get(assetId);
      if (!currentAsset) {
        throw new Error("资产已不在当前列表中，请刷新后重试");
      }
      const patch = buildAssetMetadataPatch(
        currentAsset.raw,
        createAssetMetadataPatchValues(currentAsset, values)
      );
      if (patch.length === 0) {
        return currentAsset;
      }

      const updated = await patchAssetMetadata(currentAsset, patch);
      const nextAsset = normalizeAssetRecord(updated);
      lastSeenAssets.value.set(nextAsset.id, nextAsset);
      toast.success("资产信息已更新");
      return nextAsset;
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "资产信息更新失败");
      throw error;
    } finally {
      saving.value = false;
    }
  }

  const lastSeenAssets = ref(new Map<string, ReturnType<typeof normalizeAssetRecord>>());

  function rememberAssets(assets: ReturnType<typeof normalizeAssetRecord>[]) {
    const next = new Map(lastSeenAssets.value);
    for (const asset of assets) {
      next.set(asset.id, asset);
    }
    lastSeenAssets.value = next;
  }

  return {
    fetchAssets,
    includeDeleted,
    keyword,
    query,
    rememberAssets,
    saveMetadata,
    saving,
    selectedEntityType,
    sortField,
    sortOrder,
  };
}

const serviceCategoryByAssetType: Partial<Record<AssetEntityType, ServiceCategory>> = {
  apiService: "apiServices",
  dashboardService: "dashboardServices",
  databaseService: "databaseServices",
  driveService: "driveServices",
  messagingService: "messagingServices",
  metadataService: "metadataServices",
  mlModelService: "mlmodelServices",
  mlmodelService: "mlmodelServices",
  pipelineService: "pipelineServices",
  searchService: "searchServices",
  storageService: "storageServices",
};

async function patchAssetMetadata(
  asset: ReturnType<typeof normalizeAssetRecord>,
  patch: JsonPatchOperation[]
) {
  const type = getEditableAssetType(asset);
  if (type) {
    return metadataClient.api.explore.patchAsset(type, asset.id, patch);
  }

  const serviceCategory = serviceCategoryByAssetType[asset.entityType];
  if (serviceCategory) {
    const updated = await metadataClient.api.settingsServices.patchService(
      serviceCategory,
      asset.id,
      patch
    );
    return {
      ...updated,
      entityType: asset.entityType,
    } as MetadataAsset;
  }

  throw new Error("当前资产缺少可用的更新接口");
}

function buildAssetMetadataPatch(
  current: MetadataAsset,
  next: {
    description?: string;
    displayName?: string;
    domains: EntityReference[];
    owners?: EntityReference[];
    tags: TagLabel[];
  }
) {
  const patch: JsonPatchOperation[] = [];
  addPatch(patch, "displayName", current.displayName, next.displayName);
  addPatch(patch, "description", current.description, next.description);
  addPatch(patch, "owners", current.owners, next.owners);
  addPatch(patch, "domains", current.domains, next.domains);
  addPatch(patch, "tags", current.tags, next.tags);
  return patch;
}

function addPatch(
  patch: JsonPatchOperation[],
  key: string,
  currentValue: unknown,
  nextValue: unknown
) {
  if (JSON.stringify(currentValue ?? null) === JSON.stringify(nextValue ?? null)) {
    return;
  }
  if (nextValue === undefined) {
    patch.push({ op: "remove", path: `/${key}` });
    return;
  }
  patch.push({
    op: currentValue === undefined ? "add" : "replace",
    path: `/${key}`,
    value: nextValue,
  });
}

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}
