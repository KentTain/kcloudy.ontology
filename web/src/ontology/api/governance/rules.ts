/**
 * 规则推理 API（C13 add-ontology-rule-inference）：
 * /rules 域路由（裸数组/裸体契约）。四条规则只读推理（不写实体不递增版本）：
 * tag-subtree-expansion / tag-inheritance / term-hierarchy-closure /
 * lineage-impact-closure。
 */

import { apiClient } from "@/framework/api/client";

export interface RuleDefinition {
  code: string;
  name: string;
  description: string;
  category: string;
  inputHint: string;
  /** 租户开关 ontology_features.rule_inference_enabled（关闭时仅 apply 403） */
  enabled: boolean;
}

/** tag-subtree-expansion 结果 */
export interface TagSubtreeResult {
  rootTagFqn: string;
  tags: Array<{ tagFqn: string; displayName: string; level: number }>;
  total: number;
}

/** tag-inheritance 结果 */
export interface TagInheritanceResult {
  entityType: string;
  entityFqn: string;
  direct: Array<{ tagFqn: string; labelType: string; state: string }>;
  inferred: Array<{ tagFqn: string; via: string }>;
  skipped: string[];
}

/** term-hierarchy-closure 结果 */
export interface TermClosureResult {
  termFqn: string;
  direction: "ancestors" | "descendants" | "both";
  ancestors: Array<{ termFqn: string; via: string }>;
  descendants: Array<{ termFqn: string; via: string }>;
  truncated: boolean;
}

/** lineage-impact-closure 结果（委托 getLineage 重整形） */
export interface LineageClosureResult {
  entityFqn: string;
  direction: string;
  nodes: Array<{ entityType: string; fqn: string; depth: number }>;
  edgeCount: number;
  truncated: boolean;
  maxDepth: number;
}

export type RuleApplyResult =
  | TagSubtreeResult
  | TagInheritanceResult
  | TermClosureResult
  | LineageClosureResult;

export interface RuleApplyResponse<T extends RuleApplyResult = RuleApplyResult> {
  rule: string;
  input: Record<string, unknown>;
  result: T;
}

/** 规则清单（/rules 为裸数组端点——Array.isArray 防御） */
export async function listRules(): Promise<RuleDefinition[]> {
  const body = await apiClient.get("/ontology/api/v1/rules");
  return Array.isArray(body) ? (body as RuleDefinition[]) : [];
}

/** 执行规则（只读推理；开关关闭 403 / 未知规则 404 / 输入非法 400） */
export async function applyRule<T extends RuleApplyResult = RuleApplyResult>(
  code: string,
  input: Record<string, unknown>
): Promise<RuleApplyResponse<T>> {
  return apiClient.post(`/ontology/api/v1/rules/${code}/apply`, input);
}
