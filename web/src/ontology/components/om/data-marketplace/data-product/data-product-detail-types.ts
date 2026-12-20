import type {
  DataProduct,
  EntityReference,
  JsonPatchOperation,
  OpenMetadataUser,
  SearchQueryFilter,
  TagLabel,
} from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";

export const DATA_PRODUCT_DETAIL_DEFAULT_TAB = "overview" as const;

export const DATA_PRODUCT_DETAIL_TABS = [
  { label: "概览", value: "overview" },
  { label: "活动信息流", value: "activity-feed" },
  { label: "输入/输出端口", value: "input-output-ports" },
  { label: "资产", value: "assets" },
  { label: "数据契约", value: "contract" },
  { label: "自定义属性", value: "custom-properties" },
] as const;

export type DataProductDetailTab = (typeof DATA_PRODUCT_DETAIL_TABS)[number]["value"];

export interface DataProductDetailPermissions {
  Delete: boolean;
  EditAll: boolean;
  EditCustomFields: boolean;
  ViewAll: boolean;
  ViewBasic: boolean;
  ViewCustomFields: boolean;
}

export function resolveDataProductDetailPermissions(
  dataProduct: DataProduct | undefined,
  currentUser?: OpenMetadataUser
): DataProductDetailPermissions {
  const authenticated = Boolean(currentUser);
  const admin = isAdminUser(currentUser);
  const editable = admin && !dataProduct?.deleted;

  return {
    Delete: admin && !dataProduct?.deleted,
    EditAll: editable,
    EditCustomFields: editable,
    ViewAll: admin && authenticated,
    ViewBasic: authenticated,
    ViewCustomFields: admin && authenticated,
  };
}

export function isDataProductDetailTab(value: unknown): value is DataProductDetailTab {
  return DATA_PRODUCT_DETAIL_TABS.some((tab) => tab.value === value);
}

export function visibleDataProductDetailTabs(permissions: DataProductDetailPermissions) {
  void permissions;
  return DATA_PRODUCT_DETAIL_TABS;
}

export function dataProductDisplayName(
  dataProduct?: Pick<DataProduct, "displayName" | "fullyQualifiedName" | "name">
) {
  return (
    dataProduct?.displayName?.trim() ||
    dataProduct?.name?.trim() ||
    dataProduct?.fullyQualifiedName?.trim() ||
    "-"
  );
}

export function dataProductFqn(dataProduct?: Pick<DataProduct, "fullyQualifiedName" | "name">) {
  return dataProduct?.fullyQualifiedName || dataProduct?.name || "";
}

export function encodeDataProductFqn(fqn: string) {
  return encodeURIComponent(fqn);
}

export function decodeDataProductFqn(value: string | string[]) {
  const raw = Array.isArray(value) ? value.join("/") : value;
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw
      .split("/")
      .map((part) => {
        try {
          return decodeURIComponent(part);
        } catch {
          return part;
        }
      })
      .join("/");
  }
}

export function dataProductDetailPath(
  dataProductOrFqn: string | Pick<DataProduct, "fullyQualifiedName" | "name">,
  tab?: DataProductDetailTab
) {
  const fqn =
    typeof dataProductOrFqn === "string" ? dataProductOrFqn : dataProductFqn(dataProductOrFqn);
  if (!fqn) {
    return "/ontology/data-marketplace/data-product";
  }

  const base = `/ontology/data-marketplace/data-product/${encodeDataProductFqn(fqn)}`;
  return tab && tab !== DATA_PRODUCT_DETAIL_DEFAULT_TAB ? `${base}/${tab}` : base;
}

export interface ParsedDataProductRoute {
  fqn: string;
  tab: DataProductDetailTab;
}

export function parseDataProductRouteParam(
  value: string | string[] | undefined
): ParsedDataProductRoute {
  const parts = (Array.isArray(value) ? value : String(value ?? "").split("/"))
    .map((part) => part.trim())
    .filter(Boolean);
  const lastPart = parts.at(-1);
  const tab = isDataProductDetailTab(lastPart) ? lastPart : DATA_PRODUCT_DETAIL_DEFAULT_TAB;
  const fqnParts = tab === DATA_PRODUCT_DETAIL_DEFAULT_TAB ? parts : parts.slice(0, -1);

  return {
    fqn: decodeDataProductFqn(fqnParts),
    tab,
  };
}

export function referenceDisplayName(reference?: EntityReference) {
  return (
    reference?.displayName?.trim() ||
    reference?.name?.trim() ||
    reference?.fullyQualifiedName?.trim() ||
    reference?.id?.trim() ||
    "-"
  );
}

export function tagDisplayName(tag?: TagLabel) {
  return tag?.displayName || tag?.name || tag?.tagFQN || "-";
}

export function splitDataProductTags(tags: TagLabel[] = []) {
  return {
    classificationTags: tags.filter((tag) => tag.source !== "Glossary"),
    glossaryTerms: tags.filter((tag) => tag.source === "Glossary"),
  };
}

export function getTierTag(tags: TagLabel[] = []) {
  return tags.find((tag) => tag.tagFQN?.startsWith("Tier."));
}

export function getCertificationTag(tags: TagLabel[] = []) {
  return tags.find((tag) => {
    const source = tag.source?.toLowerCase();
    const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
    return source === "certification" || candidate.startsWith("certification.");
  });
}

export function getDataProductCertificationTag(dataProduct?: DataProduct) {
  const certification = dataProduct?.certification;
  if (certification && typeof certification === "object") {
    if ("tagLabel" in certification) {
      return certification.tagLabel as TagLabel;
    }
    if ("tagFQN" in certification) {
      return certification as TagLabel;
    }
  }
  return getCertificationTag(dataProduct?.tags);
}

export function getDataProductClassificationTags(tags: TagLabel[] = []) {
  return splitDataProductTags(tags).classificationTags.filter(
    (tag) => !tag.tagFQN?.startsWith("Tier.") && !isCertificationTag(tag)
  );
}

export function formatDataProductDate(value?: number | string) {
  if (!value) {
    return "-";
  }
  const timestamp =
    typeof value === "number" ? (value < 10_000_000_000 ? value * 1000 : value) : Date.parse(value);
  if (Number.isNaN(timestamp)) {
    return "-";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(timestamp));
}

export function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

export function buildDataProductAssetRelationFilter(fqn: string): SearchQueryFilter {
  return {
    query: {
      bool: {
        must: [
          {
            term: {
              "dataProducts.fullyQualifiedName": fqn,
            },
          },
        ],
        must_not: [
          {
            terms: {
              entityType: [
                "dataProduct",
                "table_column",
                "tableColumn",
                "testSuite",
                "testCase",
                "query",
              ],
            },
          },
        ],
      },
    },
  };
}

export function buildDataProductAssetPickerFilter(
  fqn: string,
  domains: EntityReference[] = []
): SearchQueryFilter {
  const domainFqns = domains
    .map((domain) => domain.fullyQualifiedName || domain.name)
    .filter((domain): domain is string => Boolean(domain));
  const must: unknown[] = [];
  if (domainFqns.length) {
    must.push({
      bool: {
        should: domainFqns.flatMap((domain) => [
          { term: { "domains.fullyQualifiedName": domain } },
          { prefix: { "domains.fullyQualifiedName": `${domain}.` } },
        ]),
      },
    });
  }

  return {
    query: {
      bool: {
        must,
        must_not: [
          {
            term: {
              "dataProducts.fullyQualifiedName": fqn,
            },
          },
          {
            terms: {
              entityType: [
                "dataProduct",
                "table_column",
                "tableColumn",
                "testSuite",
                "testCase",
                "query",
              ],
            },
          },
        ],
      },
    },
  };
}

export function assetReferenceFromEntity(
  entity: Pick<EntityReference, "id" | "type" | "name" | "displayName" | "fullyQualifiedName">
): EntityReference {
  return {
    displayName: entity.displayName,
    fullyQualifiedName: entity.fullyQualifiedName,
    id: entity.id,
    name: entity.name,
    type: entity.type,
  };
}

const DATA_PRODUCT_PATCH_KEYS = [
  "certification",
  "description",
  "displayName",
  "domains",
  "experts",
  "owners",
  "tags",
] as const;

const DATA_PRODUCT_ARRAY_PATCH_KEYS = new Set<(typeof DATA_PRODUCT_PATCH_KEYS)[number]>([
  "domains",
  "experts",
  "owners",
  "tags",
]);

export function buildDataProductMetadataPatch(
  current: DataProduct,
  next: Partial<
    Pick<
      DataProduct,
      "description" | "displayName" | "domains" | "experts" | "owners" | "tags" | "certification"
    >
  >
): JsonPatchOperation[] {
  const patch: JsonPatchOperation[] = [];

  for (const key of DATA_PRODUCT_PATCH_KEYS) {
    if (!(key in next)) {
      continue;
    }

    const currentValue = current[key];
    const nextValue = next[key];
    const comparableCurrent = DATA_PRODUCT_ARRAY_PATCH_KEYS.has(key)
      ? (currentValue ?? [])
      : currentValue;
    const comparableNext = DATA_PRODUCT_ARRAY_PATCH_KEYS.has(key) ? (nextValue ?? []) : nextValue;

    if (isEqualPatchValue(comparableCurrent, comparableNext)) {
      continue;
    }

    if (nextValue === undefined || nextValue === null) {
      patch.push({ op: "remove", path: `/${key}` });
      continue;
    }

    patch.push({
      op: currentValue === undefined ? "add" : "replace",
      path: `/${key}`,
      value: nextValue,
    });
  }

  return patch;
}

function isEqualPatchValue(left: unknown, right: unknown) {
  return JSON.stringify(left ?? null) === JSON.stringify(right ?? null);
}

function isCertificationTag(tag: TagLabel) {
  const source = tag.source?.toLowerCase();
  const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
  return source === "certification" || candidate.startsWith("certification.");
}
