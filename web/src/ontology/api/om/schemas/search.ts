import type { MetadataAsset, SearchAggregations } from "./explore";

export interface SearchQueryParams {
  deleted?: boolean;
  excludeSourceFields?: string[];
  fetchSource?: boolean;
  from?: number;
  includeSourceFields?: string[];
  includeTopHit?: boolean;
  index: string | string[];
  postFilter?: Record<string, unknown>;
  query?: string;
  queryFilter?: Record<string, unknown>;
  size?: number;
  sortField?: string;
  sortOrder?: "asc" | "desc";
  trackTotalHits?: boolean;
}

export interface SearchTopHit {
  _id?: string;
  _source?: Record<string, unknown>;
}

export interface SearchAggregateParams {
  deleted?: boolean;
  field: string;
  independent?: boolean;
  index: string | string[];
  query?: Record<string, unknown> | string;
  queryText?: string;
  size?: number;
  sourceFields?: string;
  value?: string;
}

export interface SearchAggregateBody {
  fieldName: string;
  fieldValue?: string;
  index: string;
  query?: Record<string, unknown> | string;
  size?: number;
}

export interface SearchResponseLike<TSource = MetadataAsset> {
  _shards?: unknown;
  aggregations?: SearchAggregations;
  hits: {
    hits: Array<{
      _id?: string;
      _index?: string;
      _score?: number;
      _source: TSource;
      sort?: unknown[];
    }>;
    total: {
      relation?: string;
      value: number;
    };
  };
  timed_out?: boolean;
  took?: number;
}
