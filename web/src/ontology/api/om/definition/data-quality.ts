import { request } from "../metadata-client";
import type {
  BulkAddLogicalTestCasesPayload,
  BulkAddLogicalTestCasesRequest,
  CreateTestCase,
  CreateTestSuite,
  DataQualityListResult,
  DataQualityReportResponse,
  MetadataAsset,
  PagingListResponse,
  TestCase,
  TestCaseSearchParams,
  TestSuite,
  TestSuiteSearchParams,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const TEST_CASE_URL = `${API_PREFIX}/dataQuality/testCases`;
const TEST_SUITE_URL = `${API_PREFIX}/dataQuality/testSuites`;

function encode(value: string) {
  return encodeURIComponent(value);
}

function appendListParams(searchParams: URLSearchParams, params: Record<string, unknown>) {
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
}

function fieldsValue(fields?: string[]) {
  return fields?.filter(Boolean).join(",");
}

function buildSearchQuery(params: Record<string, unknown> = {}) {
  const searchParams = new URLSearchParams();
  appendListParams(searchParams, params);
  return searchParams.toString();
}

function toListResult<T>(
  response: PagingListResponse<T>,
  page: number,
  size: number
): DataQualityListResult<T> {
  return {
    items: response.data,
    page,
    size,
    total: response.paging.total,
  };
}

export const dataQuality = {
  addTestCasesToLogicalSuiteBulk: (
    testSuiteId: string,
    payload: BulkAddLogicalTestCasesPayload
  ) => {
    const requestPayload: BulkAddLogicalTestCasesRequest = {
      mode: payload.selectAll ? "ALL" : "IDS",
      selection: payload.selectAll
        ? { filter: { excludeIds: payload.excludeIds ?? [], ...payload.filter } }
        : { ids: payload.includeIds ?? [] },
      testSuiteId,
    };

    return request<TestSuite>(`${TEST_CASE_URL}/logicalTestCases/bulk`, {
      body: JSON.stringify(requestPayload),
      method: "PUT",
    });
  },
  createPackageSuite: (payload: CreateTestSuite) =>
    request<TestSuite>(TEST_SUITE_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  createTestCase: (payload: CreateTestCase) =>
    request<TestCase>(TEST_CASE_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteTestCaseByFqn: (fullyQualifiedName: string) =>
    request<TestCase | undefined>(
      `${TEST_CASE_URL}/name/${encode(fullyQualifiedName)}?hardDelete=true&recursive=true`,
      { method: "DELETE" }
    ),
  fetchDataQualityReport: (params: {
    aggregationQuery: string;
    domain?: string;
    index: string;
    q?: string;
  }) =>
    request<DataQualityReportResponse>(
      `${TEST_SUITE_URL}/dataQualityReport?${buildSearchQuery(params)}`
    ),
  getTableByFqn: (fqn: string) =>
    request<MetadataAsset>(
      `${API_PREFIX}/tables/name/${encode(fqn)}?fields=columns,testSuite,owners,tags&include=all`
    ),
  listTables: async ({
    page = 1,
    size = 20,
    signal,
  }: {
    page?: number;
    signal?: AbortSignal;
    size?: number;
  } = {}): Promise<DataQualityListResult<MetadataAsset>> => {
    const response = await request<PagingListResponse<MetadataAsset>>(
      `${API_PREFIX}/tables?${buildSearchQuery({
        fields: "columns,testSuite,owners,tags",
        limit: size,
        offset: (page - 1) * size,
      })}`,
      { signal }
    );

    return toListResult(response, page, size);
  },
  listTestCases: async ({
    page = 1,
    size = DEFAULT_PAGE_SIZE,
    signal,
    ...params
  }: TestCaseSearchParams & {
    page?: number;
    signal?: AbortSignal;
    size?: number;
  }): Promise<DataQualityListResult<TestCase>> => {
    const response = await request<PagingListResponse<TestCase>>(
      `${TEST_CASE_URL}/search/list?${buildSearchQuery({
        ...params,
        fields: fieldsValue(params.fields),
        limit: size,
        offset: (page - 1) * size,
      })}`,
      { signal }
    );

    return toListResult(response, page, size);
  },
  listTestSuites: async ({
    page = 1,
    size = DEFAULT_PAGE_SIZE,
    signal,
    ...params
  }: TestSuiteSearchParams & {
    page?: number;
    signal?: AbortSignal;
    size?: number;
  }): Promise<DataQualityListResult<TestSuite>> => {
    const response = await request<PagingListResponse<TestSuite>>(
      `${TEST_SUITE_URL}/search/list?${buildSearchQuery({
        ...params,
        fields: fieldsValue(params.fields),
        limit: size,
        offset: (page - 1) * size,
      })}`,
      { signal }
    );

    return toListResult(response, page, size);
  },
  removeTestCaseFromLogicalSuite: (testSuiteId: string, testCaseId: string) =>
    request<TestCase | undefined>(
      `${TEST_CASE_URL}/logicalTestCases/${encode(testSuiteId)}/${encode(testCaseId)}`,
      { method: "DELETE" }
    ),
};
