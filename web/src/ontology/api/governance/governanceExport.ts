/**
 * 治理知识语料化导出 API（缺口③：治理面只读数据 → 个人文档库语料）
 *
 * POST /ontology/api/v1/governance/exports {kind}：后端渲染 Markdown 并
 * 登记到创建人个人文档库；提交知识库走文档库既有审核流（不自动提交）。
 * kind → 权限码映射在后端（glossary/table_schema/quality_runbook）。
 */

import { apiClient } from "@/framework/api/client";

export type GovernanceExportKind = "glossary" | "table_schema" | "quality_runbook";

export interface GovernanceExportResult {
  document_id: string;
  library_id: string;
  name: string;
  stats: Record<string, number>;
  source_version: string;
}

export async function createGovernanceExport(
  kind: GovernanceExportKind
): Promise<GovernanceExportResult> {
  const response = await apiClient.post<{ data: GovernanceExportResult }>(
    "/ontology/api/v1/governance/exports",
    { kind }
  );
  return response.data.data;
}
