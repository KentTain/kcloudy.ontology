import type { EntityReference, SearchHit } from "./explore";
import type { JsonPatchOperation } from "./user";

export type TestCaseResolutionStatusType = "New" | "Ack" | "Assigned" | "Resolved";

export type IncidentSeverity = "Severity1" | "Severity2" | "Severity3" | "Severity4" | "Severity5";

export type TestCaseFailureReasonType =
  | "Duplicates"
  | "FalsePositive"
  | "MissingData"
  | "Other"
  | "OutOfBounds";

export type IncidentInclude = "all" | "deleted" | "non-deleted";

export interface IncidentStatusDetails {
  assignee?: EntityReference;
  resolvedBy?: EntityReference;
  testCaseFailureComment?: string;
  testCaseFailureReason?: TestCaseFailureReasonType;
}

export interface IncidentMetricObject {
  name?: string;
  value?: number;
  [key: string]: unknown;
}

export interface TestCaseResolutionStatus {
  id?: string;
  metrics?: Array<unknown[] | boolean | number | null | IncidentMetricObject | string>;
  severity?: IncidentSeverity;
  stateId?: string;
  testCaseReference?: EntityReference;
  testCaseResolutionStatusDetails?: IncidentStatusDetails;
  testCaseResolutionStatusType: TestCaseResolutionStatusType;
  timestamp?: number;
  updatedAt?: number;
  updatedBy?: EntityReference;
}

export interface CreateTestCaseResolutionStatus {
  severity?: IncidentSeverity;
  testCaseReference: string;
  testCaseResolutionStatusDetails?: IncidentStatusDetails;
  testCaseResolutionStatusType: TestCaseResolutionStatusType;
}

export interface IncidentListParams {
  assignee?: string;
  dateField?: "timestamp" | "updatedAt";
  endTs?: number;
  include?: IncidentInclude;
  latest?: boolean;
  originEntityFQN?: string;
  page?: number;
  signal?: AbortSignal;
  size?: number;
  sortField?: string;
  sortType?: "asc" | "desc";
  startTs?: number;
  testCaseFQN?: string;
  testCaseResolutionStatusType?: TestCaseResolutionStatusType;
}

export interface IncidentPaging {
  after?: string;
  before?: string;
  limit?: number;
  offset?: number;
  total: number;
}

export interface IncidentListResponse {
  data: TestCaseResolutionStatus[];
  paging: IncidentPaging;
}

export interface IncidentListResult {
  items: TestCaseResolutionStatus[];
  page: number;
  size: number;
  total: number;
}

export interface TestCaseSearchSource {
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
}

export interface IncidentOption {
  displayName?: string;
  label: string;
  value: string;
}

export type IncidentPatchOperation = JsonPatchOperation;
export type TestCaseSearchHit = SearchHit<TestCaseSearchSource>;
