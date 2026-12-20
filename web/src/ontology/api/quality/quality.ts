/**
 * 质量定义与洞察 API
 */

import { apiClient } from "@/framework/api/client";
import { type ApiResponse, unwrap } from "@/framework/api/types";
import type { OmListResponse } from "@/ontology/types";

/** 测试套件 */
export interface TestSuite {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
}

/** 测试用例（定义态） */
export interface TestCase {
  id: string;
  name: string;
  fullyQualifiedName: string;
  entityLink?: string;
  testSuite?: { fullyQualifiedName?: string };
  parameterValues?: Record<string, unknown>;
  displayName?: string;
}

export async function listTestSuites(limit = 200): Promise<TestSuite[]> {
  const response = await apiClient.get<OmListResponse<TestSuite>, OmListResponse<TestSuite>>(
    "/ontology/api/v1/testSuites",
    {
      params: { limit },
    }
  );
  return response.data ?? [];
}

export async function listTestCases(limit = 500): Promise<TestCase[]> {
  const response = await apiClient.get<OmListResponse<TestCase>, OmListResponse<TestCase>>(
    "/ontology/api/v1/testCases",
    {
      params: { limit },
    }
  );
  return response.data ?? [];
}

export function createTestSuite(body: { name: string; description?: string }) {
  return apiClient.post("/ontology/api/v1/testSuites", body);
}

export function createTestCase(body: {
  name: string;
  testSuite: string;
  entityLink?: string;
  parameterValues?: Record<string, unknown>;
}) {
  return apiClient.post("/ontology/api/v1/testCases", body);
}

/** 用例执行结果（内置轻量执行器：postgres 直连跑 validator） */
export interface TestCaseExecutionResult {
  id?: string;
  testCaseFQN?: string;
  timestamp?: string;
  testCaseStatus?: string;
  testResultValue?: unknown;
  passedRows?: number;
  failedRows?: number;
  passedRowsPercentage?: number;
  failedRowsPercentage?: number;
  sampleData?: SampleData;
  incidentId?: string;
  executedBy?: string;
  testDefinition?: string;
  [key: string]: unknown;
}

/** 失败行样本（{columns, rows} 体） */
export interface SampleData {
  columns?: { name: string; [key: string]: unknown }[];
  rows?: unknown[][];
}

/** 执行用例（信封 payload 为结果对象；拦截器已解包一层，读 .data） */
export async function executeTestCase(id: string): Promise<TestCaseExecutionResult> {
  const response = await apiClient.post<
    ApiResponse<TestCaseExecutionResult>,
    ApiResponse<TestCaseExecutionResult>
  >(`/ontology/api/v1/testCases/${id}/execute`);
  return unwrap(response);
}

/** basic 套件（FQN={实体FQN}.testSuite，重复创建幂等返回既有） */
export function createBasicTestSuite(basicEntityReference: string) {
  return apiClient.post("/ontology/api/v1/testSuites/basic", { basicEntityReference });
}

/** logical 用例批量挂载 */
export function mountLogicalTestCases(testSuiteId: string, testCaseIds: string[]) {
  return apiClient.put("/ontology/api/v1/testCases/logicalTestCases/bulk", {
    testSuiteId,
    testCaseIds,
  });
}

/** logical 用例摘除 */
export function removeLogicalTestCase(testSuiteId: string, caseId: string) {
  return apiClient.delete(`/ontology/api/v1/testCases/logicalTestCases/${testSuiteId}/${caseId}`);
}

/** 套件执行摘要（每用例最新结果读时聚合五计数） */
export interface ExecutionSummary {
  success: number;
  failed: number;
  aborted: number;
  queued: number;
  total: number;
}

export async function getExecutionSummary(testSuiteId: string): Promise<ExecutionSummary> {
  const response = await apiClient.get<
    ApiResponse<ExecutionSummary>,
    ApiResponse<ExecutionSummary>
  >("/ontology/api/v1/testSuites/executionSummary", { params: { testSuiteId } });
  return unwrap(response);
}

/** 失败行样本查看（仅最新结果为 Failed 的用例有存储） */
export async function getFailedRowsSample(testCaseId: string): Promise<SampleData> {
  const response = await apiClient.get<SampleData, SampleData>(
    `/ontology/api/v1/testCases/${testCaseId}/failedRowsSample`
  );
  return response as unknown as SampleData;
}

/** 测试用例最新结果（结果存储面；无结果返回 null） */
export interface LatestTestCaseResultResponse {
  result: {
    caseFqn?: string;
    status?: string;
    timestamp?: string;
    [key: string]: unknown;
  } | null;
}

export async function getLatestTestCaseResult(
  caseFqn: string
): Promise<LatestTestCaseResultResponse> {
  const response = await apiClient.get<
    ApiResponse<LatestTestCaseResultResponse>,
    ApiResponse<LatestTestCaseResultResponse>
  >(`/ontology/api/v1/testCases/name/${caseFqn}/testCaseResult/latest`);
  return unwrap(response);
}

/** 洞察概览 */
export interface InsightsOverview {
  totalAssets: number;
  assetsByType: { name: string; count: number }[];
  coverage: {
    withDescription: { count: number; ratio: number };
    withOwner: { count: number; ratio: number };
    withTags: { count: number; ratio: number };
  };
  glossaryTerms: number;
}

export async function getInsightsOverview(): Promise<InsightsOverview> {
  const response = await apiClient.get<InsightsOverview, InsightsOverview>(
    "/ontology/api/v1/insights/overview"
  );
  return response;
}
