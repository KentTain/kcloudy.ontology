import { splitTagLabels } from "@/ontology/api/om/definition/explore";
import {
  isMetadataAssetType,
  type MetadataAssetType,
} from "@/ontology/api/om/models/metadata-asset";
import type {
  EntityReference,
  ExploreSearchParams,
  MetadataAsset,
  SearchQueryFilter,
} from "@/ontology/api/om/schemas";
import {
  assetEntityConfigMap,
  exploreAssetEntityTypes,
  getAssetEntityConfig,
} from "./asset-manager-config";
import type {
  AssetEntityType,
  AssetMetadataEditValues,
  AssetQuery,
  AssetQueryFilter,
  AssetRecord,
} from "./asset-manager-types";

const DEFAULT_PAGE_SIZE = 10;

export const ASSET_SELECTION_EXCLUDED_ENTITY_TYPES = [
  "classification",
  "testSuite",
  "testCase",
  "test_case_resolution_status_search_index",
  "test_case_result_search_index",
  "tag",
  "dataProduct",
] as const;

export function normalizeAssetRecord(asset: MetadataAsset): AssetRecord {
  const entityType = resolveAssetEntityType(asset);
  const splitTags = splitTagLabels(asset.tags ?? []);
  const fullyQualifiedName = asset.fullyQualifiedName || asset.name || asset.id || "";

  return {
    database: asset.database,
    databaseSchema: asset.databaseSchema,
    dataProducts: asset.dataProducts ?? [],
    deleted: asset.deleted,
    deprecated: Boolean((asset as MetadataAsset & { deprecated?: boolean }).deprecated),
    description: asset.description,
    displayName: asset.displayName,
    domains: asset.domains ?? [],
    entityType,
    fullyQualifiedName,
    glossaryTerms: splitTags.glossaryTerms,
    id: asset.id || fullyQualifiedName,
    name: asset.name,
    owners: asset.owners?.length ? asset.owners : asset.owner ? [asset.owner] : [],
    raw: asset,
    service: asset.service,
    serviceType: asset.serviceType,
    tags: splitTags.classificationTags,
    tier: asset.tier,
    updatedAt: asset.updatedAt,
    updatedBy: asset.updatedBy,
  };
}

export function resolveAssetEntityType(asset: MetadataAsset): AssetEntityType {
  const value = String(asset.entityType ?? asset.type ?? "table");
  return normalizeAssetEntityType(value);
}

export function normalizeAssetEntityType(value: string): AssetEntityType {
  if (value === "mlModelService") {
    return "mlmodelService";
  }
  if (isMetadataAssetType(value)) {
    return value;
  }
  if (value in assetEntityConfigMap) {
    return value as AssetEntityType;
  }
  return "table";
}

export function getAssetDisplayName(asset: AssetRecord) {
  return asset.displayName || asset.name || asset.fullyQualifiedName || "-";
}

export function getReferenceName(
  reference?: string | { displayName?: string; name?: string; fullyQualifiedName?: string }
) {
  if (!reference) {
    return "";
  }
  if (typeof reference === "string") {
    return reference;
  }
  return reference.displayName || reference.name || reference.fullyQualifiedName || "";
}

export function getAssetTypeLabel(asset: AssetRecord | AssetEntityType) {
  const entityType = typeof asset === "string" ? asset : asset.entityType;
  return getAssetEntityConfig(entityType)?.label || entityType;
}

export function getAssetDetailRoute(asset: AssetRecord) {
  return getAssetEntityConfig(asset.entityType)?.detailRoute?.(asset);
}

export function buildAssetSelectionQueryFilter(
  excludedTagFqn?: string,
  excludedEntityTypes: readonly string[] = ASSET_SELECTION_EXCLUDED_ENTITY_TYPES
): SearchQueryFilter {
  const must: unknown[] = [];

  if (excludedEntityTypes.length > 0) {
    must.push({
      bool: {
        must_not: excludedEntityTypes.map((entityType) => ({
          term: {
            entityType,
          },
        })),
      },
    });
  }

  if (excludedTagFqn?.trim()) {
    must.unshift({
      bool: {
        must_not: [
          {
            term: {
              "tags.tagFQN": excludedTagFqn.trim(),
            },
          },
        ],
      },
    });
  }

  return {
    query: {
      bool: {
        must,
      },
    },
  };
}

export function assetToEntityReference(asset: AssetRecord): EntityReference {
  return {
    displayName: asset.displayName,
    fullyQualifiedName: asset.fullyQualifiedName,
    id: asset.id,
    name: asset.name,
    type: asset.entityType,
  };
}

export function canNavigateAsset(asset: AssetRecord) {
  return Boolean(getAssetDetailRoute(asset));
}

export function canEditAssetDisplayName(asset: AssetRecord) {
  const config = getAssetEntityConfig(asset.entityType);
  return Boolean(config?.supported && config.patchDisplayName && asset.id);
}

export function getEditableAssetType(asset: AssetRecord): MetadataAssetType | undefined {
  return isMetadataAssetType(asset.entityType) ? asset.entityType : undefined;
}

export function createAssetMetadataPatchValues(
  asset: AssetRecord,
  values: AssetMetadataEditValues
) {
  return {
    description: values.description.trim() || undefined,
    displayName: values.displayName.trim() || undefined,
    domains: values.domain ? [values.domain] : [],
    owners: values.owners.length ? values.owners : undefined,
    tags: [
      ...values.tags,
      ...values.glossaryTerms,
      ...(values.tier ? [values.tier] : []),
      ...getPreservedSystemTags(asset),
    ],
  };
}

export function getEditableClassificationTags(asset: AssetRecord) {
  return asset.tags.filter(
    (tag) => tag.source !== "Glossary" && !isTierTag(tag) && !isCertificationTag(tag)
  );
}

function getPreservedSystemTags(asset: AssetRecord) {
  return asset.tags.filter((tag) => isCertificationTag(tag));
}

function isTierTag(tag: { tagFQN?: string }) {
  return tag.tagFQN?.startsWith("Tier.") ?? false;
}

function isCertificationTag(tag: {
  displayName?: string;
  name?: string;
  source?: string;
  tagFQN?: string;
}) {
  const source = tag.source?.toLowerCase();
  const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();

  return source === "certification" || candidate.startsWith("certification.");
}

export function createAssetQueryFilter(
  filters: AssetQueryFilter[] = [],
  entityTypes: AssetEntityType[] = []
) {
  const fields = [
    ...filters,
    ...(entityTypes.length > 0 ? [{ field: "entityType", value: entityTypes }] : []),
  ].filter((field) => field.field && hasFilterValue(field.value));

  if (fields.length === 0) {
    return undefined;
  }

  return {
    query: {
      bool: {
        must: fields.map((field) => {
          const key = field.field === "entityType" ? "entityType.keyword" : field.field;
          const values = Array.isArray(field.value) ? field.value : [field.value];

          return {
            bool: {
              should: values.map((rawValue) => ({
                term: {
                  [key]: field.field === "entityType" ? String(rawValue).toLowerCase() : rawValue,
                },
              })),
            },
          };
        }),
      },
    },
  };
}

export function createAssetSearchParams(
  query: AssetQuery,
  page = 1,
  pageSize = DEFAULT_PAGE_SIZE
): ExploreSearchParams {
  const entityTypes = query.entityTypes?.map((type) => normalizeAssetEntityType(type));
  const queryFilter =
    query.rawQueryFilter ??
    createAssetQueryFilter(query.filters, resolveEntityTypeFilter(entityTypes));

  return {
    deleted: query.includeDeleted ?? false,
    index: resolveSearchIndex(query.searchIndex, entityTypes),
    page,
    query: query.keyword?.trim() || "",
    queryFilter,
    size: pageSize,
    sortField: query.sortField || resolveDefaultSortField(entityTypes),
    sortOrder: query.sortOrder ?? "desc",
    trackTotalHits: true,
  };
}

export function mergeAssetQuery(base: AssetQuery = {}, next: AssetQuery = {}) {
  return {
    ...base,
    ...next,
    entityTypes: next.entityTypes ?? base.entityTypes,
    filters: [...(base.filters ?? []), ...(next.filters ?? [])],
  };
}

function resolveSearchIndex(
  searchIndex: AssetQuery["searchIndex"],
  entityTypes: AssetEntityType[] = []
) {
  if (searchIndex) {
    return searchIndex;
  }
  if (entityTypes.length === 1) {
    const [entityType] = entityTypes;
    return entityType
      ? (getAssetEntityConfig(entityType)?.searchIndex ?? "dataAsset")
      : "dataAsset";
  }
  return "dataAsset";
}

function resolveEntityTypeFilter(entityTypes: AssetEntityType[] = []) {
  if (entityTypes.length > 0) {
    return entityTypes;
  }
  return exploreAssetEntityTypes;
}

function resolveDefaultSortField(entityTypes: AssetEntityType[] = []) {
  if (entityTypes.length === 1) {
    const [entityType] = entityTypes;
    return entityType
      ? (getAssetEntityConfig(entityType)?.defaultSortField ?? "updatedAt")
      : "updatedAt";
  }
  return "updatedAt";
}

function hasFilterValue(value: string | string[]) {
  if (Array.isArray(value)) {
    return value.length > 0;
  }
  return Boolean(value);
}
