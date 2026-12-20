/**
 * members 域桥接（OM 契约 → 本项目 iam 投影）
 *
 * OM vendor 的 users/teams 面在本项目归属 iam（迁移计划 D1 排除域）。
 * 本定义把 members 域的 OM 形状调用投影到 iam 现有端点，消费方
 * （UserPicker/TagPicker/TierSelectPicker/TableQueriesTab/DataInsightsHeader/
 * glossary 表单选项）无需感知差异：
 * - 用户 → GET /iam/console/v1/users/search（UserItem → OpenMetadataUser）
 * - 团队 → GET /iam/console/v1/organizations/search（组织 → OpenMetadataTeam）
 * - 团队层级 → GET /iam/console/v1/org-users/tree（OrgTreeNode → TeamHierarchy）
 * - 用户按名 → GET /api/v1/users/name/{fqn}（ontology 后端既有面，iam 匹配）
 * - 其余 searchIndex（TAG 等）→ GET /api/v1/search/query 原样透传
 */
import { get } from "@/framework/api/client";
import { type ApiResponse, isSuccess } from "@/framework/api/types";

import { request } from "../metadata-client";
import type {
  OpenMetadataListResponse,
  OpenMetadataSearchResponse,
  OpenMetadataTeam,
  OpenMetadataUser,
  TeamHierarchy,
} from "../schemas";

const API_PREFIX = "/api/v1";
const IAM_API_PREFIX = "/iam/console/v1";

/** iam 用户简要信息（UserSimpleVo 子集）。 */
interface IamUserItem {
  avatar?: string | null;
  email?: string | null;
  id: string;
  nickname?: string | null;
  org_tree_names?: string | null;
  status?: string;
  username: string;
}

/** iam 组织简要信息（OrganizationSimpleVo 子集）。 */
interface IamOrganizationItem {
  id: string;
  name: string;
  status?: string;
  tree_level?: number;
  tree_names?: string | null;
}

/** iam 组织人员树节点（OrgUserTreeVo 子集）。 */
interface IamOrgTreeNode extends IamOrganizationItem {
  children?: IamOrgTreeNode[];
}

interface MemberListParams {
  fields?: string;
  include?: string;
  isAdmin?: boolean;
  isBot?: boolean;
  limit?: number;
}

interface MemberSearchEntityParams {
  deleted?: boolean;
  from?: number;
  limit?: number;
  query: string;
  queryFilter?: Record<string, unknown>;
  searchIndex: string;
}

function iamUserToOpenMetadataUser(user: IamUserItem): OpenMetadataUser {
  return {
    deleted: false,
    displayName: user.nickname || user.username,
    email: user.email ?? undefined,
    fullyQualifiedName: user.username,
    id: user.id,
    isBot: false,
    name: user.username,
    profile: user.avatar ? { images: { image: user.avatar, image512: user.avatar } } : undefined,
    teams: [],
  };
}

function iamOrgToOpenMetadataTeam(org: IamOrganizationItem): OpenMetadataTeam {
  return {
    deleted: false,
    displayName: org.name,
    fullyQualifiedName: org.tree_names || org.name,
    id: org.id,
    isJoinable: false,
    name: org.name,
    teamType: (org.tree_level ?? 0) === 0 ? "Organization" : "Department",
  };
}

function iamOrgTreeToHierarchy(node: IamOrgTreeNode): TeamHierarchy {
  return {
    children: (node.children ?? []).map(iamOrgTreeToHierarchy),
    displayName: node.name,
    fullyQualifiedName: node.tree_names || node.name,
    id: node.id,
    isJoinable: false,
    name: node.name,
    teamType: (node.tree_level ?? 0) === 0 ? "Organization" : "Department",
  };
}

function searchUsers(keyword: string, from: number, limit: number, signal?: AbortSignal) {
  return get<ApiResponse<IamUserItem[]>>(`${IAM_API_PREFIX}/users/search`, {
    params: { keyword, page: Math.floor(from / Math.max(limit, 1)) + 1, page_size: limit },
    ...(signal ? { signal } : {}),
  });
}

function searchOrganizations(keyword: string, from: number, limit: number, signal?: AbortSignal) {
  return get<ApiResponse<IamOrganizationItem[]>>(`${IAM_API_PREFIX}/organizations/search`, {
    params: { keyword, page: Math.floor(from / Math.max(limit, 1)) + 1, page_size: limit },
    ...(signal ? { signal } : {}),
  });
}

/** iam 搜索结果 → OM ES 搜索响应形状（hits.hits[]._source，元素先投影 OM 形状）。 */
function toSearchResponse<TItem extends { id: string }, TSource>(
  res: ApiResponse<TItem[]>,
  project: (item: TItem) => TSource,
  fallbackTotal: number
): OpenMetadataSearchResponse<TSource> {
  const items = isSuccess(res) ? res.data : [];
  return {
    hits: {
      hits: items.map((item) => ({ _id: item.id, _source: project(item) })),
      total: { value: res.total ?? fallbackTotal },
    },
  };
}

async function listUsers(
  params: MemberListParams = {},
  options: { signal?: AbortSignal } = {}
): Promise<OpenMetadataListResponse<OpenMetadataUser>> {
  const limit = params.limit ?? 20;
  const res = await searchUsers("", 0, limit, options.signal);
  const users = isSuccess(res) ? res.data.map(iamUserToOpenMetadataUser) : [];
  return { data: users, paging: { total: res.total ?? users.length } };
}

async function listTeams(
  params: MemberListParams = {},
  options: { signal?: AbortSignal } = {}
): Promise<OpenMetadataListResponse<OpenMetadataTeam>> {
  const limit = params.limit ?? 20;
  const res = await searchOrganizations("", 0, limit, options.signal);
  const teams = isSuccess(res) ? res.data.map(iamOrgToOpenMetadataTeam) : [];
  return { data: teams, paging: { total: res.total ?? teams.length } };
}

async function searchEntities<TSource = Record<string, unknown>>(
  params: MemberSearchEntityParams,
  options: { signal?: AbortSignal } = {}
): Promise<OpenMetadataSearchResponse<TSource>> {
  const limit = params.limit ?? 10;
  const from = params.from ?? 0;
  const keyword = params.query.trim().replace(/\*/g, " ");

  if (params.searchIndex === "USER") {
    return toSearchResponse<IamUserItem, OpenMetadataUser>(
      await searchUsers(keyword, from, limit, options.signal),
      iamUserToOpenMetadataUser,
      limit
    ) as OpenMetadataSearchResponse<TSource>;
  }
  if (params.searchIndex === "TEAM") {
    return toSearchResponse<IamOrganizationItem, OpenMetadataTeam>(
      await searchOrganizations(keyword, from, limit, options.signal),
      iamOrgToOpenMetadataTeam,
      limit
    ) as OpenMetadataSearchResponse<TSource>;
  }

  // 其余索引（TAG/glossaryTerm 等）透传 OM 检索契约
  const searchParams = new URLSearchParams();
  searchParams.set("q", params.query ?? "");
  searchParams.set("index", params.searchIndex);
  searchParams.set("from", String(from));
  searchParams.set("size", String(limit));
  searchParams.set("deleted", String(params.deleted ?? false));
  if (params.queryFilter) {
    searchParams.set("query_filter", JSON.stringify(params.queryFilter));
  }
  return request<OpenMetadataSearchResponse<TSource>>(
    `${API_PREFIX}/search/query?${searchParams.toString()}`,
    options.signal ? { signal: options.signal } : {}
  );
}

/** 按 username 取用户（ontology 后端既有面；未命中返回 undefined 走调用方兜底）。 */
async function getUserByName(
  name: string,
  _options: { fields?: string; include?: string } = {}
): Promise<OpenMetadataUser | undefined> {
  try {
    return await request<OpenMetadataUser>(`${API_PREFIX}/users/name/${encodeURIComponent(name)}`);
  } catch {
    return undefined;
  }
}

/** 按名称取团队（iam 组织搜索精确匹配；未命中返回 undefined 走调用方兜底）。 */
async function getTeamByName(
  name: string,
  _options: { fields?: string; include?: string } = {}
): Promise<OpenMetadataTeam | undefined> {
  const res = await searchOrganizations(name, 0, 20);
  const orgs = isSuccess(res) ? res.data : [];
  const matched = orgs.find((org) => org.name === name);
  return matched ? iamOrgToOpenMetadataTeam(matched) : undefined;
}

/** 团队层级树（iam 组织树投影）。 */
async function getTeamsHierarchy(_params: { isJoinable?: boolean } = {}): Promise<{
  data: TeamHierarchy[];
}> {
  const res = await get<ApiResponse<{ items: IamOrgTreeNode[] }>>(
    `${IAM_API_PREFIX}/org-users/tree`
  );
  const items = isSuccess(res) && res.data ? res.data.items : [];
  return { data: items.map(iamOrgTreeToHierarchy) };
}

export const members = {
  getTeamByName,
  getTeamsHierarchy,
  getUserByName,
  listTeams,
  listUsers,
  searchEntities,
};
