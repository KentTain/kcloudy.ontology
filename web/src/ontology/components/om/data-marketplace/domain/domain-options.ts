import {
  BookOpenIcon,
  Columns3Icon,
  GitForkIcon,
  ListTreeIcon,
  PackagePlusIcon,
  PanelLeftIcon,
  Settings2Icon,
  SquareActivityIcon,
} from "lucide-vue-next";

import type { DomainType } from "@/ontology/api/om";
import type { SearchFilterField } from "@/ontology/components/om/search";

export type DomainViewMode = "tree-table" | "split";

export type DomainDetailsTab =
  | "overview"
  | "assets"
  | "subdomains"
  | "data-products"
  | "activity-feed"
  | "custom-properties";

export const DOMAIN_SEARCH_INDEX = "domain";

export const DOMAIN_FILTER_FIELDS: SearchFilterField[] = [
  { key: "ownerDisplayName", label: "所有者" },
  { key: "classificationTags", label: "标签" },
  { key: "glossaryTags", label: "术语" },
  { key: "domainType.keyword", label: "域类型" },
];

export const DOMAIN_ROOT_QUERY_FILTER: Record<string, unknown> = {
  query: {
    bool: {
      must: [
        {
          bool: {
            must_not: [
              {
                exists: {
                  field: "parent",
                },
              },
            ],
          },
        },
      ],
    },
  },
};

export const DOMAIN_VIEW_MODE_OPTIONS: Array<{
  icon: typeof ListTreeIcon;
  label: string;
  value: DomainViewMode;
}> = [
  { icon: PanelLeftIcon, label: "左右布局", value: "split" },
  { icon: ListTreeIcon, label: "树形表格", value: "tree-table" },
];

export const DOMAIN_DETAILS_TABS: Array<{
  icon: typeof BookOpenIcon;
  label: string;
  value: DomainDetailsTab;
}> = [
  { icon: BookOpenIcon, label: "概览", value: "overview" },
  { icon: Columns3Icon, label: "资产", value: "assets" },
  { icon: GitForkIcon, label: "子域", value: "subdomains" },
  { icon: PackagePlusIcon, label: "数据产品", value: "data-products" },
  { icon: SquareActivityIcon, label: "活动信息流", value: "activity-feed" },
  { icon: Settings2Icon, label: "自定义属性", value: "custom-properties" },
];

export const DOMAIN_TYPE_OPTIONS: Array<{
  label: string;
  value: DomainType;
}> = [
  { label: "消费者对齐", value: "Consumer-aligned" },
  { label: "来源对齐", value: "Source-aligned" },
  { label: "聚合", value: "Aggregate" },
];
