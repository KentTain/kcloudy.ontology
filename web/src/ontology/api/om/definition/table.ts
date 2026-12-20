import { request } from "../metadata-client";
import type {
  TableColumn,
  TableColumnProfileResponse,
  TableColumnsResponse,
  TableCsvExportResponse,
  TableDeleteParams,
  TableDetailEntity,
  TableProfileResponse,
  TableProfilerConfig,
  TableQueryEntity,
  TableQuerySearchParams,
  TableSampleDataParams,
  TableSampleDataResponse,
  TableVotePayload,
} from "../schemas";
import { explore } from "./explore";

const API_PREFIX = "/api/v1";
const TABLE_DETAIL_FIELDS =
  "columns,followers,joins,tags,owners,dataModel,tableConstraints,schemaDefinition,domains,dataProducts,votes,extension,testSuite,usageSummary,certification,service,database,databaseSchema,tableType";
const QUERY_SEARCH_INDEX = "query_search_index";

function encode(value: string) {
  return encodeURIComponent(value);
}

function withQuery(path: string, params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    if (Array.isArray(value)) {
      if (value.length > 0) {
        searchParams.set(key, value.join(","));
      }
      continue;
    }
    searchParams.set(key, String(value));
  }
  const query = searchParams.toString();
  return query ? `${path}?${query}` : path;
}

function patchInit(body: unknown): RequestInit {
  return {
    body: JSON.stringify(body),
    headers: {
      "Content-Type": "application/json-patch+json",
    },
    method: "PATCH",
  };
}

function putInit(body: unknown): RequestInit {
  return {
    body: JSON.stringify(body),
    headers: {
      "Content-Type": "application/json",
    },
    method: "PUT",
  };
}

function tableNamePath(fqn: string) {
  return `${API_PREFIX}/tables/name/${encode(fqn)}`;
}

function tableIdPath(id: string) {
  return `${API_PREFIX}/tables/${encode(id)}`;
}

function columnNamePath(fqn: string) {
  return `${API_PREFIX}/columns/name/${encode(fqn)}`;
}

function mergeQueryFilter(left?: Record<string, unknown>, right?: Record<string, unknown>) {
  const must = [...normalizeMust(left), ...normalizeMust(right)];
  return must.length
    ? {
        query: {
          bool: {
            must,
          },
        },
      }
    : undefined;
}

function normalizeMust(filter?: Record<string, unknown>) {
  const query = filter?.query as
    | {
        bool?: {
          must?: unknown[];
        };
      }
    | undefined;
  return Array.isArray(query?.bool?.must) ? query.bool.must : [];
}

function buildTableQueryFilter(tableId?: string, tableFqn?: string) {
  const should: unknown[] = [];
  if (tableId) {
    should.push({ term: { "queryUsedIn.id": tableId } });
  }
  if (tableFqn) {
    should.push({
      term: { "queryUsedIn.fullyQualifiedName.keyword": tableFqn },
    });
    should.push({
      term: { entityLink: `<#E::table::${tableFqn}>` },
    });
  }

  return should.length
    ? {
        query: {
          bool: {
            must: [
              {
                bool: {
                  minimum_should_match: 1,
                  should,
                },
              },
            ],
          },
        },
      }
    : undefined;
}

export const table = {
  addFollower: (id: string, userId: string) =>
    request<{ changeDescription?: { fieldsAdded?: Array<{ newValue?: unknown }> } }>(
      `${tableIdPath(id)}/followers`,
      {
        body: JSON.stringify(userId),
        method: "PUT",
      }
    ),
  deleteById: (id: string, params: TableDeleteParams = {}) =>
    request<void>(
      withQuery(tableIdPath(id), {
        hardDelete: params.hardDelete ?? false,
        recursive: params.recursive ?? true,
      }),
      { method: "DELETE" }
    ),
  deleteSampleData: (id: string) =>
    request<void>(`${tableIdPath(id)}/sampleData`, { method: "DELETE" }),
  exportDetailsInCsv: (fqn: string, params: { recursive?: boolean } = {}) =>
    request<string | TableCsvExportResponse | undefined>(
      withQuery(`${tableNamePath(fqn)}/exportAsync`, {
        recursive: params.recursive ?? true,
      })
    ),
  getByFqn: (
    fqn: string,
    params: {
      fields?: string;
      include?: "all" | "deleted" | "non-deleted";
      includeRelations?: string;
      signal?: AbortSignal;
    } = {}
  ) =>
    request<TableDetailEntity>(
      withQuery(tableNamePath(fqn), {
        fields: params.fields ?? TABLE_DETAIL_FIELDS,
        include: params.include ?? "all",
        includeRelations: params.includeRelations ?? "owners:non-deleted,experts:non-deleted",
      }),
      { signal: params.signal }
    ),
  getColumnByName: (
    columnFqn: string,
    params: {
      entityType?: string;
      fields?: string;
      signal?: AbortSignal;
    } = {}
  ) =>
    request<TableColumn>(
      withQuery(columnNamePath(columnFqn), {
        entityType: params.entityType ?? "table",
        fields: params.fields,
      }),
      { signal: params.signal }
    ),
  getColumnProfile: (columnFqn: string, signal?: AbortSignal) =>
    request<TableColumnProfileResponse>(`${API_PREFIX}/tables/${encode(columnFqn)}/columnProfile`, {
      signal,
    }),
  getProfilerConfig: (id: string, signal?: AbortSignal) =>
    request<TableProfilerConfig>(`${tableIdPath(id)}/tableProfilerConfig`, {
      signal,
    }),
  getProfileLatest: (fqn: string, signal?: AbortSignal) =>
    request<TableProfileResponse>(`${tableNamePath(fqn)}/tableProfile/latest`, {
      signal,
    }),
  getSampleData: (id: string, params: TableSampleDataParams = {}) =>
    request<TableSampleDataResponse>(
      withQuery(`${tableIdPath(id)}/sampleData`, {
        rowLimit: params.rowLimit ?? 100,
      }),
      { signal: params.signal }
    ),
  getTableProfile: (fqn: string, signal?: AbortSignal) =>
    request<TableProfileResponse>(`${tableNamePath(fqn)}/tableProfile`, {
      signal,
    }),
  getSystemProfile: (fqn: string, signal?: AbortSignal) =>
    request<TableProfileResponse>(`${tableNamePath(fqn)}/systemProfile`, {
      signal,
    }),
  listQueries: async (params: TableQuerySearchParams) => {
    const tableFilter = buildTableQueryFilter(params.tableId, params.tableFqn);
    const response = await explore.search<TableQueryEntity & { name: string }>(
      {
        deleted: params.deleted ?? false,
        from: params.from ?? 0,
        index: QUERY_SEARCH_INDEX,
        query: params.query ?? "*",
        queryFilter: mergeQueryFilter(
          tableFilter,
          params.queryFilter as Record<string, unknown> | undefined
        ) as never,
        size: params.limit ?? 20,
        sortField: params.sortField ?? "queryDate",
        sortOrder: params.sortOrder ?? "desc",
        trackTotalHits: params.trackTotalHits ?? true,
      },
      { signal: params.signal }
    );

    return {
      data: response.hits.hits.map((hit) => ({
        ...hit._source,
        name:
          hit._source.name || hit._source.displayName || hit._source.fullyQualifiedName || "query",
      })),
      page: Math.floor((params.from ?? 0) / (params.limit ?? 20)) + 1,
      page_size: params.limit ?? 20,
      total: response.hits.total.value,
    };
  },
  listColumnsPaged: async (params: {
    fields?: string;
    include?: "all" | "deleted" | "non-deleted";
    limit?: number;
    sortBy?: string;
    sortOrder?: "asc" | "desc";
    offset?: number;
    signal?: AbortSignal;
    tableFqn?: string;
    tableId?: string;
  }) => {
    const response = await request<TableColumnsResponse | TableColumn[]>(
      // 后端裸数组兼容
      withQuery(
        params.tableId
          ? `${tableIdPath(params.tableId)}/columns`
          : `${tableNamePath(params.tableFqn || "")}/columns`,
        {
          fields: params.fields,
          include: params.include ?? "all",
          limit: params.limit,
          offset: params.offset,
          sortBy: params.sortBy,
          sortOrder: params.sortOrder,
        }
      ),
      { signal: params.signal }
    );
    // 后端列端点为裸数组形态（OM 老契约），Alon 前端期望 {data,paging}——兼容双形态
    const columns = Array.isArray(response) ? response : (response.data ?? []);
    return {
      data: columns,
      page: Math.floor((params.offset ?? 0) / (params.limit ?? 10)) + 1,
      page_size: params.limit ?? 10,
      total: (Array.isArray(response) ? undefined : response.paging?.total) ?? columns.length,
    };
  },
  patchById: (id: string, payload: unknown) =>
    request<TableDetailEntity>(tableIdPath(id), patchInit(payload)),
  patchColumn: (columnFqn: string, payload: Record<string, unknown>) =>
    request<Record<string, unknown>>(
      withQuery(columnNamePath(columnFqn), { entityType: "table" }),
      {
        ...putInit(payload),
        headers: {
          "Content-Type": "application/json",
        },
      }
    ),
  removeFollower: (id: string, userId: string) =>
    request<{ changeDescription?: { fieldsDeleted?: Array<{ oldValue?: unknown }> } }>(
      `${tableIdPath(id)}/followers/${encode(userId)}`,
      { method: "DELETE" }
    ),
  restore: (id: string) =>
    request<TableDetailEntity>(`${API_PREFIX}/tables/restore`, {
      body: JSON.stringify({ id }),
      method: "PUT",
    }),
  searchColumns: (params: {
    fields?: string;
    deleted?: boolean;
    from?: number;
    limit?: number;
    offset?: number;
    q?: string;
    query?: string;
    queryFilter?: Record<string, unknown>;
    signal?: AbortSignal;
    include?: "all" | "deleted" | "non-deleted";
    sortBy?: string;
    sortOrder?: "asc" | "desc";
    tableFqn?: string;
    tableId?: string;
    trackTotalHits?: boolean;
  }) =>
    request<TableColumnsResponse>(
      withQuery(
        params.tableId
          ? `${tableIdPath(params.tableId)}/columns/search`
          : `${tableNamePath(params.tableFqn || "")}/columns/search`,
        {
          fields: params.fields,
          include: params.include ?? "all",
          offset: params.offset ?? params.from ?? 0,
          limit: params.limit ?? 10,
          q: params.q ?? params.query ?? "*",
          sortBy: params.sortBy,
          sortOrder: params.sortOrder,
        }
      ),
      { signal: params.signal }
    ).then((response) => ({
      data: response.data,
      page: Math.floor((params.offset ?? params.from ?? 0) / (params.limit ?? 10)) + 1,
      page_size: params.limit ?? 10,
      total: response.paging?.total ?? response.data.length,
    })),
  searchQueries: async (params: TableQuerySearchParams) => {
    return table.listQueries(params);
  },
  updateVote: (id: string, payload: TableVotePayload) =>
    request<TableDetailEntity>(`${tableIdPath(id)}/vote`, putInit(payload)),
  updateProfilerConfig: (id: string, data: Record<string, unknown>) =>
    request<TableProfilerConfig>(`${tableIdPath(id)}/tableProfilerConfig`, {
      body: JSON.stringify(data),
      method: "PUT",
    }),
};
