import { request } from "../metadata-client";
import {
  isMetadataAssetType,
  type MetadataAssetType,
  metadataAssetLabels,
  metadataEntityPathByType,
} from "../models/metadata-asset";
import type {
  ExploreListResult,
  ExploreMetadataUpdate,
  ExploreSearchParams,
  ExploreTreeNode,
  ExploreTreeNodeMeta,
  JsonPatchOperation,
  MetadataAsset,
  SearchAggregations,
  SearchQueryFilter,
  SearchResponse,
  TagLabel,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 15;
const COMMON_DETAIL_FIELDS = "owners,domains,dataProducts,tags,extension";

type ExploreRootDefinition = {
  childEntities: MetadataAssetType[];
  children?: Array<{
    entityType: MetadataAssetType;
    id: string;
    label: string;
  }>;
  id: string;
  label: string;
  searchIndex: string;
};

const exploreRootDefinitions: ExploreRootDefinition[] = [
  {
    childEntities: ["database", "databaseSchema", "storedProcedure", "table", "tableColumn"],
    id: "database",
    label: "数据库",
    searchIndex: "database",
  },
  {
    childEntities: ["dashboardDataModel", "dashboard", "chart"],
    id: "dashboard",
    label: "仪表盘",
    searchIndex: "dashboard",
  },
  {
    childEntities: ["pipeline"],
    id: "pipeline",
    label: "采集任务",
    searchIndex: "pipeline",
  },
  {
    childEntities: ["topic"],
    id: "topic",
    label: "主题",
    searchIndex: "topic",
  },
  {
    childEntities: ["mlmodel"],
    id: "mlmodel",
    label: "机器学习模型",
    searchIndex: "mlmodel",
  },
  {
    childEntities: ["container"],
    id: "container",
    label: "容器",
    searchIndex: "container",
  },
  {
    childEntities: ["searchIndex"],
    id: "searchIndex",
    label: "搜索索引",
    searchIndex: "searchIndex",
  },
  {
    childEntities: ["apiEndpoint", "apiCollection"],
    id: "api",
    label: "API",
    searchIndex: "apiCollection",
  },
  {
    childEntities: ["directory", "file", "spreadsheet", "worksheet"],
    id: "drive",
    label: "Drive",
    searchIndex: "directory",
  },
  {
    childEntities: ["tag", "glossaryTerm", "metric"],
    children: [
      { entityType: "glossaryTerm", id: "glossaryTerm", label: "术语" },
      { entityType: "tag", id: "tag", label: "标签" },
      { entityType: "metric", id: "metric", label: "业务指标" },
    ],
    id: "governance",
    label: "数据治理",
    searchIndex: "dataAsset",
  },
  {
    childEntities: ["dataProduct"],
    children: [{ entityType: "dataProduct", id: "dataProduct", label: "数据产品" }],
    id: "domain",
    label: "域",
    searchIndex: "dataAsset",
  },
];

const SERVICE_DISPLAY_NAME_FIELD = "service.displayName.keyword";

const treeHierarchy: Record<string, string | undefined> = {
  "database.displayName": "databaseSchema.displayName",
  "databaseSchema.displayName": "entityType",
  [SERVICE_DISPLAY_NAME_FIELD]: "entityType",
  serviceType: SERVICE_DISPLAY_NAME_FIELD,
};

const databaseTreeHierarchy: Record<string, string | undefined> = {
  "database.displayName": "databaseSchema.displayName",
  "databaseSchema.displayName": "entityType",
  [SERVICE_DISPLAY_NAME_FIELD]: "database.displayName",
  serviceType: SERVICE_DISPLAY_NAME_FIELD,
};

function getSearchIndexParam(index: string | string[]): string {
  return Array.isArray(index) ? index.join(",") : index;
}

function normalizeAggregations(aggregations?: SearchAggregations): SearchAggregations | undefined {
  if (!aggregations) {
    return undefined;
  }

  return Object.fromEntries(
    Object.entries(aggregations).map(([key, value]) => [key.replace(/^sterms#/, ""), value])
  );
}

function normalizeSearchResponse<T extends MetadataAsset>(
  response: SearchResponse<T>
): SearchResponse<T> {
  return {
    ...response,
    aggregations: normalizeAggregations(response.aggregations),
    hits: {
      ...response.hits,
      hits: response.hits.hits.map((hit) => ({
        ...hit,
        _source: {
          ...hit._source,
          type: hit._source.type ?? hit._source.entityType,
        },
      })),
    },
  };
}

function buildSearchQuery(params: ExploreSearchParams): string {
  const searchParams = new URLSearchParams();
  searchParams.set("q", params.query ?? "");
  searchParams.set("index", getSearchIndexParam(params.index));
  searchParams.set(
    "from",
    String(params.from ?? ((params.page ?? 1) - 1) * (params.size ?? DEFAULT_PAGE_SIZE))
  );
  searchParams.set("size", String(params.size ?? DEFAULT_PAGE_SIZE));
  searchParams.set("deleted", String(params.deleted ?? false));

  if (params.queryFilter) {
    searchParams.set("query_filter", JSON.stringify(params.queryFilter));
  }
  if (params.sortField) {
    searchParams.set("sort_field", params.sortField);
  }
  if (params.sortOrder) {
    searchParams.set("sort_order", params.sortOrder);
  }
  if (params.trackTotalHits !== undefined) {
    searchParams.set("track_total_hits", String(params.trackTotalHits));
  }
  if (params.fetchSource !== undefined) {
    searchParams.set("fetch_source", String(params.fetchSource));
  }

  return searchParams.toString();
}

function buildQueryFilter(
  fields: Array<{ key: string; value: string | string[] }> = []
): SearchQueryFilter | undefined {
  const must = fields
    .filter((field) => field.key && field.value)
    .map((field) => {
      const key = field.key === "entityType" ? "entityType.keyword" : field.key;
      const values = Array.isArray(field.value) ? field.value : [field.value];

      return {
        bool: {
          should: values.map((rawValue) => {
            const value = field.key === "entityType" ? rawValue.toLowerCase() : rawValue;
            return {
              term: {
                [key]: value,
              },
            };
          }),
        },
      };
    });

  return must.length > 0
    ? {
        query: {
          bool: {
            must,
          },
        },
      }
    : undefined;
}

function getAssetTypeFromEntity(entity: MetadataAsset): MetadataAssetType | undefined {
  const value = String(entity.entityType ?? entity.type ?? "");
  return isMetadataAssetType(value) ? value : undefined;
}

function getEntityPath(type: MetadataAssetType): string {
  return `${API_PREFIX}${metadataEntityPathByType[type]}`;
}

function encodeFqn(fqn: string): string {
  return encodeURIComponent(fqn);
}

function createRootTreeNodes(aggregations?: SearchAggregations): ExploreTreeNode[] {
  const buckets = aggregations?.entityType?.buckets ?? [];
  const countByType = new Map(buckets.map((bucket) => [bucket.key, bucket.doc_count]));

  return exploreRootDefinitions
    .map((definition) => {
      const totalCount = definition.childEntities.reduce(
        (total, entityType) => total + (countByType.get(entityType) ?? 0),
        0
      );
      const children = definition.children?.map((child) => ({
        count: countByType.get(child.entityType) ?? 0,
        id: `${definition.id}:${child.id}`,
        isLeaf: true,
        label: child.label,
        meta: {
          assetType: child.entityType,
          filterFields: [{ key: "entityType", value: child.entityType }],
          isStatic: true,
          rootSearchIndex: definition.searchIndex,
          searchIndex: "dataAsset",
        },
      }));

      return {
        children,
        count: totalCount,
        id: definition.id,
        isLeaf: children?.length ? false : totalCount === 0,
        label: definition.label,
        meta: {
          filterFields: [{ key: "entityType", value: definition.childEntities }],
          rootSearchIndex: definition.searchIndex,
          searchIndex: definition.searchIndex,
        },
      } satisfies ExploreTreeNode;
    })
    .filter((node) => (node.count ?? 0) > 0);
}

function getNextBucket(meta: ExploreTreeNodeMeta): string | undefined {
  if (meta.isStatic) {
    return undefined;
  }
  if (!meta.bucketField) {
    return "serviceType";
  }

  const hierarchy = meta.rootSearchIndex === "database" ? databaseTreeHierarchy : treeHierarchy;
  return hierarchy[meta.bucketField];
}

function createChildTreeNodes(
  parent: ExploreTreeNode,
  aggregations?: SearchAggregations
): ExploreTreeNode[] {
  const bucketField = getNextBucket(parent.meta);
  const buckets = bucketField ? (aggregations?.[bucketField]?.buckets ?? []) : [];

  return buckets
    .filter((bucket) => bucket.key)
    .sort((left, right) => left.key.localeCompare(right.key))
    .map((bucket) => {
      const parentFilterFields = parent.meta.bucketField ? parent.meta.filterFields : [];
      const filterFields = [...parentFilterFields, { key: bucketField ?? "", value: bucket.key }];
      const assetType =
        bucketField === "entityType" && isMetadataAssetType(bucket.key)
          ? bucket.key
          : parent.meta.assetType;
      const searchIndex = parent.meta.bucketField
        ? "dataAsset"
        : (parent.meta.rootSearchIndex ?? parent.meta.searchIndex);

      return {
        count: bucket.doc_count,
        id: `${parent.id}/${bucketField}:${bucket.key}`,
        isLeaf: bucketField === "entityType",
        label:
          bucketField === "entityType" && isMetadataAssetType(bucket.key)
            ? metadataAssetLabels[bucket.key]
            : bucket.key,
        meta: {
          assetType,
          bucketField,
          bucketValue: bucket.key,
          filterFields,
          rootSearchIndex: parent.meta.rootSearchIndex,
          searchIndex,
        },
      };
    });
}

function createPatch<T extends Record<string, unknown>>(
  current: T,
  next: T,
  keys: Array<keyof T>
): JsonPatchOperation[] {
  return keys
    .filter((key) => current[key] !== next[key])
    .map((key) => {
      const path = `/${String(key)}`;
      if (next[key] === undefined || next[key] === null) {
        return { op: "remove", path };
      }
      return {
        op: current[key] === undefined ? "add" : "replace",
        path,
        value: next[key],
      };
    });
}

export const explore = {
  getAssetDetail: (type: MetadataAssetType, fqn: string) =>
    request<MetadataAsset>(
      `${getEntityPath(type)}/name/${encodeFqn(fqn)}?fields=${encodeURIComponent(COMMON_DETAIL_FIELDS)}&include=all`
    ),
  getTreeChildren: async (parent: ExploreTreeNode) => {
    const bucketField = getNextBucket(parent.meta);
    if (!bucketField) {
      return [];
    }

    const response = await explore.search({
      fetchSource: false,
      index: parent.meta.searchIndex ?? "dataAsset",
      queryFilter: parent.meta.bucketField ? buildQueryFilter(parent.meta.filterFields) : undefined,
      size: 0,
      trackTotalHits: true,
    });

    return createChildTreeNodes(parent, response.aggregations);
  },
  getTreeRoots: async () => {
    const response = await explore.search({
      fetchSource: false,
      index: "dataAsset",
      size: 0,
      trackTotalHits: true,
    });

    return createRootTreeNodes(response.aggregations);
  },
  listAssets: async ({
    deleted,
    node,
    page = 1,
    query = "",
    size = DEFAULT_PAGE_SIZE,
    sortField = "updatedAt",
    sortOrder = "desc",
  }: {
    deleted?: boolean;
    node?: ExploreTreeNode;
    page?: number;
    query?: string;
    size?: number;
    sortField?: string;
    sortOrder?: "asc" | "desc";
  }): Promise<ExploreListResult> => {
    const response = await explore.search({
      deleted,
      index: "dataAsset",
      page,
      query,
      queryFilter: buildQueryFilter(node?.meta.filterFields),
      size,
      sortField,
      sortOrder,
    });

    return {
      items: response.hits.hits.map((hit) => hit._source),
      page,
      size,
      total: response.hits.total.value,
    };
  },
  patchAsset: (type: MetadataAssetType, id: string, patch: JsonPatchOperation[]) =>
    request<MetadataAsset>(`${getEntityPath(type)}/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  search: async <T extends MetadataAsset = MetadataAsset>(
    params: ExploreSearchParams,
    options: { signal?: AbortSignal } = {}
  ) => {
    const response = await request<SearchResponse<T>>(
      `${API_PREFIX}/search/query?${buildSearchQuery(params)}`,
      options.signal ? { signal: options.signal } : {}
    );

    return normalizeSearchResponse(response);
  },
  updateDisplayName: (asset: MetadataAsset, displayName: string) => {
    const type = getAssetTypeFromEntity(asset);
    if (!type || !asset.id) {
      throw new Error("缺少资产类型或 ID，无法更新显示名称");
    }

    const patch = createPatch({ displayName: asset.displayName }, { displayName }, ["displayName"]);

    return patch.length > 0 ? explore.patchAsset(type, asset.id, patch) : asset;
  },
  updateMetadata: (asset: MetadataAsset, update: ExploreMetadataUpdate) => {
    const type = getAssetTypeFromEntity(asset);
    if (!type || !asset.id) {
      throw new Error("缺少资产类型或 ID，无法更新元数据");
    }

    const patch = createPatch({ tags: asset.tags ?? [] }, { tags: update.tags ?? [] }, ["tags"]);

    return patch.length > 0 ? explore.patchAsset(type, asset.id, patch) : asset;
  },
};

export function splitTagLabels(tags: TagLabel[] = []) {
  return {
    classificationTags: tags.filter((tag) => tag.source !== "Glossary"),
    glossaryTerms: tags.filter((tag) => tag.source === "Glossary"),
  };
}
