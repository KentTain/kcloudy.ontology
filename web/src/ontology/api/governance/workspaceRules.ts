/**
 * 工作区推理规则 API（T16）
 * /ontology/api/v1/workspace/rules：规则 CRUD + dry-run/execute（裸体契约）。
 * SPARQL(CONSTRUCT) 规则可试运行/执行；JENARULE/SWRL 仅定义态存储
 * （执行时后端 400 说明引擎限制）。执行门控 ACTIVE 状态。
 */

import apiClient from "@/framework/api/client";
import { wsPath } from "./workspaceBase";

export interface WorkspaceRule {
  id: string;
  uri: string;
  name: string;
  language: string;
  status: string;
  version: number;
  updatedAt: string;
  description: string | null;
  /** 仅 getWorkspaceRule 返回，列表不含 */
  content?: string;
}

export interface WorkspaceRulePayload {
  name: string;
  language: string;
  content: string;
  description?: string | null;
  status?: string;
  expectedVersion?: number;
}

export interface RuleTriple {
  subject: string;
  predicate: string;
  object: string;
}

export interface RuleDryRunResult {
  status: string;
  dryRun: boolean;
  inferredTripleCount: number;
  truncated: boolean;
  triples: RuleTriple[];
}

export interface RuleExecuteResult {
  status: string;
  appliedTripleCount: number;
  baseTripleCount: number;
  maxAppliedTriples: number;
  triples: RuleTriple[];
  executedAt: string;
}

export function listWorkspaceRules(search?: string): Promise<WorkspaceRule[]> {
  return apiClient.get(wsPath("/rules"), {
    params: search ? { search } : undefined,
  });
}

export function getWorkspaceRule(id: string): Promise<WorkspaceRule> {
  return apiClient.get(wsPath(`/rules/${id}`));
}

export function createWorkspaceRule(payload: WorkspaceRulePayload): Promise<WorkspaceRule> {
  return apiClient.post(wsPath("/rules"), payload);
}

export function updateWorkspaceRule(
  id: string,
  payload: WorkspaceRulePayload
): Promise<WorkspaceRule> {
  return apiClient.put(wsPath(`/rules/${id}`), payload);
}

export function deleteWorkspaceRule(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/rules/${id}`));
}

export function dryRunWorkspaceRule(id: string, limit?: number): Promise<RuleDryRunResult> {
  return apiClient.post(wsPath(`/rules/${id}/dry-run`), null, {
    params: limit ? { limit } : undefined,
  });
}

export function executeWorkspaceRule(
  id: string,
  maxAppliedTriples?: number
): Promise<RuleExecuteResult> {
  return apiClient.post(wsPath(`/rules/${id}/execute`), {
    maxAppliedTriples: maxAppliedTriples ?? null,
  });
}
