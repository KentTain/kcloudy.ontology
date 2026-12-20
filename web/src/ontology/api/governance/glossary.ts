/**
 * glossary 治理域 API（OM 兼容契约）
 */

import { apiClient } from "@/framework/api/client";
import type { Glossary, GlossaryTerm, OmListResponse } from "@/ontology/types";

/** 术语表列表 */
export async function listGlossaries(limit = 100): Promise<Glossary[]> {
  const response = await apiClient.get<OmListResponse<Glossary>, OmListResponse<Glossary>>(
    "/ontology/api/v1/glossaries",
    {
      params: { limit },
    }
  );
  return response.data ?? [];
}

/** 术语列表（按术语表 FQN 前缀过滤在客户端进行） */
export async function listGlossaryTerms(limit = 1000): Promise<GlossaryTerm[]> {
  const response = await apiClient.get<OmListResponse<GlossaryTerm>, OmListResponse<GlossaryTerm>>(
    "/ontology/api/v1/glossaryTerms",
    { params: { limit } }
  );
  return response.data ?? [];
}

/** 创建术语表 */
export function createGlossary(body: { name: string; displayName?: string; description?: string }) {
  return apiClient.post<Glossary, Glossary>("/ontology/api/v1/glossaries", body);
}

/** 创建术语（FQN 由 glossary+父链派生） */
export function createGlossaryTerm(body: {
  name: string;
  glossary: string;
  parent?: { fullyQualifiedName: string } | null;
  displayName?: string;
  description?: string;
}) {
  return apiClient.post<GlossaryTerm, GlossaryTerm>("/ontology/api/v1/glossaryTerms", body);
}

/** 术语状态流转 */
export function changeTermStatus(termId: string, status: string) {
  return apiClient.patch<GlossaryTerm, GlossaryTerm>(
    `/ontology/api/v1/glossaryTerms/${termId}/status`,
    {
      status,
    }
  );
}

/** 软删术语（级联清理关系边） */
export function deleteGlossaryTerm(termId: string) {
  return apiClient.delete<GlossaryTerm, GlossaryTerm>(`/ontology/api/v1/glossaryTerms/${termId}`);
}

/** 导出术语表 CSV（FQN 序，父先于子） */
export async function exportGlossaryCsv(glossaryFqn: string): Promise<string> {
  const response = await apiClient.get<string, string>(
    `/ontology/api/v1/glossaries/name/${glossaryFqn}/export`,
    { responseType: "text" }
  );
  return typeof response === "string" ? response : String(response);
}

/** CSV 导入报告 */
export interface CsvImportReport {
  dryRun: boolean;
  created: number;
  errors?: { row: number; error: string }[];
}

/** 导入术语表 CSV（dryRun 仅校验；失败返回 400 + 逐行错误） */
export async function importGlossaryCsv(
  glossaryFqn: string,
  csv: string,
  dryRun = false
): Promise<
  { ok: true; report: CsvImportReport } | { ok: false; errors: { row: number; error: string }[] }
> {
  try {
    const response = await apiClient.post<CsvImportReport, CsvImportReport>(
      `/ontology/api/v1/glossaries/name/${glossaryFqn}/import`,
      { csv, dryRun }
    );
    return { ok: true, report: response };
  } catch (error) {
    const errors = (
      error as { response?: { data?: { errors?: { row: number; error: string }[] } } }
    ).response?.data?.errors;
    return { ok: false, errors: errors ?? [] };
  }
}

/** OM 术语关系类型（与后端 SYSTEM_RELATION_TYPE_CODES 12 类种子对齐） */
export const RELATION_TYPES = [
  "relatedTo",
  "synonymOf",
  "antonymOf",
  "hypernymOf",
  "hyponymOf",
  "partOf",
  "hasPart",
  "calculatedFrom",
  "usedToCalculate",
  "seeAlso",
  "subClassOf",
  "superClassOf",
] as const;

export type TermRelationType = (typeof RELATION_TYPES)[number];

/** 术语关联条目（termRelation 边） */
export interface TermRelation {
  fromId: string;
  toId: string;
  relationType: string;
}

/** 术语关联列表 */
export async function listRelatedTerms(termId: string): Promise<TermRelation[]> {
  const response = await apiClient.get<{ data: TermRelation[] }, { data: TermRelation[] }>(
    `/ontology/api/v1/glossaryTerms/${termId}/relatedTerms`
  );
  return response.data ?? [];
}

/** 新增术语关联 */
export function addRelatedTerm(termId: string, targetId: string, relationType: TermRelationType) {
  return apiClient.post<TermRelation, TermRelation>(
    `/ontology/api/v1/glossaryTerms/${termId}/relatedTerms`,
    {
      termId: targetId,
      relationType,
    }
  );
}

/** 删除术语关联 */
export function removeRelatedTerm(termId: string, targetId: string) {
  return apiClient.delete(`/ontology/api/v1/glossaryTerms/${termId}/relatedTerms/${targetId}`);
}
