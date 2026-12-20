/**
 * 映射状态语义单表（ui-badge 范式）：列渲染、筛选项与详情展示同源。
 * 状态枚举 DRAFT/REVIEW/ACCEPTED/REJECTED 服务端不设限，控制台表单收敛为前端行为。
 */
import type { StatusMeta } from "@/components";
import type { MappingStatus } from "@/ontology/api/governance/workspaceMappings";

export const MAPPING_STATUS_META: Record<MappingStatus, StatusMeta> = {
  DRAFT: { label: "草稿", tone: "secondary", description: "尚未提交评审" },
  REVIEW: { label: "评审中", tone: "warning", description: "等待审核采纳或驳回" },
  ACCEPTED: { label: "已采纳", tone: "success", description: "审核通过，可作为实例生成与推荐信号" },
  REJECTED: { label: "已驳回", tone: "destructive", description: "审核未通过，可重新编辑提交评审" },
};

export const MAPPING_STATUS_OPTIONS = (Object.keys(MAPPING_STATUS_META) as MappingStatus[]).map(
  (value) => ({ label: MAPPING_STATUS_META[value].label, value })
);
