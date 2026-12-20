import type {
  EntityReference,
  Glossary,
  GlossaryTerm,
  GlossaryTermRelationType,
  OpenMetadataUser,
  SearchQueryFilter,
  SearchQueryParams,
  TermRelation,
} from "@/ontology/api/om";
import {
  glossaryReferenceFqn,
  glossaryTermDetailPath,
  isSystemProvider,
  normalizeGlossaryFqn,
} from "../glossary-utils";

export const GLOSSARY_TERM_DETAIL_DEFAULT_TAB = "overview" as const;
export const GLOSSARY_TERM_ASSET_SEARCH_INDEX = "all";
export const GLOSSARY_TERM_ASSET_SELECTION_SEARCH_INDEX = "dataAsset";
export const GLOSSARY_TERM_ASSET_SELECTION_EXCLUDED_ENTITY_TYPES = [
  "glossaryTerm",
  "tag",
  "dataProduct",
] as const;

export const GLOSSARY_TERM_DETAIL_TABS = [
  { label: "概览", value: "overview" },
  { label: "子术语", value: "glossary_terms" },
  { label: "资产", value: "assets" },
  { label: "活动信息流", value: "activity_feed" },
  { label: "关系图谱", value: "relations_graph" },
  { label: "自定义属性", value: "custom_properties" },
  { label: "数据观测", value: "data_observability" },
] as const;

export type GlossaryTermDetailTab = (typeof GLOSSARY_TERM_DETAIL_TABS)[number]["value"];

export interface ParsedGlossaryTermDetailRoute {
  fqn: string;
  hasUnknownTab: boolean;
  tab: GlossaryTermDetailTab;
}

export interface GlossaryTermDetailPermissions {
  Create: boolean;
  Delete: boolean;
  EditAll: boolean;
  ViewAll: boolean;
  ViewBasic: boolean;
  ViewCustomFields: boolean;
}

export interface NormalizedRelatedTerm {
  relationType: string;
  term: EntityReference;
}

export function parseGlossaryTermDetailRouteParam(value: unknown): ParsedGlossaryTermDetailRoute {
  const segments = routeSegments(value);
  const last = segments.at(-1);
  const tab = isGlossaryTermDetailTab(last) ? last : GLOSSARY_TERM_DETAIL_DEFAULT_TAB;
  const hasUnknownTab = segments.length > 1 && Boolean(last) && !isGlossaryTermDetailTab(last);
  const fqnSegments = tab === last || hasUnknownTab ? segments.slice(0, -1) : segments;

  return {
    fqn: decodeRouteFqn(fqnSegments.join("/")),
    hasUnknownTab,
    tab,
  };
}

export function isGlossaryTermDetailTab(value: unknown): value is GlossaryTermDetailTab {
  return GLOSSARY_TERM_DETAIL_TABS.some((tab) => tab.value === value);
}

export function termDetailPath(
  termOrFqn?: Pick<GlossaryTerm, "fullyQualifiedName" | "name"> | string,
  tab?: GlossaryTermDetailTab
) {
  return glossaryTermDetailPath(termOrFqn, tab);
}

export function termDisplayName(
  term?: Pick<GlossaryTerm, "displayName" | "fullyQualifiedName" | "name">
) {
  return term?.displayName || term?.name || term?.fullyQualifiedName || "--";
}

export function termFqn(term?: Pick<GlossaryTerm, "fullyQualifiedName" | "name">) {
  return normalizeGlossaryFqn(term);
}

export function referenceDisplayName(reference?: EntityReference | string) {
  if (!reference) {
    return "--";
  }
  if (typeof reference === "string") {
    return reference;
  }
  return (
    reference.displayName || reference.name || reference.fullyQualifiedName || reference.id || "--"
  );
}

export function normalizeRelatedTerms(
  values?: Array<TermRelation | EntityReference>
): NormalizedRelatedTerm[] {
  return (values ?? [])
    .map((value) => {
      if ("term" in value && value.term) {
        return {
          relationType: value.relationType || "relatedTo",
          term: value.term,
        };
      }
      return {
        relationType: "relatedTo",
        term: value as EntityReference,
      };
    })
    .filter((value) => Boolean(value.term.id || value.term.fullyQualifiedName || value.term.name));
}

export function relationTypeDisplayName(
  value?: string,
  relationTypes: Array<Pick<GlossaryTermRelationType, "displayName" | "name">> = []
) {
  const relationType = value?.trim();
  if (!relationType) {
    return "--";
  }
  return (
    relationTypes.find((item) => item.name === relationType)?.displayName?.trim() || relationType
  );
}

export function resolveGlossaryTermDetailPermissions(
  term: GlossaryTerm | undefined,
  glossary: Glossary | undefined,
  currentUser?: OpenMetadataUser
): GlossaryTermDetailPermissions {
  const authenticated = Boolean(currentUser);
  const writable =
    authenticated &&
    !term?.deleted &&
    !term?.disabled &&
    !glossary?.disabled &&
    !isSystemProvider(term);
  const hasId = Boolean(term?.id);
  const approved = (term?.entityStatus ?? "Approved") === "Approved";

  return {
    Create:
      writable &&
      approved &&
      Boolean(termFqn(term)) &&
      Boolean(glossaryReferenceFqn(term?.glossary) || normalizeGlossaryFqn(glossary)),
    Delete: writable && hasId,
    EditAll: writable && hasId,
    ViewAll: authenticated,
    ViewBasic: authenticated,
    ViewCustomFields: authenticated,
  };
}

export function termStatus(term?: GlossaryTerm) {
  if (term?.deleted) {
    return { label: "已删除", status: "Archived" as const };
  }
  if (term?.disabled) {
    return { disabled: true, label: "已禁用" };
  }
  return { label: term?.entityStatus || "Approved", status: term?.entityStatus };
}

export function buildGlossaryTermAssetQueryFilter(fqn: string): SearchQueryFilter {
  return {
    query: {
      bool: {
        must: [{ term: { "tags.tagFQN": fqn } }],
      },
    },
  };
}

export function buildGlossaryTermAssetCountSearchParams(fqn: string): SearchQueryParams {
  return {
    fetchSource: false,
    index: GLOSSARY_TERM_ASSET_SEARCH_INDEX,
    query: "",
    queryFilter: buildGlossaryTermAssetQueryFilter(fqn) as Record<string, unknown>,
    size: 0,
    trackTotalHits: true,
  };
}

export function buildGlossaryTermDataQualityFilters(fqn: string) {
  return {
    glossaryTerms: fqn ? [fqn] : [],
  };
}

export function isSafeHttpUrl(value?: string) {
  if (!value) {
    return false;
  }
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function isSafeCssColor(value?: string) {
  return Boolean(
    value &&
      (/^#[0-9a-f]{3,8}$/i.test(value) ||
        /^rgb(a)?\([\d\s.,%]+\)$/i.test(value) ||
        /^[a-z]+$/i.test(value))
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
