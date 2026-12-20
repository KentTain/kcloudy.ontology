/**
 * 本体中心个人偏好（UserSetting `ontology_preference`，任务 5.7）
 *
 * 后端：/iam/console/v1/user-settings/ontology_preference（模板 + 用户值合并，
 * value 恒字符串、null=未配置）。读取失败按内置默认值降级，页面行为不变。
 */
import { get } from "@/framework/api/client";
import type { ApiResponse } from "@/framework/api/types";

export type GraphDensity = "compact" | "comfortable" | "spacious";

export interface OntologyPreference {
  /** 探索结果表展示列（键名；空=默认全列） */
  exploreColumns: string[];
  /** 血缘图页初始查询深度（1-5） */
  lineageDefaultDepth: number;
  /** 图谱节点间距密度 */
  graphDensity: GraphDensity;
}

export const ONTOLOGY_PREFERENCE_CODE = "ontology_preference";

export const DEFAULT_ONTOLOGY_PREFERENCE: OntologyPreference = {
  exploreColumns: [],
  lineageDefaultDepth: 3,
  graphDensity: "comfortable",
};

/** 探索结果表的合法列键（与 ExplorePage columns 一致） */
export const EXPLORE_COLUMN_KEYS = [
  "entityType",
  "name",
  "fullyQualifiedName",
  "description",
] as const;

const DENSITIES: readonly GraphDensity[] = ["compact", "comfortable", "spacious"];

interface PreferenceAttribute {
  name: string;
  value?: string | null;
}

/** 解析合并值；非法/未配置项回退内置默认（对齐后端 min/max/options 约束） */
export function parseOntologyPreference(attributes: PreferenceAttribute[]): OntologyPreference {
  const byName = new Map(attributes.map((item) => [item.name, item.value]));
  const depth = Number.parseInt(byName.get("lineage_default_depth") ?? "", 10);
  const density = byName.get("graph_density");
  const columns = (byName.get("explore_columns") ?? "")
    .split(",")
    .map((key) => key.trim())
    .filter((key): key is (typeof EXPLORE_COLUMN_KEYS)[number] =>
      (EXPLORE_COLUMN_KEYS as readonly string[]).includes(key)
    );
  return {
    exploreColumns: [...new Set(columns)],
    lineageDefaultDepth:
      Number.isInteger(depth) && depth >= 1 && depth <= 5
        ? depth
        : DEFAULT_ONTOLOGY_PREFERENCE.lineageDefaultDepth,
    graphDensity:
      density && (DENSITIES as readonly string[]).includes(density)
        ? (density as GraphDensity)
        : DEFAULT_ONTOLOGY_PREFERENCE.graphDensity,
  };
}

/** 读取偏好；接口失败（未登录/网络）降级内置默认 */
export async function getOntologyPreference(): Promise<OntologyPreference> {
  try {
    const response = await get<ApiResponse<{ attributes: PreferenceAttribute[] }>>(
      `/iam/console/v1/user-settings/${ONTOLOGY_PREFERENCE_CODE}`
    );
    return parseOntologyPreference(response.data?.attributes ?? []);
  } catch {
    return { ...DEFAULT_ONTOLOGY_PREFERENCE };
  }
}
