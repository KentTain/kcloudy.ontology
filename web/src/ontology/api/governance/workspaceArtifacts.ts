/**
 * 本体文件库 API（T19）
 * /ontology/api/v1/workspace/artifacts：工件 CRUD + 版本历史 + 下载。
 * download 返回 JSON 信封（fileName/mediaType/content），saveArtifactDownload
 * 用 Blob 触发浏览器下载（贴合 apiClient 惯例不走 Content-Disposition）。
 */

import apiClient from "@/framework/api/client";
import { wsPath } from "./workspaceBase";

export type ArtifactFormat = "TURTLE" | "RDFXML" | "JSONLD" | "NTRIPLES";

export interface WorkspaceArtifact {
  id: string;
  name: string | null;
  artifactType: string;
  format: ArtifactFormat;
  version: number;
  /** 列表不含内容（后端裁剪），get 单查返回全文 */
  content: string | null;
  updatedAt: string | null;
}

export interface WorkspaceArtifactVersion {
  artifactId: string;
  version: number;
  format: ArtifactFormat;
  /** 历史列表不含内容，get version 单查返回全文 */
  content?: string | null;
  updatedAt: string | null;
}

export interface ArtifactDownload {
  fileName: string;
  mediaType: string;
  content: string;
}

export interface WorkspaceArtifactPayload {
  name?: string | null;
  artifactType?: string;
  format?: ArtifactFormat;
  content: string;
  expectedVersion?: number;
}

export function listWorkspaceArtifacts(): Promise<WorkspaceArtifact[]> {
  return apiClient.get(wsPath("/artifacts"));
}

export function createWorkspaceArtifact(
  payload: WorkspaceArtifactPayload
): Promise<WorkspaceArtifact> {
  return apiClient.post(wsPath("/artifacts"), payload);
}

export function getWorkspaceArtifact(id: string): Promise<WorkspaceArtifact> {
  return apiClient.get(wsPath(`/artifacts/${id}`));
}

export function updateWorkspaceArtifact(
  id: string,
  payload: WorkspaceArtifactPayload
): Promise<WorkspaceArtifact> {
  return apiClient.put(wsPath(`/artifacts/${id}`), payload);
}

export function deleteWorkspaceArtifact(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/artifacts/${id}`));
}

export function listWorkspaceArtifactHistory(id: string): Promise<WorkspaceArtifactVersion[]> {
  return apiClient.get(wsPath(`/artifacts/${id}/history`));
}

export function getWorkspaceArtifactVersion(
  id: string,
  version: number
): Promise<WorkspaceArtifactVersion> {
  return apiClient.get(wsPath(`/artifacts/${id}/history/${version}`));
}

export function downloadWorkspaceArtifact(id: string, version?: number): Promise<ArtifactDownload> {
  return apiClient.get(wsPath(`/artifacts/${id}/download`), {
    params: version == null ? undefined : { version },
  });
}

export function saveArtifactDownload(download: ArtifactDownload): void {
  const blob = new Blob([download.content], { type: download.mediaType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = download.fileName;
  anchor.click();
  URL.revokeObjectURL(url);
}
