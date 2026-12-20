/**
 * 数据契约 API（C8：OM DataContractResource 形态，裸 body 契约）
 *
 * 列表端点返回 {data, paging}（读 .data）；单实体/校验体直用 body。
 */

import { apiClient } from "@/framework/api/client";

const BASE = "/ontology/api/v1";

export interface EntityReference {
  id?: string;
  type?: string;
  fullyQualifiedName?: string;
}

export interface DataContract {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  version?: number;
  deleted?: boolean;
  entity?: EntityReference;
  entityStatus?: string;
  /** ODCS schema 列数组（首期只读透传） */
  schema?: Array<Record<string, unknown>>;
  semantics?: Array<Record<string, unknown>>;
  sla?: Record<string, unknown>;
  qualityExpectations?: Array<Record<string, unknown>>;
  testSuite?: EntityReference;
  latestResult?: {
    timestamp?: number;
    status?: string;
    message?: string;
    resultId?: string;
  };
  [key: string]: unknown;
}

export interface ContractCreateBody {
  name: string;
  displayName?: string;
  description?: string;
  entity: EntityReference;
  testSuite?: EntityReference;
  sla?: Record<string, unknown>;
  schema?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

function unwrapList<T>(response: { data?: T[] } | undefined): T[] {
  return response?.data ?? [];
}

export function listContracts(limit = 20, offset = 0): Promise<DataContract[]> {
  return apiClient
    .get<{ data: DataContract[] }, { data: DataContract[] }>(`${BASE}/dataContracts`, {
      params: { limit, offset },
    })
    .then(unwrapList);
}

export function createContract(body: ContractCreateBody): Promise<DataContract> {
  return apiClient.post<DataContract, DataContract>(`${BASE}/dataContracts`, body);
}

export function getContractById(id: string): Promise<DataContract> {
  return apiClient.get<DataContract, DataContract>(`${BASE}/dataContracts/${id}`);
}

export function getContractByName(fqn: string): Promise<DataContract> {
  return apiClient.get<DataContract, DataContract>(
    `${BASE}/dataContracts/name/${encodeURIComponent(fqn)}`
  );
}

export function listContractsByEntity(
  entityFqn: string,
  limit = 10,
  offset = 0
): Promise<DataContract[]> {
  return apiClient
    .get<{ data: DataContract[] }, { data: DataContract[] }>(`${BASE}/dataContracts/entity`, {
      params: { entityFQN: entityFqn, limit, offset },
    })
    .then(unwrapList);
}

export function searchContracts(q: string, limit = 10, offset = 0): Promise<DataContract[]> {
  return apiClient
    .get<{ data: DataContract[] }, { data: DataContract[] }>(`${BASE}/dataContracts/search`, {
      params: { q, limit, offset },
    })
    .then(unwrapList);
}

/** 数据产品挂接契约（无契约 404，调用方按空态处理） */
export function getProductContract(productId: string): Promise<DataContract> {
  return apiClient.get<DataContract, DataContract>(
    `${BASE}/dataProducts/${productId}/dataContract`
  );
}

export interface ContractResultSummary {
  id?: string;
  dataContractFQN?: string;
  timestamp?: number;
  contractExecutionStatus?: string;
  result?: string;
  latestDataContractResult?: { complianceType?: string; percent?: number };
  latestResult?: { timestamp?: number; status?: string; message?: string };
  [key: string]: unknown;
}

export function getContractResults(id: string): Promise<ContractResultSummary[]> {
  return apiClient
    .get<{ data: ContractResultSummary[] }, { data: ContractResultSummary[] }>(
      `${BASE}/dataContracts/${id}/results`
    )
    .then(unwrapList);
}

export function putContractResult(
  id: string,
  body: { id?: string; contractExecutionStatus: string; timestamp?: number; result?: string }
): Promise<DataContract> {
  return apiClient.put<DataContract, DataContract>(`${BASE}/dataContracts/${id}/results`, body);
}

export interface ValidationResult {
  valid: boolean;
  errors: string[];
}

/** 草稿校验（entity 缺失/套件不存在/schema 列不匹配 → errors 逐项） */
export function validateContractDraft(
  body: Partial<ContractCreateBody>
): Promise<ValidationResult> {
  return apiClient.post<ValidationResult, ValidationResult>(
    `${BASE}/dataContracts/entity/validate`,
    body
  );
}

export function validateContract(id: string): Promise<ValidationResult> {
  return apiClient.post<ValidationResult, ValidationResult>(`${BASE}/dataContracts/${id}/validate`);
}
