import type {
  Classification,
  EntityReference,
  JsonPatchOperation,
  OpenMetadataUser,
  SearchQueryFilter,
  SearchQueryParams,
  Tag,
} from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";

export const TAG_DETAIL_DEFAULT_TAB = "overview" as const;
export const TAG_ASSET_SEARCH_INDEX = "all";

export const TAG_DETAIL_TABS = [
  { label: "概览", value: "overview" },
  { label: "资产", value: "assets" },
  { label: "活动信息流", value: "activity_feed" },
  { label: "数据观测", value: "data_observability" },
] as const;

export type TagDetailTab = (typeof TAG_DETAIL_TABS)[number]["value"];

export interface ParsedTagDetailRoute {
  fqn: string;
  hasUnknownTab: boolean;
  tab: TagDetailTab;
}

export interface TagDetailPermissions {
  Delete: boolean;
  EditAll: boolean;
  ToggleDisabled: boolean;
  ViewAll: boolean;
  ViewBasic: boolean;
}

export type TagDataQualityFilterKey = "certification" | "tags" | "tier";

export function parseTagDetailRouteParam(value: unknown): ParsedTagDetailRoute {
  const segments = routeSegments(value);
  const last = segments.at(-1);
  const tab = isTagDetailTab(last) ? last : TAG_DETAIL_DEFAULT_TAB;
  const hasUnknownTab = segments.length > 1 && Boolean(last) && !isTagDetailTab(last);
  const fqnSegments = tab === last || hasUnknownTab ? segments.slice(0, -1) : segments;

  return {
    fqn: decodeRouteFqn(fqnSegments.join("/")),
    hasUnknownTab,
    tab,
  };
}

export function isTagDetailTab(value: unknown): value is TagDetailTab {
  return TAG_DETAIL_TABS.some((tab) => tab.value === value);
}

export function tagDisplayName(tag?: Pick<Tag, "displayName" | "fullyQualifiedName" | "name">) {
  return tag?.displayName || tag?.name || tag?.fullyQualifiedName || "-";
}

export function tagFqn(tag?: Pick<Tag, "fullyQualifiedName" | "name">) {
  return tag?.fullyQualifiedName || tag?.name || "";
}

export function tagDetailPath(
  tagOrFqn?: Pick<Tag, "fullyQualifiedName" | "name"> | string,
  tab: TagDetailTab = TAG_DETAIL_DEFAULT_TAB
) {
  const fqn = typeof tagOrFqn === "string" ? tagOrFqn : tagFqn(tagOrFqn ?? undefined);
  if (!fqn) {
    return "/ontology/governance/categories";
  }

  const base = `/ontology/governance/categories/${encodeURIComponent(fqn)}`;
  return tab === TAG_DETAIL_DEFAULT_TAB ? base : `${base}/${encodeURIComponent(tab)}`;
}

export function classificationFqn(
  value?: Tag["classification"] | Classification | EntityReference
) {
  if (!value) {
    return "";
  }
  if (typeof value === "string") {
    return value;
  }

  return value.fullyQualifiedName || value.name || value.id || "";
}

export function referenceDisplayName(reference?: EntityReference | string) {
  if (!reference) {
    return "-";
  }
  if (typeof reference === "string") {
    return reference;
  }
  return (
    reference.displayName || reference.name || reference.fullyQualifiedName || reference.id || "-"
  );
}

export function resolveTagDetailPermissions(
  tag: Tag | undefined,
  parentClassification: Classification | undefined,
  currentUser?: OpenMetadataUser
): TagDetailPermissions {
  const authenticated = Boolean(currentUser);
  const parentDisabled = parentClassification?.disabled === true;
  const editable = authenticated && !parentDisabled && !tag?.deleted;
  const hasId = Boolean(tag?.id);

  return {
    Delete:
      editable && hasId && !isSystemProvider(tag) && (isAdminUser(currentUser) || authenticated),
    EditAll: editable,
    ToggleDisabled: editable && hasId,
    ViewAll: authenticated,
    ViewBasic: authenticated,
  };
}

export function isSystemProvider(entity?: Pick<Tag, "provider">) {
  return entity?.provider === "system";
}

export function tagStatus(tag?: Pick<Tag, "deleted" | "disabled">) {
  if (tag?.deleted) {
    return { label: "已删除", variant: "secondary" as const };
  }
  if (tag?.disabled) {
    return { label: "已禁用", variant: "secondary" as const };
  }
  return { label: "生效中", variant: "default" as const };
}

export function buildTagAssetQueryFilter(tagFqnValue: string): SearchQueryFilter {
  return {
    query: {
      bool: {
        must: [
          {
            term: {
              "tags.tagFQN": tagFqnValue,
            },
          },
        ],
      },
    },
  };
}

export function buildTagAssetCountSearchParams(tagFqnValue: string): SearchQueryParams {
  return {
    fetchSource: false,
    index: TAG_ASSET_SEARCH_INDEX,
    query: "",
    queryFilter: buildTagAssetQueryFilter(tagFqnValue) as Record<string, unknown>,
    size: 0,
    trackTotalHits: true,
  };
}

export function tagDataQualityFilterKey(
  tagOrFqn?: Pick<Tag, "classification" | "fullyQualifiedName" | "name"> | string
): TagDataQualityFilterKey {
  const fqn = typeof tagOrFqn === "string" ? tagOrFqn : tagFqn(tagOrFqn);
  const classification =
    typeof tagOrFqn === "string"
      ? (fqn.split(".")[0] ?? "")
      : classificationFqn(tagOrFqn?.classification) || fqn.split(".")[0] || "";
  const normalized = classification.toLowerCase();

  if (normalized === "tier") {
    return "tier";
  }
  if (normalized === "certification") {
    return "certification";
  }
  return "tags";
}

export function buildTagDataQualityFilters(tag: Tag | string) {
  const fqn = typeof tag === "string" ? tag : tagFqn(tag);
  const filterKey = tagDataQualityFilterKey(tag);

  return {
    [filterKey]: fqn ? [fqn] : [],
  };
}

export function formatDateTime(value?: number) {
  if (!value) {
    return "-";
  }

  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

export function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function buildTagDisabledPatch(tag: Tag, disabled: boolean): JsonPatchOperation[] {
  return [
    {
      op: tag.disabled === undefined ? "add" : "replace",
      path: "/disabled",
      value: disabled,
    },
  ];
}

function routeSegments(value: unknown) {
  const rawSegments = Array.isArray(value) ? value : [String(value ?? "")];

  return rawSegments
    .flatMap((segment) => String(segment).split("/"))
    .map((segment) => segment.trim())
    .filter(Boolean);
}

function decodeRouteFqn(raw: string) {
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}
