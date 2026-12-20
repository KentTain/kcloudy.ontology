import type { SearchFilterField } from "./search-filter.types";

export const DATA_ASSET_FILTER_FIELDS: SearchFilterField[] = [
  { key: "entityType.keyword", label: "数据资产" },
  { key: "domains.displayName.keyword", label: "域" },
  { key: "ownerDisplayName", label: "所有者" },
  { key: "tags.tagFQN", label: "标签" },
  { key: "tier.tagFQN", label: "分级" },
  { key: "certification.tagLabel.tagFQN", label: "认证" },
  { key: "service.displayName.keyword", label: "服务" },
  { key: "serviceType", label: "服务类型" },
  // { key: "glossaryTags", label: "术语" },
];

export const COMMON_FILTER_FIELDS: SearchFilterField[] = [
  { key: "domains.displayName.keyword", label: "域" },
  { key: "ownerDisplayName", label: "所有者" },
  { key: "tags.tagFQN", label: "标签" },
  { key: "tier.tagFQN", label: "分级" },
  { key: "service.displayName.keyword", label: "服务" },
  { key: "serviceType", label: "服务类型" },
];

export const GLOSSARY_TERM_FILTER_FIELDS: SearchFilterField[] = [
  { key: "domains.displayName.keyword", label: "域" },
  { key: "ownerDisplayName", label: "所有者" },
  { key: "tags.tagFQN", label: "标签" },
  { key: "glossary.name.keyword", label: "术语表" },
  { key: "entityStatus", label: "状态" },
];
