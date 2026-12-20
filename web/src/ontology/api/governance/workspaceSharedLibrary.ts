/**
 * 本体共享库 API（双中心批 F，对齐后端 shared-library 两端点）
 */
import apiClient from "@/framework/api/client";

export interface SharedLibraryEntry {
  entryId: string;
  sourceApplication: string;
  version: string;
  notes: string | null;
  tripleCount: number;
  importedBy: string[];
}

const base = (application: string) =>
  `/ontology/api/v1/ontology/applications/${encodeURIComponent(application)}/shared-library`;

export function listSharedLibraryEntries(
  application: string,
  limit = 100
): Promise<{ data: SharedLibraryEntry[] }> {
  return apiClient.get(base(application), { params: { limit } });
}

export function importSharedLibraryEntry(
  application: string,
  entryId: string
): Promise<{
  entryId: string;
  application: string;
  imported: boolean;
  reason?: string;
  tripleCount?: number;
}> {
  return apiClient.post(`${base(application)}/${encodeURIComponent(entryId)}/import`);
}
