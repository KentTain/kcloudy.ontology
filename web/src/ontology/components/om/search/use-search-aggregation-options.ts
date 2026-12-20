import { ref } from "vue";

import { metadataClient } from "@/ontology/api/om";
import type {
  SearchAggregations,
  SearchFilterField,
  SearchFilterOption,
  SearchFilterRequestContext,
} from "./search-filter.types";
import {
  bucketsToOptions,
  getAggregationGroup,
  mergeSearchQueryFilters,
} from "./search-filter-utils";

export function useSearchAggregationOptions(params: {
  aggregations?: () => SearchAggregations | undefined;
  index: () => string | string[];
}) {
  const loading = ref(false);

  async function getOptions(
    field: SearchFilterField,
    searchValue: string,
    context: SearchFilterRequestContext = {}
  ): Promise<SearchFilterOption[]> {
    if (field.options) {
      return filterStaticOptions(field.options, searchValue);
    }

    const searchKey = field.searchKey ?? field.key;
    const aggregationGroup =
      !searchValue && getAggregationGroup(params.aggregations?.(), searchKey);
    if (aggregationGroup) {
      return bucketsToOptions(aggregationGroup.buckets);
    }

    loading.value = true;
    try {
      const response = await metadataClient.api.search.aggregate({
        deleted: context.deleted ?? false,
        field: searchKey,
        independent: context.independent,
        index: field.searchIndex ?? params.index(),
        query: mergeSearchQueryFilters(context.defaultQueryFilter),
        queryText: context.searchText,
        size: context.optionPageSize,
        value: searchValue,
      });
      const group = getAggregationGroup(response.aggregations, searchKey);

      return bucketsToOptions(group?.buckets ?? []);
    } finally {
      loading.value = false;
    }
  }

  return {
    getOptions,
    loading,
  };
}

function filterStaticOptions(
  options: SearchFilterOption[],
  searchValue: string
): SearchFilterOption[] {
  const text = searchValue.trim().toLowerCase();
  if (!text) {
    return options;
  }

  return options.filter((option) => option.label.toLowerCase().includes(text));
}
