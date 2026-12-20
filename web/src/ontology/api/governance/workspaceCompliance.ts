/**
 * 质量合规 API（T21）
 * /ontology/api/v1/workspace/validation/* + /workspace/quality-report
 * + /workspace/inference：RDF 结构校验（无副作用）、SHACL 校验（落校验
 * 历史）、校验历史列表/详情、整体质量报告、RDFS/OWL RL 推理（可物化）。
 */

import apiClient from "@/framework/api/client";
import { wsPath } from "./workspaceBase";

export interface ValidationIssue {
  code: string;
  message: string;
  subject?: string;
}

export interface RdfValidationReport {
  format: "TURTLE" | "RDFXML" | "JSONLD" | "NTRIPLES";
  valid: boolean;
  profile?: "RDF" | "OWL_RDF";
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
  tripleCount: number;
  counts: {
    ontologies: number;
    classes: number;
    objectProperties: number;
    datatypeProperties: number;
    individuals: number;
  };
}

export interface RdfValidatePayload {
  content?: string;
  format?: string;
  requireOntologyDeclaration?: boolean;
}

export interface RdfValidateEnvelope {
  validation: RdfValidationReport;
  source: "REST_DRAFT_INPUT" | "APPLICATION_WORKSPACE";
  persisted: boolean;
}

export interface ShaclResultEntry {
  severity: string;
  focusNode: string | null;
  path?: string;
  sourceShape?: string;
  sourceConstraintComponent?: string;
  message?: string;
  value?: string;
}

export interface ShaclReport {
  conforms: boolean;
  resultCount: number;
  violations: number;
  warnings: number;
  checkedTriples: number;
  shapeCount: number;
  results: ShaclResultEntry[];
  shapeSource: string;
  dataSource: string;
  generatedAt: string;
  historyId?: string;
  historyPersisted?: boolean;
}

export interface ShaclValidatePayload {
  content?: string;
  format?: string;
  shapeContent?: string;
  shapeFormat?: string;
  shapeArtifactId?: string;
}

export interface ShaclHistoryItem {
  historyId: string;
  generatedAt: string;
  conforms: boolean;
  violations: number;
  warnings: number;
  resultCount: number;
  checkedTriples: number;
  shapeSource: string;
  dataSource: string;
}

export interface InferenceTriple {
  subject: string;
  predicate: string;
  object: string;
}

export interface InferenceReport {
  inferenceLevel: "RDFS" | "OWL_RL";
  baseTripleCount: number;
  inferredTripleCount: number;
  sampleInferredTriples: InferenceTriple[];
  consistency: { consistent: boolean; errors: string[]; warnings: string[] };
  generatedAt: string;
  source: "REQUEST_DATA" | "APPLICATION_WORKSPACE";
  materialized?: boolean;
  materializedGraph?: string;
  materializedTriples?: number;
}

export interface InferenceRunPayload {
  content?: string;
  format?: string;
  inferenceLevel?: string;
  materialize?: boolean;
  maxMaterializedTriples?: number;
}

export function validateWorkspaceRdf(payload: RdfValidatePayload): Promise<RdfValidateEnvelope> {
  return apiClient.post(wsPath("/validation/rdf"), payload);
}

export function validateWorkspaceShacl(payload: ShaclValidatePayload): Promise<ShaclReport> {
  return apiClient.post(wsPath("/validation/shacl"), payload);
}

export function listWorkspaceShaclHistory(limit?: number): Promise<ShaclHistoryItem[]> {
  return apiClient.get(wsPath("/validation/shacl/history"), {
    params: limit == null ? undefined : { limit },
  });
}

export function getWorkspaceShaclHistory(historyId: string): Promise<ShaclReport> {
  return apiClient.get(wsPath(`/validation/shacl/history/${historyId}`));
}

export function getWorkspaceQualityReport(): Promise<ShaclReport> {
  return apiClient.get(wsPath("/quality-report"));
}

export function runWorkspaceInference(payload: InferenceRunPayload): Promise<InferenceReport> {
  return apiClient.post(wsPath("/inference"), payload);
}
