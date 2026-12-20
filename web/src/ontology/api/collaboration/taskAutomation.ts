/**
 * 任务自动化规则 API（C14 D4：事件驱动任务，OM 对等）
 *
 * 取数语义：list 为 {data} 包装读 .data；create/update 返回规则行（裸体）。
 */

import { apiClient } from "@/framework/api/client";

/** 自动化规则行（camelCase；conditionFilter 首期 {field, op, value} eq 形态） */
export interface AutomationRule {
  id: string;
  name: string;
  description?: string | null;
  entityType: string;
  changeTypes: string[];
  conditionFilter?: Record<string, unknown> | null;
  taskType: string;
  assigneeStrategy: string;
  fixedAssignees?: string[];
  enabled: boolean;
  createdAt?: string | null;
  updatedAt?: string | null;
}

export interface AutomationRuleBody {
  name: string;
  entityType: string;
  changeTypes: string[];
  taskType: string;
  assigneeStrategy: string;
  description?: string;
  conditionFilter?: Record<string, unknown>;
  fixedAssignees?: string[];
  enabled?: boolean;
}

export async function listAutomationRules(): Promise<AutomationRule[]> {
  const response = await apiClient.get<{ data: AutomationRule[] }, { data: AutomationRule[] }>(
    "/ontology/api/v1/taskAutomationRules"
  );
  return response.data ?? [];
}

export function createAutomationRule(body: AutomationRuleBody) {
  return apiClient.post<AutomationRule, AutomationRule>(
    "/ontology/api/v1/taskAutomationRules",
    body
  );
}

export function updateAutomationRule(id: string, body: Partial<AutomationRuleBody>) {
  return apiClient.put<AutomationRule, AutomationRule>(
    `/ontology/api/v1/taskAutomationRules/${id}`,
    body
  );
}

export function deleteAutomationRule(id: string) {
  return apiClient.delete(`/ontology/api/v1/taskAutomationRules/${id}`);
}
