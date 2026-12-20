import { request } from "../metadata-client";
import type {
  CreateTestCaseResolutionStatus,
  IncidentListParams,
  IncidentListResponse,
  IncidentListResult,
  IncidentOption,
  IncidentPatchOperation,
  SearchResponse,
  TestCaseResolutionStatus,
  TestCaseSearchSource,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const INCIDENT_STATUS_URL = `${API_PREFIX}/dataQuality/testCases/testCaseIncidentStatus`;

function buildPagingQuery({
  page = 1,
  size = DEFAULT_PAGE_SIZE,
}: Pick<IncidentListParams, "page" | "size">): string {
  const searchParams = new URLSearchParams();
  searchParams.set("limit", String(size));
  searchParams.set("offset", String((page - 1) * size));

  return searchParams.toString();
}

function buildIncidentQuery(params: IncidentListParams): string {
  const page = params.page ?? 1;
  const size = params.size ?? DEFAULT_PAGE_SIZE;
  const searchParams = new URLSearchParams();

  searchParams.set("limit", String(size));
  searchParams.set("offset", String((page - 1) * size));
  searchParams.set("latest", String(params.latest ?? true));
  searchParams.set("include", params.include ?? "non-deleted");

  if (params.testCaseResolutionStatusType) {
    searchParams.set("testCaseResolutionStatusType", params.testCaseResolutionStatusType);
  }
  if (params.assignee) {
    searchParams.set("assignee", params.assignee);
  }
  if (params.testCaseFQN) {
    searchParams.set("testCaseFQN", params.testCaseFQN);
  }
  if (params.startTs) {
    searchParams.set("startTs", String(params.startTs));
  }
  if (params.endTs) {
    searchParams.set("endTs", String(params.endTs));
  }
  if (params.dateField) {
    searchParams.set("dateField", params.dateField);
  }
  if (params.originEntityFQN) {
    searchParams.set("originEntityFQN", params.originEntityFQN);
  }
  if (params.sortField) {
    searchParams.set("sortField", params.sortField);
  }
  if (params.sortType) {
    searchParams.set("sortType", params.sortType);
  }

  return searchParams.toString();
}

function buildSearchQuery(query: string, size: number): string {
  const searchParams = new URLSearchParams();
  searchParams.set("q", query || "*");
  searchParams.set("index", "testCase");
  searchParams.set("from", "0");
  searchParams.set("size", String(size));
  searchParams.set("deleted", "false");
  searchParams.set("fetch_source", "true");
  for (const field of ["name", "displayName", "fullyQualifiedName"]) {
    searchParams.append("include_source_fields", field);
  }

  return searchParams.toString();
}

function getEntityLabel(source: TestCaseSearchSource) {
  return source.displayName || source.name || source.fullyQualifiedName || "--";
}

export const incidentManager = {
  getTestCaseIncidentStatusesByStateId: (
    stateId: string,
    params: Pick<IncidentListParams, "page" | "size" | "signal"> = {}
  ) =>
    request<IncidentListResponse>(
      `${INCIDENT_STATUS_URL}/stateId/${encodeURIComponent(stateId)}?${buildPagingQuery(params)}`,
      { signal: params.signal }
    ),
  listTestCaseIncidentStatuses: async ({
    page = 1,
    signal,
    size = DEFAULT_PAGE_SIZE,
    ...params
  }: IncidentListParams): Promise<IncidentListResult> => {
    const response = await request<IncidentListResponse>(
      `${INCIDENT_STATUS_URL}/search/list?${buildIncidentQuery({
        ...params,
        page,
        size,
      })}`,
      { signal }
    );

    return {
      items: response.data,
      page,
      size,
      total: response.paging.total,
    };
  },
  patchTestCaseIncidentStatus: (id: string, patch: IncidentPatchOperation[]) =>
    request<TestCaseResolutionStatus>(`${INCIDENT_STATUS_URL}/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  postTestCaseIncidentStatus: (payload: CreateTestCaseResolutionStatus) =>
    request<TestCaseResolutionStatus>(INCIDENT_STATUS_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  searchTestCases: async (
    query = "*",
    { signal, size = 20 }: { signal?: AbortSignal; size?: number } = {}
  ): Promise<IncidentOption[]> => {
    const response = await request<SearchResponse<TestCaseSearchSource>>(
      `${API_PREFIX}/search/query?${buildSearchQuery(query, size)}`,
      { signal }
    );

    return response.hits.hits
      .map((hit) => hit._source)
      .filter((source) => Boolean(source.fullyQualifiedName))
      .map((source) => ({
        displayName: source.displayName,
        label: getEntityLabel(source),
        value: source.fullyQualifiedName ?? "",
      }));
  },
  updateIncidentSeverity: (
    incident: TestCaseResolutionStatus,
    severity?: TestCaseResolutionStatus["severity"]
  ) => {
    if (!incident.id) {
      return Promise.reject(new Error("问题缺少 id，无法更新严重程度"));
    }

    const patch: IncidentPatchOperation[] =
      severity === undefined || severity === null
        ? [{ op: "remove", path: "/severity" }]
        : [
            {
              op: incident.severity ? "replace" : "add",
              path: "/severity",
              value: severity,
            },
          ];

    return incidentManager.patchTestCaseIncidentStatus(incident.id, patch);
  },
};
