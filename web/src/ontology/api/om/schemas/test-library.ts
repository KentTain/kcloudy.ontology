import type { EntityReference } from "./explore";

export type TestEntityType = "TABLE" | "COLUMN";

export type TestPlatform =
  | "dbt"
  | "Deequ"
  | "GreatExpectations"
  | "OpenMetadata"
  | "Other"
  | "Soda";

export type DataQualityDimension =
  | "Accuracy"
  | "Completeness"
  | "Consistency"
  | "Integrity"
  | "NoDimension"
  | "SQL"
  | "Uniqueness"
  | "Validity";

export type ProviderType = "system" | "user" | "automation";

export type TestDataType =
  | "ARRAY"
  | "BOOLEAN"
  | "DATE"
  | "DATETIME"
  | "DECIMAL"
  | "DOUBLE"
  | "FLOAT"
  | "INT"
  | "MAP"
  | "NUMBER"
  | "SET"
  | "STRING"
  | "TIME"
  | "TIMESTAMP";

export type DataType =
  | TestDataType
  | "BIGINT"
  | "BINARY"
  | "CHAR"
  | "JSON"
  | "NUMERIC"
  | "TEXT"
  | "VARCHAR"
  | "UUID"
  | "UNKNOWN"
  | (string & {});

export interface TestCaseParameterDefinition {
  dataType?: TestDataType;
  description?: string;
  displayName?: string;
  name?: string;
  optionValues?: unknown[];
  required?: boolean;
  validationRule?: {
    parameterField?: string;
    rule?: "EQUALS" | "GREATER_THAN_OR_EQUALS" | "LESS_THAN_OR_EQUALS" | "NOT_EQUALS";
  };
}

export interface TestDefinition {
  dataQualityDimension?: DataQualityDimension;
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: EntityReference[];
  enabled?: boolean;
  entityType?: TestEntityType;
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  name: string;
  owners?: EntityReference[];
  parameterDefinition?: TestCaseParameterDefinition[];
  provider?: ProviderType;
  sqlExpression?: string;
  supportedDataTypes?: DataType[];
  supportedServices?: string[];
  supportsDynamicAssertion?: boolean;
  supportsRowLevelPassedFailed?: boolean;
  // OM 契约可选：种子/外部定义可缺该字段，消费方须空值安全
  testPlatforms?: TestPlatform[];
  updatedAt?: number;
  updatedBy?: string;
  validatorClass?: string;
  version?: number;
}

export interface CreateTestDefinition {
  dataQualityDimension?: DataQualityDimension;
  description?: string;
  displayName?: string;
  entityType: TestEntityType;
  name: string;
  parameterDefinition?: TestCaseParameterDefinition[];
  sqlExpression?: string;
  supportedDataTypes?: DataType[];
  supportedServices?: string[];
  testPlatforms: TestPlatform[];
  validatorClass?: string;
}

export interface UpdateTestDefinition extends Partial<Omit<CreateTestDefinition, "name">> {
  enabled?: boolean;
  name?: string;
}

export interface TestDefinitionListParams {
  after?: string;
  before?: string;
  enabled?: boolean;
  entityType?: TestEntityType;
  page?: number;
  signal?: AbortSignal;
  size?: number;
  supportedDataType?: string;
  supportedService?: string;
  testPlatform?: TestPlatform;
}

export interface TestDefinitionListResult {
  items: TestDefinition[];
  page: number;
  paging?: TestDefinitionPaging;
  size: number;
  total: number;
}

export interface TestDefinitionDeleteOptions {
  hardDelete?: boolean;
  recursive?: boolean;
}

export interface TestDefinitionPaging {
  after?: string;
  before?: string;
  limit?: number;
  offset?: number;
  total: number;
}

export interface TestDefinitionListResponse {
  data: TestDefinition[];
  paging: TestDefinitionPaging;
}

export interface TestDefinitionPatchOperation {
  op: "add" | "remove" | "replace";
  path: string;
  value?: unknown;
}
