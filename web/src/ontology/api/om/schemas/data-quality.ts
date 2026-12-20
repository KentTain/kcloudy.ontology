import type { EntityReference, MetadataAsset, TagLabel } from "./explore";
import type { DataQualityDimension } from "./test-library";

export type TestCaseStatus = "Success" | "Failed" | "Aborted" | "success" | "failed" | "aborted";
export type TestLevel = "TABLE" | "COLUMN" | "COLUMN_DIMENSION";
export type TestSuiteType = "basic" | "logical";

export interface Paging {
  after?: string;
  before?: string;
  limit?: number;
  offset?: number;
  total: number;
}

export interface PagingListResponse<T> {
  data: T[];
  paging: Paging;
}

export interface DataQualityListResult<T> {
  items: T[];
  page: number;
  size: number;
  total: number;
}

export interface TestCaseParameterValue {
  name: string;
  value: string;
}

export interface TestCaseResult {
  result?: string;
  sampleData?: string;
  testCaseStatus?: TestCaseStatus;
  timestamp?: number;
}

export interface TestCase {
  dataQualityDimension?: DataQualityDimension;
  description?: string;
  displayName?: string;
  entityFQN?: string;
  entityLink?: string;
  fullyQualifiedName?: string;
  id?: string;
  incidentId?: string;
  name: string;
  owners?: EntityReference[];
  params?: TestCaseParameterValue[];
  tags?: TagLabel[];
  testCaseResult?: TestCaseResult;
  testDefinition?: EntityReference;
  testSuite?: EntityReference;
  testSuites?: EntityReference[];
  testType?: string;
  updatedAt?: number;
}

export interface TestSummary {
  aborted: number;
  failed: number;
  healthy: number;
  success: number;
  total: number;
  totalDQEntities: number;
  totalEntityCount: number;
  unhealthy: number;
}

export interface TestSuite {
  basic?: boolean;
  basicEntityReference?: EntityReference;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name: string;
  owners?: EntityReference[];
  summary?: Partial<TestSummary>;
  testSuiteType?: TestSuiteType;
  updatedAt?: number;
}

export interface DataQualityReportRow {
  document_count?: number | string;
  [key: string]: unknown;
}

export interface DataQualityReportResponse {
  data: DataQualityReportRow[];
}

export interface DataQualityDashboardFilters {
  certification?: string[];
  dataProductFqns?: string[];
  dataQualityDimension?: string;
  domainFqn?: string;
  endTs?: number;
  entityFQN?: string;
  entityType?: string;
  glossaryTerms?: string[];
  ownerFqn?: string;
  serviceName?: string;
  startTs?: number;
  tags?: string[];
  testCaseStatus?: string;
  testCaseType?: string;
  testPlatforms?: string[];
  tier?: string[];
}

export interface TestCaseSearchParams {
  columnName?: string;
  dataQualityDimension?: string;
  endTimestamp?: number;
  entityLink?: string;
  fields?: string[];
  include?: "all" | "deleted" | "non-deleted";
  includeAllTests?: boolean;
  limit?: number;
  offset?: number;
  q?: string;
  serviceName?: string;
  sortField?: string;
  sortType?: "asc" | "desc";
  startTimestamp?: number;
  tags?: string[];
  testCaseStatus?: string;
  testCaseType?: string;
  testPlatforms?: string[];
  testSuiteId?: string;
  tier?: string[];
}

export interface TestSuiteSearchParams {
  fields?: string[];
  includeEmptyTestSuites?: boolean;
  limit?: number;
  offset?: number;
  owner?: string;
  q?: string;
  sortField?: string;
  sortType?: "asc" | "desc";
  testSuiteType?: TestSuiteType;
}

export interface CreateTestCase {
  computePassedFailedRowCount?: boolean;
  description?: string;
  dimensionColumns?: string[];
  displayName?: string;
  entityLink: string;
  glossaryTerms?: TagLabel[];
  name: string;
  params?: TestCaseParameterValue[];
  tags?: TagLabel[];
  testDefinition: string;
  topDimensions?: number;
}

export interface CreateTestSuite {
  description?: string;
  name: string;
  owners?: Array<{ id: string; type: string }>;
}

export interface TestCaseSelectionFilter {
  columnName?: string;
  entityLink?: string;
  excludeIds?: string[];
  includeAllTests?: boolean;
  q?: string;
  testCaseStatus?: string;
  testCaseType?: string;
}

export interface BulkAddLogicalTestCasesPayload {
  excludeIds?: string[];
  filter?: TestCaseSelectionFilter;
  includeIds?: string[];
  selectAll: boolean;
}

export interface BulkAddLogicalTestCasesRequest {
  mode: "ALL" | "IDS";
  selection: { filter?: TestCaseSelectionFilter; ids?: string[] };
  testSuiteId: string;
}

export interface SearchOption {
  data?: MetadataAsset;
  label: string;
  value: string;
}

export const INITIAL_TEST_SUMMARY: TestSummary = {
  aborted: 0,
  failed: 0,
  healthy: 0,
  success: 0,
  total: 0,
  totalDQEntities: 0,
  totalEntityCount: 0,
  unhealthy: 0,
};
