import { request } from "../metadata-client";
import type {
  CreateDataContractRequest,
  DatabaseActivityParams,
  DatabaseCsvExportResponse,
  DatabaseDeleteParams,
  DatabaseDetailParams,
  DatabaseEntity,
  DatabaseFeedCountResponse,
  DatabaseFeedListResponse,
  DatabasePatchPayload,
  DatabaseSchemaAssetListParams,
  DatabaseSchemaAssetSearchParams,
  DatabaseSchemaCsvExportResponse,
  DatabaseSchemaDetailParams,
  DatabaseSchemaEntity,
  DatabaseSchemaListParams,
  DatabaseSchemaListResponse,
  DatabaseSchemaPatchPayload,
  DatabaseSchemaSearchParams,
  DatabaseSchemaSearchResponse,
  DataContractEntity,
  DataContractImportMode,
  DataContractValidationResult,
  JsonPatchOperation,
  OdcsParseResult,
  StoredProcedureListResponse,
  StoredProcedureSearchResponse,
  TableEntity,
  TableListResponse,
  TablePatchPayload,
  TableSearchResponse,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DATABASE_DETAIL_FIELDS = "owners,tags,domains,votes,extension,dataProducts,followers";
const DATABASE_SCHEMA_DETAIL_FIELDS =
  "owners,usageSummary,tags,domains,votes,extension,followers,dataProducts";

function appendDefinedParams(searchParams: URLSearchParams, params: Record<string, unknown>) {
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    searchParams.set(key, String(value));
  }
}

function withQuery(path: string, params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  appendDefinedParams(searchParams, params);
  const query = searchParams.toString();

  return query ? `${path}?${query}` : path;
}

function encodeFqn(fqn: string) {
  return encodeURIComponent(fqn);
}

function activityEntityLink(params: DatabaseActivityParams) {
  return `<#E::${params.entityType ?? "database"}::${params.entityFqn}>`;
}

function patchInit(
  body: DatabasePatchPayload | DatabaseSchemaPatchPayload | TablePatchPayload
): RequestInit {
  return {
    body: JSON.stringify(body),
    headers: {
      "Content-Type": "application/json-patch+json",
    },
    method: "PATCH",
  };
}

export const database = {
  addFollower: (id: string, userId: string) =>
    request<{
      changeDescription?: {
        fieldsAdded?: Array<{ newValue?: unknown }>;
      };
    }>(`${API_PREFIX}/databases/${encodeURIComponent(id)}/followers`, {
      body: JSON.stringify(userId),
      method: "PUT",
    }),
  addDatabaseSchemaFollower: (id: string, userId: string) =>
    request<{
      changeDescription?: {
        fieldsAdded?: Array<{ newValue?: unknown }>;
      };
    }>(`${API_PREFIX}/databaseSchemas/${encodeURIComponent(id)}/followers`, {
      body: JSON.stringify(userId),
      method: "PUT",
    }),
  createContract: (body: CreateDataContractRequest) =>
    request<DataContractEntity>(`${API_PREFIX}/dataContracts`, {
      body: JSON.stringify(body),
      method: "POST",
    }),
  createOrUpdateContractFromOdcsYaml: (
    yamlContent: string,
    params: {
      entityId: string;
      entityType: string;
      mode?: DataContractImportMode;
      objectName?: string;
      createTestCases?: boolean;
    }
  ) =>
    request<DataContractEntity>(
      withQuery(`${API_PREFIX}/dataContracts/odcs/yaml`, {
        entityId: params.entityId,
        entityType: params.entityType,
        mode: params.mode ?? "merge",
        objectName: params.objectName,
        createTestCases: params.createTestCases ?? true,
      }),
      {
        body: yamlContent,
        headers: {
          "Content-Type": "application/yaml",
        },
        method: "PUT",
      }
    ),
  deleteContractById: (contractId: string) =>
    request<void>(
      withQuery(`${API_PREFIX}/dataContracts/${encodeURIComponent(contractId)}`, {
        hardDelete: true,
        recursive: true,
      }),
      { method: "DELETE" }
    ),
  deleteDatabase: (id: string, params: DatabaseDeleteParams = {}) =>
    request<void>(
      withQuery(`${API_PREFIX}/databases/${encodeURIComponent(id)}`, {
        hardDelete: params.hardDelete ?? false,
        recursive: params.recursive ?? true,
      }),
      { method: "DELETE" }
    ),
  deleteDatabaseSchema: (id: string, params: DatabaseDeleteParams = {}) =>
    request<void>(
      withQuery(`${API_PREFIX}/databaseSchemas/${encodeURIComponent(id)}`, {
        hardDelete: params.hardDelete ?? false,
        recursive: params.recursive ?? true,
      }),
      { method: "DELETE" }
    ),
  exportDatabaseDetailsInCsv: (fqn: string, params: { recursive?: boolean } = {}) =>
    request<string | DatabaseCsvExportResponse | undefined>(
      withQuery(`${API_PREFIX}/databases/name/${encodeFqn(fqn)}/exportAsync`, {
        recursive: params.recursive ?? true,
      })
    ),
  exportDatabaseSchemaDetailsInCsv: (fqn: string, params: { recursive?: boolean } = {}) =>
    request<string | DatabaseSchemaCsvExportResponse | undefined>(
      withQuery(`${API_PREFIX}/databaseSchemas/name/${encodeFqn(fqn)}/exportAsync`, {
        recursive: params.recursive ?? true,
      })
    ),
  getActivityCount: (params: DatabaseActivityParams) =>
    request<DatabaseFeedCountResponse>(
      withQuery(`${API_PREFIX}/feed/count`, {
        entityLink: activityEntityLink(params),
        taskStatus: params.taskStatus,
        type: params.type,
      }),
      { signal: params.signal }
    ),
  listContractsByEntity: (
    entityFqn: string,
    params: { limit?: number; offset?: number; signal?: AbortSignal } = {}
  ) =>
    request<{ data: DataContractEntity[]; paging?: Record<string, unknown> }>(
      withQuery(`${API_PREFIX}/dataContracts/entity`, {
        entityFQN: entityFqn,
        limit: params.limit,
        offset: params.offset,
      }),
      { signal: params.signal }
    ).then((res) => res?.data ?? []),
  importContractFromOdcsYaml: (
    yamlContent: string,
    params: {
      entityId: string;
      entityType: string;
      objectName?: string;
      createTestCases?: boolean;
    }
  ) =>
    request<DataContractEntity>(
      withQuery(`${API_PREFIX}/dataContracts/odcs/yaml`, {
        entityId: params.entityId,
        entityType: params.entityType,
        objectName: params.objectName,
        createTestCases: params.createTestCases ?? true,
      }),
      {
        body: yamlContent,
        headers: {
          "Content-Type": "application/yaml",
        },
        method: "POST",
      }
    ),
  exportContractToOdcsYaml: (contractId: string, fields?: string) =>
    request<string>(
      withQuery(`${API_PREFIX}/dataContracts/${encodeURIComponent(contractId)}/odcs/yaml`, {
        fields,
      }),
      {
        headers: {
          Accept: "application/yaml",
        },
      }
    ),
  getDatabaseByFqn: (fqn: string, params: DatabaseDetailParams = {}) =>
    request<DatabaseEntity>(
      withQuery(`${API_PREFIX}/databases/name/${encodeFqn(fqn)}`, {
        fields: params.fields ?? DATABASE_DETAIL_FIELDS,
        include: params.include ?? "all",
        includeRelations: params.includeRelations ?? "owners:non-deleted,experts:non-deleted",
      }),
      { signal: params.signal }
    ),
  getDatabaseSchemaByFqn: (fqn: string, params: DatabaseSchemaDetailParams = {}) =>
    request<DatabaseSchemaEntity>(
      withQuery(`${API_PREFIX}/databaseSchemas/name/${encodeFqn(fqn)}`, {
        fields: params.fields ?? DATABASE_SCHEMA_DETAIL_FIELDS,
        include: params.include ?? "all",
        includeRelations: params.includeRelations ?? "owners:non-deleted,experts:non-deleted",
      }),
      { signal: params.signal }
    ),
  getDatabaseProfilerConfig: (databaseId: string, signal?: AbortSignal) =>
    request<DatabaseEntity>(
      `${API_PREFIX}/databases/${encodeURIComponent(databaseId)}/databaseProfilerConfig`,
      { signal }
    ).then((response) => response.databaseProfilerConfig ?? {}),
  getDatabaseSchemaProfilerConfig: (databaseSchemaId: string, signal?: AbortSignal) =>
    request<DatabaseSchemaEntity>(
      `${API_PREFIX}/databaseSchemas/${encodeURIComponent(databaseSchemaId)}/databaseSchemaProfilerConfig`,
      { signal }
    ).then((response) => response.databaseSchemaProfilerConfig ?? {}),
  importDatabaseSchemaInCsv: (fqn: string, data: string, params: { dryRun?: boolean } = {}) =>
    request<unknown>(
      withQuery(`${API_PREFIX}/databaseSchemas/name/${encodeFqn(fqn)}/import`, {
        dryRun: params.dryRun ?? true,
      }),
      {
        body: data,
        headers: {
          "Content-Type": "text/plain",
        },
        method: "PUT",
      }
    ),
  parseOdcsYaml: (yamlContent: string) =>
    request<OdcsParseResult>(`${API_PREFIX}/dataContracts/odcs/parse/yaml`, {
      body: yamlContent,
      headers: {
        "Content-Type": "application/yaml",
      },
      method: "POST",
    }),
  updateContract: (contractId: string, body: JsonPatchOperation[]) =>
    request<DataContractEntity>(`${API_PREFIX}/dataContracts/${encodeURIComponent(contractId)}`, {
      body: JSON.stringify(body),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  validateContractByEntityId: (entityId: string, entityType: string) =>
    request<void>(
      withQuery(`${API_PREFIX}/dataContracts/entity/validate`, {
        entityId,
        entityType,
      }),
      { method: "POST" }
    ),
  validateContractById: (contractId: string) =>
    request<void>(`${API_PREFIX}/dataContracts/${encodeURIComponent(contractId)}/validate`, {
      method: "POST",
    }),
  validateContractYaml: (yamlContent: string) =>
    request<DataContractValidationResult>(`${API_PREFIX}/dataContracts/validate/yaml`, {
      body: yamlContent,
      headers: {
        "Content-Type": "application/yaml",
      },
      method: "POST",
    }),
  validateOdcsYaml: (
    yamlContent: string,
    params: {
      entityId: string;
      entityType: string;
      objectName?: string;
    }
  ) =>
    request<DataContractValidationResult>(
      withQuery(`${API_PREFIX}/dataContracts/odcs/validate/yaml`, {
        entityId: params.entityId,
        entityType: params.entityType,
        objectName: params.objectName,
      }),
      {
        body: yamlContent,
        headers: {
          "Content-Type": "application/yaml",
        },
        method: "POST",
      }
    ),
  listActivities: (params: DatabaseActivityParams) =>
    request<DatabaseFeedListResponse>(
      withQuery(`${API_PREFIX}/feed`, {
        after: params.after,
        entityLink: activityEntityLink(params),
        limit: params.limit ?? 20,
        taskStatus: params.taskStatus,
        type: params.type,
      }),
      { signal: params.signal }
    ),
  listDatabaseSchemas: (params: DatabaseSchemaListParams) =>
    request<DatabaseSchemaListResponse>(
      withQuery(`${API_PREFIX}/databaseSchemas`, {
        after: params.after,
        before: params.before,
        database: params.database,
        fields: params.fields,
        include: params.include ?? "non-deleted",
        limit: params.limit,
      }),
      { signal: params.signal }
    ),
  listStoredProcedures: (params: DatabaseSchemaAssetListParams) =>
    request<StoredProcedureListResponse>(
      withQuery(`${API_PREFIX}/storedProcedures`, {
        after: params.after,
        before: params.before,
        databaseSchema: params.databaseSchema,
        fields: params.fields,
        include: params.include ?? "non-deleted",
        limit: params.limit,
      }),
      { signal: params.signal }
    ),
  listTables: (params: DatabaseSchemaAssetListParams) =>
    request<TableListResponse>(
      withQuery(`${API_PREFIX}/tables`, {
        after: params.after,
        before: params.before,
        databaseSchema: params.databaseSchema,
        fields: params.fields,
        include: params.include ?? "non-deleted",
        limit: params.limit,
      }),
      { signal: params.signal }
    ),
  patchDatabase: (id: string, payload: DatabasePatchPayload) =>
    request<DatabaseEntity>(
      `${API_PREFIX}/databases/${encodeURIComponent(id)}`,
      patchInit(payload)
    ),
  patchDatabaseSchema: (id: string, payload: DatabaseSchemaPatchPayload) =>
    request<DatabaseSchemaEntity>(
      `${API_PREFIX}/databaseSchemas/${encodeURIComponent(id)}`,
      patchInit(payload)
    ),
  patchTable: (id: string, payload: TablePatchPayload) =>
    request<TableEntity>(`${API_PREFIX}/tables/${encodeURIComponent(id)}`, patchInit(payload)),
  removeFollower: (id: string, userId: string) =>
    request<{
      changeDescription?: {
        fieldsDeleted?: Array<{ oldValue?: unknown }>;
      };
    }>(
      `${API_PREFIX}/databases/${encodeURIComponent(id)}/followers/${encodeURIComponent(userId)}`,
      { method: "DELETE" }
    ),
  removeDatabaseSchemaFollower: (id: string, userId: string) =>
    request<{
      changeDescription?: {
        fieldsDeleted?: Array<{ oldValue?: unknown }>;
      };
    }>(
      `${API_PREFIX}/databaseSchemas/${encodeURIComponent(id)}/followers/${encodeURIComponent(userId)}`,
      { method: "DELETE" }
    ),
  restoreDatabase: (id: string) =>
    request<DatabaseEntity>(`${API_PREFIX}/databases/restore`, {
      body: JSON.stringify({ id }),
      method: "PUT",
    }),
  restoreDatabaseSchema: (id: string) =>
    request<DatabaseSchemaEntity>(`${API_PREFIX}/databaseSchemas/restore`, {
      body: JSON.stringify({ id }),
      method: "PUT",
    }),
  searchDatabaseSchemas: (params: DatabaseSchemaSearchParams) =>
    request<DatabaseSchemaSearchResponse>(
      withQuery(`${API_PREFIX}/search/query`, {
        deleted: params.deleted ?? false,
        from: params.from ?? 0,
        index: "database_schema_search_index",
        q: params.query ?? "*",
        query_filter: params.queryFilter ? JSON.stringify(params.queryFilter) : undefined,
        size: params.limit,
        track_total_hits: params.trackTotalHits,
      }),
      { signal: params.signal }
    ),
  searchDatabaseSchemaAssets: <
    TResponse extends TableSearchResponse | StoredProcedureSearchResponse,
  >(
    params: DatabaseSchemaAssetSearchParams
  ) =>
    request<TResponse>(
      withQuery(`${API_PREFIX}/search/query`, {
        deleted: params.deleted ?? false,
        from: params.from ?? 0,
        index: params.index,
        q: params.query ?? "*",
        query_filter: params.queryFilter ? JSON.stringify(params.queryFilter) : undefined,
        size: params.limit,
        track_total_hits: params.trackTotalHits,
      }),
      { signal: params.signal }
    ),
  searchStoredProcedures: (params: Omit<DatabaseSchemaAssetSearchParams, "index">) =>
    database.searchDatabaseSchemaAssets<StoredProcedureSearchResponse>({
      ...params,
      index: "stored_procedure_search_index",
    }),
  searchTables: (params: Omit<DatabaseSchemaAssetSearchParams, "index">) =>
    database.searchDatabaseSchemaAssets<TableSearchResponse>({
      ...params,
      index: "table_search_index",
    }),
  updateDatabaseProfilerConfig: (databaseId: string, data: Record<string, unknown>) =>
    request<DatabaseEntity>(
      `${API_PREFIX}/databases/${encodeURIComponent(databaseId)}/databaseProfilerConfig`,
      {
        body: JSON.stringify(data),
        method: "PUT",
      }
    ).then((response) => response.databaseProfilerConfig ?? {}),
  updateDatabaseSchemaProfilerConfig: (databaseSchemaId: string, data: Record<string, unknown>) =>
    request<DatabaseSchemaEntity>(
      `${API_PREFIX}/databaseSchemas/${encodeURIComponent(databaseSchemaId)}/databaseSchemaProfilerConfig`,
      {
        body: JSON.stringify(data),
        method: "PUT",
      }
    ).then((response) => response.databaseSchemaProfilerConfig ?? {}),
  updateVote: (id: string, payload: { updatedVoteType: "unVoted" | "votedDown" | "votedUp" }) =>
    request<DatabaseEntity>(`${API_PREFIX}/databases/${encodeURIComponent(id)}/vote`, {
      body: JSON.stringify(payload),
      method: "PUT",
    }),
  updateDatabaseSchemaVote: (
    id: string,
    payload: { updatedVoteType: "unVoted" | "votedDown" | "votedUp" }
  ) =>
    request<DatabaseSchemaEntity>(`${API_PREFIX}/databaseSchemas/${encodeURIComponent(id)}/vote`, {
      body: JSON.stringify(payload),
      method: "PUT",
    }),
};
