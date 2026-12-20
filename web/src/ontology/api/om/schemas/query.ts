import type { EntityReference, TagLabel } from "./explore";
import type { TableQueryEntity } from "./table";

export interface CreateQueryPayload {
  description?: string;
  dialect?: string;
  displayName?: string;
  domains?: string[];
  duration?: number;
  exclude_usage?: boolean;
  name?: string;
  owners?: EntityReference[];
  processedLineage?: boolean;
  query: string;
  query_type?: string;
  queryDate?: number;
  queryUsedIn?: EntityReference[];
  service: string;
  tags?: TagLabel[];
  triggeredBy?: EntityReference;
  usedBy?: string[];
  users?: string[];
}

export type QueryEntity = TableQueryEntity;
