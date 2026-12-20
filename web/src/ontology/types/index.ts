/**
 * ontology 模块类型定义（OM camelCase 契约）
 */

/** 术语状态（OM glossaryTerm status） */
export type TermStatus = "Draft" | "Approved" | "Deprecated" | "Rejected";

/** OM 实体通用字段（引擎序列化形态） */
export interface OmEntityBase {
  id: string;
  name: string;
  fullyQualifiedName: string;
  version: number;
  deleted: boolean;
}

/** 术语表 */
export interface Glossary extends OmEntityBase {
  displayName?: string;
  description?: string;
}

/** 术语 */
export interface GlossaryTerm extends OmEntityBase {
  glossary?: { fullyQualifiedName?: string };
  parent?: { fullyQualifiedName?: string } | null;
  displayName?: string;
  description?: string;
  status?: TermStatus;
  tags?: { tagFQN: string }[];
  /** C10 余项 B5：术语细节字段（OM glossaryTerm 同形） */
  synonyms?: string[];
  references?: { name: string; endpoint?: string }[];
  reviewers?: { id: string; name?: string; displayName?: string }[];
}

/** OM 列表响应 */
export interface OmListResponse<T> {
  data: T[];
  paging?: { before?: string; after?: string };
}
