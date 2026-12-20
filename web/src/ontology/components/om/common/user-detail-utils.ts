import type { EntityReference, JsonPatchOperation, OpenMetadataUser } from "@/ontology/api/om";
import type { SearchQueryFilter } from "@/ontology/api/om/schemas";
import type { AppBreadcrumbItem } from "@/ontology/composables/useAppBreadcrumbs";
import type {
  UserDetailBreadcrumbSource,
  UserDetailTab,
  UserReferenceOption,
} from "./user-detail-types";

export const USER_DETAIL_FIELDS = [
  "profile",
  "roles",
  "inheritedRoles",
  "teams",
  "personas",
  "inheritedPersonas",
  "lastActivityTime",
  "lastLoginTime",
  "defaultPersona",
  "domains",
].join(",");

export const USER_DETAIL_TABS: Array<{ label: string; value: UserDetailTab }> = [
  { label: "活动信息", value: "activity_feed" },
  { label: "任务", value: "task" },
  { label: "我的数据", value: "mydata" },
  { label: "正在关注", value: "following" },
  { label: "权限", value: "permissions" },
];

export const ACCESS_TOKEN_TAB = {
  label: "访问令牌",
  value: "access-token" as const,
};

export function isUserDetailTab(value: unknown): value is UserDetailTab {
  return (
    value === "activity_feed" ||
    value === "task" ||
    value === "mydata" ||
    value === "following" ||
    value === "permissions" ||
    value === "access-token"
  );
}

export function userDisplayName(user?: Partial<OpenMetadataUser> | null) {
  return user?.displayName || user?.name || user?.email || "未命名用户";
}

export function userInitials(user?: Partial<OpenMetadataUser> | null) {
  const value = userDisplayName(user).trim();
  return (value || "U").slice(0, 2).toUpperCase();
}

export function userAvatar(user?: Partial<OpenMetadataUser> | null) {
  const images = user?.profile?.images;
  return (
    images?.image72 ||
    images?.image48 ||
    images?.image32 ||
    images?.image ||
    images?.image192 ||
    images?.image512
  );
}

export function isMaskedEmail(email?: string) {
  if (!email) {
    return false;
  }

  return /\*{2,}|x{3,}|masked|redacted/i.test(email);
}

export function entityDisplayName(entity?: Partial<EntityReference> | null) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || "--";
}

export function referenceToOption(
  reference: EntityReference,
  fallbackType?: string
): UserReferenceOption | undefined {
  const value = reference.id || reference.fullyQualifiedName || reference.name;
  if (!value) {
    return undefined;
  }

  return {
    data: reference,
    label: entityDisplayName(reference),
    type: reference.type || fallbackType,
    value,
  };
}

export function referencesToOptions(references?: EntityReference[], fallbackType?: string) {
  return uniqueOptions(
    (references ?? [])
      .map((reference) => referenceToOption(reference, fallbackType))
      .filter(Boolean) as UserReferenceOption[]
  );
}

export function uniqueOptions(options: UserReferenceOption[]) {
  const seen = new Set<string>();
  const result: UserReferenceOption[] = [];
  for (const option of options) {
    if (seen.has(option.value)) {
      continue;
    }
    seen.add(option.value);
    result.push(option);
  }
  return result;
}

export function optionToReference(option: UserReferenceOption, type: string): EntityReference {
  return {
    ...option.data,
    displayName: option.data?.displayName ?? option.label,
    fullyQualifiedName: option.data?.fullyQualifiedName,
    id: option.data?.id ?? option.value,
    name: option.data?.name ?? option.label,
    type: option.data?.type ?? option.type ?? type,
  };
}

export function buildJsonPatch<T extends Record<string, unknown>>(
  original: T,
  next: Partial<T>
): JsonPatchOperation[] {
  const patch: JsonPatchOperation[] = [];
  for (const [key, value] of Object.entries(next)) {
    const originalValue = original[key];
    if (JSON.stringify(originalValue ?? null) === JSON.stringify(value ?? null)) {
      continue;
    }

    if (value === undefined) {
      patch.push({ op: "remove", path: `/${escapeJsonPointer(key)}` });
      continue;
    }

    patch.push({
      op: originalValue === undefined ? "add" : "replace",
      path: `/${escapeJsonPointer(key)}`,
      value,
    });
  }
  return patch;
}

export function getUserDetailPath(
  userName: string,
  options: {
    from?: UserDetailBreadcrumbSource[];
    tab?: UserDetailTab;
  } = {}
) {
  const path = `/ontology/users/${encodeURIComponent(userName)}`;
  const params = new URLSearchParams();
  if (options.tab && options.tab !== "activity_feed") {
    params.set("tab", options.tab);
  }
  const from = (options.from ?? []).filter((item) => item.label.trim());
  if (from.length) {
    params.set("from", encodeURIComponent(JSON.stringify(from)));
  }
  const query = params.toString();
  return query ? `${path}?${query}` : path;
}

export function parseBreadcrumbSource(value: unknown) {
  if (typeof value !== "string" || !value) {
    return [];
  }

  try {
    const parsed = JSON.parse(decodeURIComponent(value));
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .filter(
        (item): item is UserDetailBreadcrumbSource =>
          Boolean(item) && typeof item === "object" && typeof item.label === "string"
      )
      .map((item) => ({
        label: item.label,
        to: typeof item.to === "string" ? item.to : undefined,
      }));
  } catch {
    return [];
  }
}

export function buildUserBreadcrumbs({
  currentPath,
  source,
  user,
  userParam,
}: {
  currentPath: string;
  source: UserDetailBreadcrumbSource[];
  user?: OpenMetadataUser | null;
  userParam: string;
}): AppBreadcrumbItem[] {
  const sourceItems = source
    .filter((item) => item.label.trim())
    .filter((item) => !item.to || item.to !== currentPath)
    .map((item) => ({
      label: item.label,
      to: item.to ?? inferUserSourceBreadcrumbPath(item.label),
    }));
  const base = sourceItems.length
    ? sourceItems
    : [{ label: "用户", to: "/ontology/settings/members/users" }];
  return [...base, { label: user ? userDisplayName(user) : userParam || "用户详情" }];
}

function inferUserSourceBreadcrumbPath(label: string) {
  if (label === "用户") {
    return "/ontology/settings/members/users";
  }
  if (label === "管理员") {
    return "/ontology/settings/members/admins";
  }
  return undefined;
}

export function ownerQueryFilter(ownerIds: string[]): SearchQueryFilter {
  return {
    query: {
      bool: {
        minimum_should_match: 1,
        should: [...new Set(ownerIds.filter(Boolean))].map((id) => ({
          nested: {
            path: "owners",
            query: {
              term: { "owners.id": id },
            },
          },
        })),
      },
    },
  };
}

export function followerQueryFilter(userId: string): SearchQueryFilter {
  return {
    query: {
      bool: {
        minimum_should_match: 1,
        should: [{ term: { followers: userId } }],
      },
    },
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

export function formatRelativeTime(value?: number | string) {
  if (value === undefined || value === null || value === "") {
    return "从未";
  }
  const timestamp = typeof value === "number" ? value : new Date(value).getTime();
  if (!Number.isFinite(timestamp)) {
    return "--";
  }
  const diffMinutes = Math.max(0, Math.floor((Date.now() - timestamp) / 60000));
  if (diffMinutes < 5) {
    return "在线";
  }
  if (diffMinutes < 60) {
    return `${diffMinutes} 分钟前`;
  }
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return `${diffHours} 小时前`;
  }
  return `${Math.floor(diffHours / 24)} 天前`;
}

function escapeJsonPointer(value: string) {
  return value.replace(/~/g, "~0").replace(/\//g, "~1");
}
