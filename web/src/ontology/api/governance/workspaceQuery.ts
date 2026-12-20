/**
 * 工作区语义查询 API（T15）
 * /ontology/api/v1/workspace/query/*：语义搜索/关系路径/证据链（裸体契约）。
 * 推理分期：无推理引擎，inferred 恒空、边恒 asserted；T16 存储规则只做规则
 * 物化不回填本面，RDFS/OWL 现场推理顺延 T21 后填充（不改形状）。
 * 实体引用接受资源 id、om: 缩写或完整 URI（后端 to_reference 三级解析）。
 */

import apiClient from "@/framework/api/client";
import { wsPath } from "./workspaceBase";

// ---------- 语义查询 ----------

/** 单跳命中行（后端扁平化：URI 剥前缀、类型取短名） */
export interface SemanticHit {
  entity: string;
  entityType: string | null;
  name: string | null;
  description: string | null;
}

/** 多跳路径行：start 出发按 edges 链到达 end */
export interface MultiHopHit {
  start: string;
  startType: string | null;
  end: string;
  hopCount: number;
  edges: { predicate: string; node: string }[];
}

export interface SemanticQueryRequest {
  query: string;
  entityType?: string | null;
  limit?: number;
  multiHop?: boolean;
  maxHops?: number;
  includeShared?: boolean;
}

export interface SemanticQuerySingleHopResult {
  query: string;
  entityType: string | null;
  results: SemanticHit[];
  returnedCount: number;
  multiHop: false;
  includeShared?: boolean;
}

export interface SemanticQueryMultiHopResult {
  query: string;
  entityType: string | null;
  results: MultiHopHit[];
  returnedCount: number;
  multiHop: true;
  maxHops: number;
  includeShared?: boolean;
}

export type SemanticQueryResult = SemanticQuerySingleHopResult | SemanticQueryMultiHopResult;

export function querySemantic(payload: SemanticQueryRequest): Promise<SemanticQueryResult> {
  return apiClient.post(wsPath("/query/semantic"), payload);
}

// ---------- 关系路径 ----------

export interface RelationshipEdge {
  subject: string;
  predicate: string;
  object: string;
  direction: "forward" | "inverse";
  /** 无推理引擎恒 true；T21 RDFS/OWL 推理落地后由推导模型判定 */
  asserted: boolean;
}

export interface RelationshipPath {
  hops: number;
  summary: string;
  edges: RelationshipEdge[];
}

export interface RelationshipRequest {
  from: string;
  to: string;
  maxHops?: number;
  limit?: number;
  includeShared?: boolean;
}

export interface RelationshipResult {
  from: string;
  to: string;
  maxHops: number;
  includeShared?: boolean;
  paths: RelationshipPath[];
  pathCount: number;
}

export function explainRelationship(payload: RelationshipRequest): Promise<RelationshipResult> {
  return apiClient.post(wsPath("/query/relationship"), payload);
}

// ---------- 证据链 ----------

export interface ExplainTriple {
  subject: string;
  predicate: string;
  object: string;
}

export interface ExplainRequest {
  entity: string;
  limit?: number;
  includeShared?: boolean;
}

export interface ExplainResult {
  entity: string;
  includeShared?: boolean;
  assertedTriples: ExplainTriple[];
  /** 无推理引擎恒空数组；T21 RDFS/OWL 推理落地后填充 */
  inferredTriples: ExplainTriple[];
  assertedCount: number;
  inferredCount: number;
  truncated: boolean;
}

export function explainEntity(payload: ExplainRequest): Promise<ExplainResult> {
  return apiClient.post(wsPath("/query/explain"), payload);
}
