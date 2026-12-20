import type {
  EntityReference,
  MemberPermissions,
  OpenMetadataListResponse,
  OpenMetadataSearchResponse,
  OpenMetadataTeam,
  TeamType,
} from "@/ontology/api/om";
import type { OpenMetadataUser } from "@/ontology/api/om/schemas/user";

export interface SelectOption {
  label: string;
  value: string;
}

export const TEAM_ROOT_FQN = "Organization";

export const teamTypeOptions: Array<SelectOption & { value: TeamType }> = [
  { label: "组织", value: "Organization" },
  { label: "业务单元", value: "BusinessUnit" },
  { label: "分部", value: "Division" },
  { label: "部门", value: "Department" },
  { label: "组", value: "Group" },
];

const childTeamTypesByParent: Record<TeamType, TeamType[]> = {
  BusinessUnit: ["Division", "Department", "Group"],
  Department: ["Group"],
  Division: ["Division", "Department", "Group"],
  Group: [],
  Organization: ["BusinessUnit", "Division", "Department", "Group"],
};

export function getTeamOptionsFromType(parentType?: TeamType): SelectOption[] {
  const allowedTypes = childTeamTypesByParent[parentType ?? "Organization"] ?? ["Group"];
  return teamTypeOptions.filter((option) => allowedTypes.includes(option.value));
}

export function createMemberPermissions(isAdminUser: boolean): MemberPermissions {
  return {
    create: isAdminUser,
    delete: isAdminUser,
    edit: isAdminUser,
    editDescription: isAdminUser,
    editUsers: isAdminUser,
    restore: isAdminUser,
    view: true,
    viewDeleted: isAdminUser,
  };
}

export function entityDisplayName(
  entity?: Pick<EntityReference, "displayName" | "fullyQualifiedName" | "name">
) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || "未命名";
}

export function userDisplayName(user: OpenMetadataUser) {
  return user.displayName || user.name || user.email || "未命名用户";
}

export function userInitials(user: OpenMetadataUser) {
  const displayName = userDisplayName(user).trim();
  if (!displayName) {
    return "U";
  }
  return displayName.slice(0, 2).toUpperCase();
}

export function isPasswordAuthProvider(provider?: string) {
  const normalized = provider?.toLowerCase();
  return normalized === "basic" || normalized === "ldap";
}

export function isLegacyPasswordAuthType(type?: string) {
  const normalized = type?.toLowerCase() ?? "";
  return ["basic", "ldap", "local"].some((value) => normalized.includes(value));
}

export function normalizeListResponse<T>(
  response: OpenMetadataListResponse<T> | T[] | { items?: T[]; total?: number },
  page: number,
  pageSize: number
) {
  if (Array.isArray(response)) {
    return {
      data: response,
      total: response.length,
    };
  }

  if ("items" in response && Array.isArray(response.items)) {
    return {
      data: response.items,
      total: response.total ?? response.items.length,
    };
  }

  const listResponse = response as OpenMetadataListResponse<T>;
  return {
    data: listResponse.data ?? [],
    total:
      listResponse.paging?.total ??
      (page - 1) * pageSize +
        (listResponse.data?.length ?? 0) +
        (listResponse.paging?.after ? pageSize : 0),
  };
}

export function normalizeSearchResponse<T>(response: OpenMetadataSearchResponse<T>) {
  return {
    data: response.hits.hits.map((hit) => hit._source),
    total: searchTotal(response.hits.total),
  };
}

export function searchTotal(total: number | { value?: number } | undefined) {
  if (typeof total === "number") {
    return total;
  }

  return total?.value ?? 0;
}

export function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

export function relationOptions(
  items?: Array<Pick<EntityReference, "displayName" | "fullyQualifiedName" | "id" | "name">>
): SelectOption[] {
  return (items ?? [])
    .filter((item): item is typeof item & { id: string } => Boolean(item.id))
    .map((item) => ({
      label: entityDisplayName(item),
      value: item.id,
    }));
}

export function referenceFromUser(user: OpenMetadataUser): EntityReference {
  return {
    displayName: user.displayName,
    fullyQualifiedName: user.fullyQualifiedName,
    id: user.id,
    name: user.name,
    type: "user",
  };
}

export function referenceFromAssignment(
  entity: {
    displayName?: string;
    fullyQualifiedName?: string;
    id: string;
    name: string;
  },
  type: "role" | "policy"
): EntityReference {
  return {
    displayName: entity.displayName,
    fullyQualifiedName: entity.fullyQualifiedName,
    id: entity.id,
    name: entity.name,
    type,
  };
}

export function teamBreadcrumbs(team?: OpenMetadataTeam) {
  const parents = team?.parents ?? [];
  return [
    ...parents.map((parent) => ({
      label: entityDisplayName(parent),
      value: parent.fullyQualifiedName || parent.name || parent.id,
    })),
    team
      ? {
          label: entityDisplayName(team),
          value: team.fullyQualifiedName || team.name || team.id,
        }
      : undefined,
  ].filter(Boolean) as SelectOption[];
}

export function activityStatus(value?: number | string) {
  if (value === undefined || value === null || value === "") {
    return { className: "text-muted-foreground", label: "从未" };
  }

  const timestamp = typeof value === "number" ? value : new Date(value).getTime();
  if (!Number.isFinite(timestamp)) {
    return { className: "text-muted-foreground", label: "--" };
  }

  const diffMinutes = Math.max(0, Math.floor((Date.now() - timestamp) / 60000));
  if (diffMinutes < 5) {
    return { className: "text-emerald-700", label: "在线" };
  }
  if (diffMinutes < 60) {
    return { className: "text-emerald-700", label: `${diffMinutes} 分钟前` };
  }

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return { className: "text-amber-700", label: `${diffHours} 小时前` };
  }

  return {
    className: "text-red-700",
    label: `${Math.floor(diffHours / 24)} 天前`,
  };
}

export function formatDateTime(value?: number | string) {
  if (value === undefined || value === null || value === "") {
    return "--";
  }

  const date = typeof value === "number" ? new Date(value) : new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "--";
  }

  return date.toLocaleString();
}

export function parseCommaValues(value: string) {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function termQueryFilter(terms: Record<string, boolean | number | string>) {
  return {
    query: {
      bool: {
        must: Object.entries(terms).map(([field, value]) => ({
          term: { [field]: value },
        })),
      },
    },
  };
}
