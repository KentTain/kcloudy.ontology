import type { BulkOperationResult, SuccessExtra } from "./base";
import type { EntityReference, TagLabel } from "./explore";
import type { JsonPatchOperation } from "./user";

export type EntityStatus =
  | "Approved"
  | "Draft"
  | "InReview"
  | "Rejected"
  | "Deprecated"
  | "Unprocessed"
  | "Archived"
  | (string & {});

export type GlossaryProvider = "system" | "user" | "automation" | (string & {});

export interface TermReference {
  endpoint?: string;
  name?: string;
}

export interface TermRelation {
  fullyQualifiedName?: string;
  id?: string;
  relationType?: string;
  term?: EntityReference;
}

/** 术语关系边建立载荷（POST /glossaryTerms/{id}/relatedTerms） */
export interface CreateGlossaryTermRelation {
  relationType: string;
  termId: string;
}

/** 术语关系边行（GET /glossaryTerms/{id}/relatedTerms，双方向） */
export interface GlossaryTermRelationEdge {
  fromId?: string;
  relationType?: string;
  termId: string;
  toId?: string;
}

export interface Glossary {
  deleted?: boolean;
  description?: string;
  disabled?: boolean;
  displayName?: string;
  domains?: EntityReference[];
  entityStatus?: EntityStatus;
  fullyQualifiedName?: string;
  id?: string;
  mutuallyExclusive?: boolean;
  name: string;
  owners?: EntityReference[];
  provider?: GlossaryProvider;
  reviewers?: EntityReference[];
  tags?: TagLabel[];
  termCount?: number;
  updatedAt?: number;
  updatedBy?: string;
  usageCount?: number;
  version?: number;
}

export interface GlossaryTermStyle {
  color?: string;
  iconURL?: string;
}

export interface GlossaryTerm {
  children?: EntityReference[];
  childrenCount?: number;
  dataProducts?: EntityReference[];
  deleted?: boolean;
  description?: string;
  disabled?: boolean;
  displayName?: string;
  domains?: EntityReference[];
  entityStatus?: EntityStatus;
  extension?: Record<string, unknown>;
  fullyQualifiedName?: string;
  glossary?: EntityReference | string;
  id?: string;
  mutuallyExclusive?: boolean;
  name: string;
  owners?: EntityReference[];
  parent?: EntityReference;
  provider?: GlossaryProvider;
  references?: TermReference[];
  relatedTerms?: TermRelation[] | EntityReference[];
  reviewers?: EntityReference[];
  style?: GlossaryTermStyle;
  synonyms?: string[];
  tags?: TagLabel[];
  updatedAt?: number;
  updatedBy?: string;
  usageCount?: number;
  version?: number;
}

export interface GlossaryPaging {
  after?: string;
  before?: string;
  total?: number;
}

export interface GlossaryPagingResponse<T> {
  data?: T[];
  items?: T[];
  paging?: GlossaryPaging;
  total?: number;
}

export interface GlossaryListParams {
  after?: string;
  fields?: string | string[];
  limit?: number;
  signal?: AbortSignal;
}

export interface GlossaryDetailParams {
  fields?: string | string[];
  signal?: AbortSignal;
}

export interface GlossaryTermListParams {
  after?: string;
  before?: string;
  directChildrenOf?: string;
  entityStatus?: EntityStatus | EntityStatus[];
  fields?: string | string[];
  glossary?: string;
  glossaryFqn?: string;
  limit?: number;
  offset?: number;
  page?: number;
  q?: string;
  signal?: AbortSignal;
}

export interface CreateGlossary {
  description: string;
  displayName?: string;
  domains?: string[] | EntityReference[];
  mutuallyExclusive?: boolean;
  name: string;
  owners?: EntityReference[];
  reviewers?: EntityReference[];
  tags?: TagLabel[];
}

export interface CreateGlossaryTerm {
  description: string;
  displayName?: string;
  domains?: string[] | EntityReference[];
  glossary: string;
  mutuallyExclusive?: boolean;
  name: string;
  owners?: EntityReference[];
  // 后端 GlossaryTermCreate.parent 为 EntityReference dict（glossary_service 读
  // parent["fullyQualifiedName"]）——传 FQN 字符串会 dict_type 422/500（监视轮 ㊼）
  parent?: { fullyQualifiedName: string };
  references?: TermReference[];
  relatedTerms?: string[];
  reviewers?: EntityReference[];
  style?: GlossaryTermStyle;
  synonyms?: string[];
  tags?: TagLabel[];
}

export interface GlossaryTermAssetsPayload {
  assets: EntityReference[];
  dryRun?: boolean;
}

export type GlossaryTermAssetsResponse = BulkOperationResult | GlossaryTerm;

export interface FeedCountResponse {
  closedTaskCount?: number;
  conversationCount?: number;
  count?: number;
  data?: Array<{
    closedTaskCount?: number;
    conversationCount?: number;
    mentionCount?: number;
    openTaskCount?: number;
    count?: number;
    total?: number;
    totalCount?: number;
    totalTaskCount?: number;
    totalTasksCount?: number;
  }>;
  mentionCount?: number;
  openTaskCount?: number;
  total?: number;
  totalCount?: number;
  totalTaskCount?: number;
  totalTasksCount?: number;
}

export interface GlossaryActivityParams {
  after?: string;
  entityFqn: string;
  entityType?: "glossary" | "glossaryTerm" | string;
  limit?: number;
  page?: number;
  signal?: AbortSignal;
  taskStatus?: "Closed" | "Open" | string;
  type?: "Conversation" | "Task" | string;
}

export type GlossaryPatchOperation = JsonPatchOperation;
export type GlossaryTableResult<T> = SuccessExtra<T[]> & {
  paging?: GlossaryPaging;
};
