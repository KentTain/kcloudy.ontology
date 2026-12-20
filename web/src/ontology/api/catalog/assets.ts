/**
 * 数据资产 API（表详情等，OM 兼容契约）
 */

import { apiClient } from "@/framework/api/client";
import type { OmListResponse } from "@/ontology/types";

/** 表列定义（内嵌 payload.columns） */
export interface TableColumn {
  name: string;
  dataType?: string;
  constraint?: string;
  description?: string;
  tags?: { tagFQN: string }[];
}

/** 表资产详情 */
export interface TableDetail {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  tableType?: string;
  owner?: { id: string; type?: string; name?: string } | null;
  tags?: { tagFQN: string; labelType?: string }[];
  columns?: TableColumn[];
}

export async function getTable(fqn: string): Promise<TableDetail> {
  const response = await apiClient.get<TableDetail, TableDetail>(
    `/ontology/api/v1/tables/name/${fqn}`,
    {
      params: { fields: "columns,tags,owner" },
    }
  );
  return response;
}

export async function listTables(parentSchemaFqn: string, limit = 200): Promise<TableDetail[]> {
  const response = await apiClient.get<OmListResponse<TableDetail>, OmListResponse<TableDetail>>(
    "/ontology/api/v1/tables",
    {
      params: { limit },
    }
  );
  const all = response.data ?? [];
  const prefix = `${parentSchemaFqn}.`;
  return all.filter((item) => item.fullyQualifiedName.startsWith(prefix));
}

/** 创建表资产（parent = databaseSchema FQN；columns 内嵌 payload） */
export function createTable(body: {
  name: string;
  parent: string;
  displayName?: string;
  description?: string;
  columns?: TableColumn[];
}) {
  return apiClient.post("/ontology/api/v1/tables", body);
}
