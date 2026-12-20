/**
 * 版本发布流 API（T20）
 * /ontology/api/v1/workspace/releases：快照→approve→publish→rollback + diff
 * + 下载。download 返回 JSON 信封，下载触发复用 workspaceArtifacts 的
 * saveArtifactDownload（Blob 形态同款）。
 */

import apiClient from "@/framework/api/client";
import type { ArtifactDownload } from "@/ontology/api/governance/workspaceArtifacts";
import { wsPath } from "./workspaceBase";

export type ReleaseStatus = "SNAPSHOT" | "APPROVED" | "PUBLISHED" | "ROLLED_BACK" | null;

export interface WorkspaceRelease {
  id: string;
  version: string;
  status: ReleaseStatus;
  createdAt: string | null;
  notes: string | null;
  /** list 每行与 get 均含快照图三元数 */
  tripleCount?: number;
  /** get 全量形态：快照图名与不可变标记 */
  snapshotGraph?: string;
  mutable?: boolean;
  history?: ReleaseEvent[];
  /** 批 A 补投影：approve 写图后的审核人/时间（无则缺省） */
  reviewer?: string | null;
  reviewedAt?: string | null;
  /** validate 全量形态：RDF/SHACL 结论与证据 */
  validated?: boolean;
  validation?: ReleaseValidation;
}

export interface ReleaseValidation {
  rdf: { valid?: boolean; errors?: Array<{ message?: string }> };
  shacl: { conforms?: boolean; violations?: number };
}

export interface ReleaseEvent {
  action: string;
  actor: string | null;
  at: string;
  comment: string | null;
}

export interface ReleaseDiffTriple {
  s: { type: string; value: string };
  p: { type: string; value: string };
  o: { type: string; value: string };
}

export interface ReleaseDiff {
  releaseId: string;
  added: ReleaseDiffTriple[];
  removed: ReleaseDiffTriple[];
  addedReturned: number;
  removedReturned: number;
  truncated: boolean;
}

export interface WorkspaceReleaseCreatePayload {
  version: string;
  notes?: string | null;
}

export interface WorkspaceReleaseApprovePayload {
  reviewer: string;
  comment?: string | null;
}

export function listWorkspaceReleases(limit?: number): Promise<WorkspaceRelease[]> {
  return apiClient.get(wsPath("/releases"), {
    params: limit == null ? undefined : { limit },
  });
}

export function createWorkspaceRelease(
  payload: WorkspaceReleaseCreatePayload
): Promise<WorkspaceRelease> {
  return apiClient.post(wsPath("/releases"), payload);
}

export function getWorkspaceRelease(id: string): Promise<WorkspaceRelease> {
  return apiClient.get(wsPath(`/releases/${id}`));
}

export function deleteWorkspaceRelease(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/releases/${id}`));
}

export function downloadWorkspaceRelease(id: string): Promise<ArtifactDownload> {
  return apiClient.get(wsPath(`/releases/${id}/download`));
}

export function diffWorkspaceRelease(id: string, limit?: number): Promise<ReleaseDiff> {
  return apiClient.get(wsPath(`/releases/${id}/diff`), {
    params: limit == null ? undefined : { limit },
  });
}

export function validateWorkspaceRelease(id: string): Promise<WorkspaceRelease> {
  return apiClient.post(wsPath(`/releases/${id}/validate`));
}

export function approveWorkspaceRelease(
  id: string,
  payload: WorkspaceReleaseApprovePayload
): Promise<WorkspaceRelease> {
  return apiClient.post(wsPath(`/releases/${id}/approve`), payload);
}

export function publishWorkspaceRelease(id: string): Promise<WorkspaceRelease> {
  return apiClient.post(wsPath(`/releases/${id}/publish`));
}

export function rollbackWorkspaceRelease(id: string): Promise<WorkspaceRelease> {
  return apiClient.post(wsPath(`/releases/${id}/rollback`));
}
