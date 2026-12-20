export const NULL_OPTION_KEY = "OM_NULL_FIELD";

export interface SearchFilterOption {
  count?: number;
  description?: string;
  key: string;
  label: string;
  labelKeyOptions?: Record<string, string | number | boolean>;
  raw?: unknown;
}

export interface SearchFilterField {
  dropdownClass?: string;
  hideCounts?: boolean;
  hideSearchBar?: boolean;
  key: string;
  label: string;
  labelKeyOptions?: Record<string, string | number | boolean>;
  options?: SearchFilterOption[];
  searchIndex?: string;
  searchKey?: string;
  singleSelect?: boolean;
  value?: SearchFilterOption[];
}

export interface SearchAggregationBucket {
  doc_count: number;
  key: string;
}

export interface SearchAggregationGroup {
  buckets: SearchAggregationBucket[];
}

export type SearchAggregations = Record<string, SearchAggregationGroup>;

export interface SearchFilterRequestContext {
  defaultQueryFilter?: Record<string, unknown>;
  deleted?: boolean;
  independent?: boolean;
  optionPageSize?: number;
  queryText?: string;
  searchText?: string;
}
