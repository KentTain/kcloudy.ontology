import type {
  SearchAggregationBucket,
  SearchAggregationGroup,
  SearchAggregations,
  SearchFilterField,
  SearchFilterOption,
} from "./search-filter.types";
import { NULL_OPTION_KEY } from "./search-filter.types";

const TERMS_PREFIX = "sterms#";
const ENTITY_TYPE_FIELD = "entityType";
const ENTITY_TYPE_KEYWORD_FIELD = "entityType.keyword";

type QueryFilter = Record<string, unknown>;

export function normalizeAggregationKey(key: string): string {
  return key.startsWith(TERMS_PREFIX) ? key.slice(TERMS_PREFIX.length) : key;
}

export function normalizeSearchAggregations(
  aggregations?: SearchAggregations
): SearchAggregations | undefined {
  if (!aggregations) {
    return undefined;
  }

  return Object.fromEntries(
    Object.entries(aggregations).map(([key, group]) => [normalizeAggregationKey(key), group])
  );
}

export function getAggregationGroup(
  aggregations: SearchAggregations | undefined,
  fieldKey: string
): SearchAggregationGroup | undefined {
  if (!aggregations) {
    return undefined;
  }

  return (
    aggregations[fieldKey] ??
    aggregations[`${TERMS_PREFIX}${fieldKey}`] ??
    normalizeSearchAggregations(aggregations)?.[fieldKey]
  );
}

export function bucketsToOptions(buckets: SearchAggregationBucket[] = []): SearchFilterOption[] {
  const seen = new Set<string>();
  const options: SearchFilterOption[] = [];

  for (const bucket of buckets) {
    if (!bucket.key || seen.has(bucket.key)) {
      continue;
    }
    seen.add(bucket.key);
    options.push({
      count: bucket.doc_count,
      key: bucket.key,
      label: bucket.key,
      raw: bucket,
    });
  }

  return options;
}

export function getSelectedOptionLabelString(
  selectedOptions: SearchFilterOption[] = [],
  showAllOptions = false
): string {
  const labels = selectedOptions.map((option) => option.label).join(", ");
  if (labels.length < 15 || showAllOptions) {
    return labels;
  }

  return `${labels.slice(0, 11)}...`;
}

export function sortOptionsWithSelectedFirst(
  options: SearchFilterOption[],
  selectedOptions: SearchFilterOption[]
): SearchFilterOption[] {
  const selectedKeys = new Set(selectedOptions.map((option) => option.key));
  const optionByKey = new Map(options.map((option) => [option.key, option]));
  const selected = selectedOptions.map((option) => optionByKey.get(option.key) ?? option);
  const unselected = options.filter((option) => !selectedKeys.has(option.key));

  return [...dedupeOptions(selected), ...sortByCountDesc(unselected)];
}

export function getExploreQueryFilterMust(fields: SearchFilterField[] = []): unknown[] {
  const must: unknown[] = [];

  for (const field of fields) {
    const values = field.value ?? [];
    if (values.length === 0) {
      continue;
    }

    const queryFieldKey = field.key === ENTITY_TYPE_FIELD ? ENTITY_TYPE_KEYWORD_FIELD : field.key;
    const should = values.map((filterValue) => {
      if (filterValue.key === NULL_OPTION_KEY) {
        return {
          bool: {
            must_not: { exists: { field: queryFieldKey } },
          },
        };
      }

      return {
        term: {
          [queryFieldKey]:
            field.key === ENTITY_TYPE_FIELD ? filterValue.key.toLowerCase() : filterValue.key,
        },
      };
    });

    if (should.length > 0) {
      must.push({ bool: { should } });
    }
  }

  return must;
}

export function getQuickFilterQuery(fields: SearchFilterField[] = []): QueryFilter | undefined {
  const must = getExploreQueryFilterMust(fields);

  return must.length > 0
    ? {
        query: {
          bool: {
            must,
          },
        },
      }
    : undefined;
}

export function createSearchFilterField(key: string, value: string | string[]): SearchFilterField {
  const values = Array.isArray(value) ? value : [value];

  return {
    key,
    label: key,
    value: values.map((item) => ({
      key: item,
      label: item,
    })),
  };
}

export function mergeSearchQueryFilters(
  ...filters: Array<QueryFilter | undefined>
): QueryFilter | undefined {
  const must: unknown[] = [];
  const mustNot: unknown[] = [];

  for (const filter of filters) {
    if (!filter || Object.keys(filter).length === 0) {
      continue;
    }

    const bool = getRecord(getRecord(filter.query)?.bool);
    const filterMust = bool?.must;
    const filterMustNot = bool?.must_not;

    if (bool) {
      // bool 信封内 must 缺失时不再整体推入 query（must_not 已单独提取，
      // 整体推入会产生后端解析为空的噪音条件）
      if (Array.isArray(filterMust)) {
        must.push(...filterMust);
      } else if (filterMust) {
        must.push(filterMust);
      }
    } else if (filter.query) {
      must.push(filter.query);
    } else {
      must.push(filter);
    }
    // must_not 必须随合并保留——域资产页签的 must_not 排除 dataProduct/
    // tableColumn，丢失后数据产品会混入资产列表（2026-11-20 修复）
    if (Array.isArray(filterMustNot)) {
      mustNot.push(...filterMustNot);
    } else if (filterMustNot) {
      mustNot.push(filterMustNot);
    }
  }

  if (must.length === 0 && mustNot.length === 0) {
    return undefined;
  }
  const bool: Record<string, unknown> = {};
  if (must.length > 0) {
    bool.must = must;
  }
  if (mustNot.length > 0) {
    bool.must_not = mustNot;
  }
  return {
    query: {
      bool,
    },
  };
}

function sortByCountDesc(options: SearchFilterOption[]) {
  return [...dedupeOptions(options)].sort((left, right) => (right.count ?? 0) - (left.count ?? 0));
}

function dedupeOptions(options: SearchFilterOption[]) {
  const seen = new Set<string>();
  const result: SearchFilterOption[] = [];

  for (const option of options) {
    if (seen.has(option.key)) {
      continue;
    }
    seen.add(option.key);
    result.push(option);
  }

  return result;
}

function getRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : undefined;
}
