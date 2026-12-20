import type {
  ApiCollectionEntity,
  ApiCollectionListResponse,
  SettingsTagLabel,
} from "@/ontology/api/om";
import {
  buildServiceAssetSearchQueryFilter,
  encodeFqnRouteParam,
  getCertificationTag,
  getNonSystemTags,
  getTierTag,
  tagLabel,
} from "../service-detail/service-detail-utils";

export const API_COLLECTION_SEARCH_INDEX = "apiCollection";

export function apiCollectionDisplayName(entity: ApiCollectionEntity) {
  return entity.displayName || entity.name || entity.fullyQualifiedName || "-";
}

export function apiCollectionRoute(entity: ApiCollectionEntity) {
  return `/ontology/api-collection/${encodeFqnRouteParam(entity.fullyQualifiedName || entity.name)}`;
}

export function apiCollectionSearchFilter(serviceFqn: string, searchTerm: string) {
  return buildServiceAssetSearchQueryFilter(serviceFqn, searchTerm);
}

export function apiCollectionPageTotal(
  response: ApiCollectionListResponse,
  page: number,
  pageSize: number
) {
  return (
    response.paging?.total ??
    (page - 1) * pageSize + response.data.length + (response.paging?.after ? pageSize : 0)
  );
}

export function apiCollectionCertificationTag(
  entity: ApiCollectionEntity
): SettingsTagLabel | undefined {
  const certification = entity.certification;
  if (certification && "tagLabel" in certification) {
    return certification.tagLabel;
  }
  if (isTagLabel(certification)) {
    return certification;
  }

  return getCertificationTag(entity.tags) ?? findLooseCertificationTag(entity.tags);
}

export function apiCollectionClassificationTags(entity: ApiCollectionEntity) {
  return getNonSystemTags(entity.tags).filter((tag) => tag.source !== "Glossary");
}

export function apiCollectionTierLabel(entity: ApiCollectionEntity) {
  const tier = getTierTag(entity.tags);
  return tier ? tagLabel(tier) : "-";
}

function isTagLabel(value: unknown): value is SettingsTagLabel {
  if (!value || typeof value !== "object") {
    return false;
  }
  const record = value as Record<string, unknown>;
  return "tagFQN" in record || "name" in record || "displayName" in record;
}

function findLooseCertificationTag(tags?: SettingsTagLabel[]) {
  return (tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    if (source === "certification") {
      return true;
    }
    const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
    return candidate.startsWith("certification.");
  });
}
