import type { EntityReference } from "./explore";

/** 团队层级类型（OM Team.teamType）。 */
export type TeamType = "BusinessUnit" | "Division" | "Department" | "Group" | "Organization";

/** 团队订阅通知渠道提供方。 */
export type TeamSubscriptionProvider = "gChat" | "generic" | "msTeams" | "slack";

export interface TeamSubscription {
  gChat?: { endpoint?: string };
  generic?: { endpoint?: string };
  msTeams?: { endpoint?: string };
  slack?: { endpoint?: string };
}

/** 团队成员操作权限（OM /teams/{id}/permissions 形状子集）。 */
export interface MemberPermissions {
  create?: boolean;
  delete?: boolean;
  edit?: boolean;
  editDescription?: boolean;
  editUsers?: boolean;
  restore?: boolean;
  view?: boolean;
  viewDeleted?: boolean;
}

/** OM 团队（本项目经 iam 组织投影消费，见 definition/members 桥接）。 */
export interface OpenMetadataTeam {
  children?: EntityReference[];
  childrenCount?: number;
  deleted?: boolean;
  defaultPersona?: EntityReference;
  defaultRoles?: EntityReference[];
  description?: string;
  displayName?: string;
  domains?: EntityReference[];
  fullyQualifiedName?: string;
  href?: string;
  id: string;
  isJoinable?: boolean;
  name: string;
  owners?: EntityReference[];
  parents?: EntityReference[];
  policies?: EntityReference[];
  profile?: {
    images?: {
      image?: string;
      image512?: string;
    };
  };
  subscription?: TeamSubscription;
  teamType?: TeamType;
  updatedAt?: number | string;
  updatedBy?: string;
  userCount?: number;
  users?: EntityReference[];
  version?: number | string;
}

/** 团队层级树（OM /teams/hierarchy 形状；DataInsights 团队筛选树消费）。 */
export interface TeamHierarchy {
  children?: TeamHierarchy[];
  displayName?: string;
  fullyQualifiedName?: string;
  id: string;
  isJoinable?: boolean;
  name: string;
  teamType?: TeamType;
}

/** OM 分页列表响应（data + paging after/before/total）。 */
export interface OpenMetadataListResponse<T> {
  data: T[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

/** OM ES 搜索响应（hits.hits[]._source + total，Agalon searchEntities 消费面）。 */
export interface OpenMetadataSearchResponse<TSource> {
  hits: {
    hits: Array<{ _id?: string; _source: TSource }>;
    total: number | { value?: number };
  };
}
