import type { SearchFilterField } from "@/ontology/components/om/search";

export const DATA_PRODUCT_SEARCH_INDEX = "dataProduct";

export const DATA_PRODUCT_FILTER_FIELDS: SearchFilterField[] = [
  { key: "ownerDisplayName", label: "所有者" },
  { key: "domains.displayName.keyword", label: "域" },
  { key: "classificationTags", label: "标签" },
  { key: "glossaryTags", label: "术语" },
];
