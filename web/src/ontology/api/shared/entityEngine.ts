/**
 * 实体引擎通用 API（OM 兼容契约：/ontology/api/v1/{collection}）
 *
 * 通用详情模板页与版本对比页消费：按 name 读实体、读版本列表与单版本快照。
 */

import { apiClient } from "@/framework/api/client";
import type { OmEntityBase } from "@/ontology/types";

/** 通用实体详情（payload 顶层平铺，OM 序列化形态） */
export interface OmEntityDetail extends OmEntityBase {
  displayName?: string;
  description?: string;
  owner?: { id: string; type?: string; name?: string } | null;
  tags?: { tagFQN: string; labelType?: string }[];
  [key: string]: unknown;
}

/** 版本快照条目（核心列 + payload 平铺） */
export interface OmEntityVersion {
  entityId: string;
  name: string;
  fullyQualifiedName: string;
  version: number;
  [key: string]: unknown;
}

export async function getEntityByName(
  collection: string,
  fqn: string,
  fields?: string
): Promise<OmEntityDetail> {
  const response = await apiClient.get<OmEntityDetail, OmEntityDetail>(
    `/ontology/api/v1/${collection}/name/${fqn}`,
    {
      params: fields ? { fields } : undefined,
    }
  );
  return response;
}

/** 通用实体列表（OM list 契约；limit 上限内全量，前端过滤/分页） */
export async function listEntities(collection: string, limit = 200): Promise<OmEntityDetail[]> {
  const response = await apiClient.get<{ data: OmEntityDetail[] }, { data: OmEntityDetail[] }>(
    `/ontology/api/v1/${collection}`,
    {
      params: { limit },
    }
  );
  return response.data ?? [];
}

/** 实体列表过滤分页（OM list 契约含 paging；连接库树资产层消费） */
export interface EntityListFilterParams {
  /** 服务直连层：FQN 直接子级过滤（根服务 FQN） */
  service?: string;
  /** 子资产层：FQN 直接子级过滤（父资产 FQN） */
  parent?: string;
  limit?: number;
  include?: "non-deleted" | "deleted" | "all";
}

export interface EntityListPage {
  data: OmEntityDetail[];
  paging?: { after?: string; before?: string; total?: number };
}

/** 过滤实体列表（资产族 service/parent 直接子级过滤，CR-20261111-02） */
export async function listEntitiesFiltered(
  collection: string,
  params: EntityListFilterParams
): Promise<EntityListPage> {
  return await apiClient.get<EntityListPage, EntityListPage>(`/ontology/api/v1/${collection}`, {
    params: {
      limit: params.limit ?? 100,
      include: params.include ?? "non-deleted",
      service: params.service,
      parent: params.parent,
    },
  });
}

export async function listEntityVersions(
  collection: string,
  entityId: string
): Promise<OmEntityVersion[]> {
  const response = await apiClient.get<{ data: OmEntityVersion[] }, { data: OmEntityVersion[] }>(
    `/ontology/api/v1/${collection}/${entityId}/versions`
  );
  return response.data ?? [];
}

export async function getEntityVersion(
  collection: string,
  entityId: string,
  version: string
): Promise<OmEntityVersion> {
  const response = await apiClient.get<OmEntityVersion, OmEntityVersion>(
    `/ontology/api/v1/${collection}/${entityId}/versions/${version}`
  );
  return response;
}

/** JSON Patch 操作项（RFC 6902 子集：add/remove/replace） */
export interface JsonPatchOperation {
  op: "add" | "remove" | "replace";
  path: string;
  value?: unknown;
}

/** PATCH 实体（按 name 定位；payload 任意路径，版本随写递增） */
export async function patchEntityByName(
  collection: string,
  fqn: string,
  operations: JsonPatchOperation[]
): Promise<OmEntityDetail> {
  const response = await apiClient.patch<OmEntityDetail, OmEntityDetail>(
    `/ontology/api/v1/${collection}/name/${fqn}`,
    operations
  );
  return response;
}

/** PATCH 实体（按 id 定位，单次原子应用 ops 数组） */
export async function patchEntityById(
  collection: string,
  entityId: string,
  operations: JsonPatchOperation[]
): Promise<OmEntityDetail> {
  const response = await apiClient.patch<OmEntityDetail, OmEntityDetail>(
    `/ontology/api/v1/${collection}/${entityId}`,
    operations
  );
  return response;
}

/** CSV 导入逐行错误（400 响应体 errors） */
export interface CsvRowError {
  row: number;
  error: string;
}

/** CSV 导入报告（importAsync 同步等价执行返回） */
export interface CsvImportReport {
  dryRun: boolean;
  created: number;
  updated: number;
  errors: CsvRowError[];
}

/** 通用 CSV 导入（csv capability 实体；dryRun 仅预检不落库，400 带逐行错误） */
export async function importEntityCsv(
  collection: string,
  fqn: string,
  csv: string,
  dryRun: boolean
): Promise<CsvImportReport> {
  const response = await apiClient.put<CsvImportReport, CsvImportReport>(
    `/ontology/api/v1/${collection}/name/${fqn}/importAsync`,
    { csv, dryRun }
  );
  return response;
}

/** OM PUT upsert 语义：按 FQN 存在则整体更新，否则创建（术语绑定通道，C14 D1） */
export async function upsertEntity(
  collection: string,
  body: Record<string, unknown>
): Promise<OmEntityDetail> {
  return apiClient.put<OmEntityDetail, OmEntityDetail>(`/ontology/api/v1/${collection}`, body);
}

/** 通用实体创建（既有工厂路由 POST /{collection}；资产族 FQN 由后端按 parent 派生，C14 D5） */
export async function createEntity(
  collection: string,
  body: Record<string, unknown>
): Promise<OmEntityDetail> {
  return apiClient.post<OmEntityDetail, OmEntityDetail>(`/ontology/api/v1/${collection}`, body);
}
