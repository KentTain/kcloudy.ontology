import type {
  JsonPatchOperation,
  OpenMetadataTeam,
  TeamSubscription,
  TeamSubscriptionProvider,
  TeamType,
} from "@/ontology/api/om";
import type { SearchQueryFilter } from "@/ontology/api/om/schemas";
import {
  entityDisplayName,
  TEAM_ROOT_FQN,
  teamBreadcrumbs,
} from "@/ontology/components/om/common/member-options";
import type { AppBreadcrumbItem } from "@/ontology/composables/useAppBreadcrumbs";
import type { TeamDetailBreadcrumbSource, TeamDetailTab } from "./team-detail-types";

export const TEAM_DETAIL_FIELDS = [
  "userCount",
  "parents",
  "profile",
  "owners",
  "users",
  "defaultRoles",
  "defaultPersona",
  "policies",
  "childrenCount",
  "domains",
].join(",");

export const TEAM_DETAIL_TABS: Array<{ label: string; value: TeamDetailTab }> = [
  { label: "基础信息", value: "basic" },
  { label: "子团队", value: "teams" },
  { label: "用户", value: "users" },
  { label: "资产", value: "assets" },
  { label: "角色", value: "roles" },
  { label: "策略", value: "policies" },
];

export function getVisibleTeamTabs(teamType?: TeamType) {
  return TEAM_DETAIL_TABS.filter((tab) => {
    if (tab.value === "assets") {
      return teamType === "Group";
    }
    if (tab.value === "teams") {
      return teamType !== "Group";
    }
    if (tab.value === "users") {
      return teamType !== "Organization";
    }
    return true;
  });
}

export function isTeamDetailTab(value: unknown): value is TeamDetailTab {
  return TEAM_DETAIL_TABS.some((tab) => tab.value === value);
}

export function getTeamDetailPath(
  teamFqn: string,
  options: {
    from?: TeamDetailBreadcrumbSource[];
    tab?: TeamDetailTab;
  } = {}
) {
  const path = `/ontology/teams/${encodeURIComponent(teamFqn || TEAM_ROOT_FQN)}`;
  const params = new URLSearchParams();
  if (options.tab) {
    params.set("tab", options.tab);
  }
  const from = (options.from ?? []).filter((item) => item.label.trim());
  if (from.length) {
    params.set("from", encodeURIComponent(JSON.stringify(from)));
  }
  const query = params.toString();
  return query ? `${path}?${query}` : path;
}

export function parseTeamFqnParam(value: unknown) {
  if (Array.isArray(value)) {
    return decodeURIComponent(value.filter(Boolean).join("/") || TEAM_ROOT_FQN);
  }
  if (typeof value === "string" && value.trim()) {
    return decodeURIComponent(value);
  }
  return TEAM_ROOT_FQN;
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
        (item): item is TeamDetailBreadcrumbSource =>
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

export function buildTeamBreadcrumbs({
  currentPath,
  source,
  team,
  teamParam,
}: {
  currentPath: string;
  source: TeamDetailBreadcrumbSource[];
  team?: OpenMetadataTeam | null;
  teamParam: string;
}): AppBreadcrumbItem[] {
  const hasMembersSettingSource = source.some(
    (item) => item.to === "/ontology/settings?category=members"
  );
  const sourceItems = source
    .filter((item) => item.label.trim())
    .filter((item) => !(hasMembersSettingSource && item.label === "团队" && item.to === undefined))
    .filter((item) => !item.to || item.to !== currentPath)
    .map((item) => ({ label: item.label, to: item.to }));
  const base = sourceItems.length
    ? sourceItems
    : [{ label: "团队", to: getTeamDetailPath(TEAM_ROOT_FQN) }];
  const lineage = teamBreadcrumbs(team ?? undefined)
    .filter((crumb) => crumb.value !== TEAM_ROOT_FQN)
    .map((crumb) => ({
      label: crumb.label,
      to: getTeamDetailPath(crumb.value, { from: source }),
    }));
  if (!team) {
    return [...base, { label: teamParam || "团队详情" }];
  }
  return [...base, ...lineage.slice(0, -1), { label: entityDisplayName(team) }];
}

export function ownerAssetQueryFilter(ownerId?: string): SearchQueryFilter {
  const must = ownerId
    ? [
        {
          nested: {
            path: "owners",
            query: {
              term: { "owners.id": ownerId },
            },
          },
        },
      ]
    : [];
  return {
    query: {
      bool: {
        must,
        must_not: [{ term: { entityType: "tableColumn" } }],
      },
    },
  };
}

export function subscriptionLabel(subscription?: TeamSubscription) {
  const provider = subscriptionProvider(subscription);
  if (!provider) {
    return "无";
  }
  const endpoint = subscription?.[provider]?.endpoint;
  return endpoint
    ? `${subscriptionProviderLabel(provider)}：${endpoint}`
    : subscriptionProviderLabel(provider);
}

export function subscriptionProvider(subscription?: TeamSubscription) {
  return (["msTeams", "slack", "gChat", "generic"] as const).find((provider) =>
    Boolean(subscription?.[provider])
  );
}

export function subscriptionProviderLabel(provider: TeamSubscriptionProvider) {
  const labels: Record<TeamSubscriptionProvider, string> = {
    gChat: "Google Chat 通知",
    generic: "通用 Webhook",
    msTeams: "微软 Teams",
    slack: "Slack 通知",
  };
  return labels[provider];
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

function escapeJsonPointer(value: string) {
  return value.replace(/~/g, "~0").replace(/\//g, "~1");
}
