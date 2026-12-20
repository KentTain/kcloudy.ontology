/**
 * 本体包 API（C14 D3：内置包清单/安装/上传预检，OM 对等）
 *
 * 取数语义：list 为 {data} 包装读 .data；install/upload 为裸体结果。
 */

import { apiClient } from "@/framework/api/client";

/** 内置包清单条目（GET /ontologyPacks） */
export interface OntologyPackSummary {
  name: string;
  displayName?: string;
  description?: string;
  termCount: number;
  relationCount: number;
}

/** install/正式 upload 共用结果形态 */
export interface PackInstallResult {
  glossary: string;
  termsCreated: number;
  relationsCreated: number;
}

/** upload 结果（dryRun 为预检统计；errors 非空即校验失败） */
export interface PackUploadResult extends PackInstallResult {
  dryRun: boolean;
  valid: boolean;
  errors: string[];
  /** dryRun 预检统计（仅预检响应携带，与清单条目同名口径） */
  termCount?: number;
  relationCount?: number;
}

export async function listOntologyPacks(): Promise<OntologyPackSummary[]> {
  const response = await apiClient.get<
    { data: OntologyPackSummary[] },
    { data: OntologyPackSummary[] }
  >("/ontology/api/v1/ontologyPacks");
  return response.data ?? [];
}

/** 安装内置包到目标术语表（缺省取包名；同名 409 零写入） */
export function installOntologyPack(name: string, targetGlossary?: string) {
  return apiClient.post<PackInstallResult, PackInstallResult>(
    `/ontology/api/v1/ontologyPacks/${encodeURIComponent(name)}/install`,
    { targetGlossary: targetGlossary || undefined }
  );
}

/** 上传包 JSON（dryRun=true 全量校验不落库） */
export function uploadOntologyPack(pack: Record<string, unknown>, dryRun: boolean) {
  return apiClient.post<PackUploadResult, PackUploadResult>(
    "/ontology/api/v1/ontologyPacks/upload",
    {
      pack,
      dryRun,
    }
  );
}
