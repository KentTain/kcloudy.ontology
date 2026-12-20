/**
 * 本体中心偏好 API 单元测试（任务 5.7 UserSetting 前端接线）
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/framework/api/client", () => ({
  get: vi.fn(),
}));

import { get } from "@/framework/api/client";
import {
  DEFAULT_ONTOLOGY_PREFERENCE,
  getOntologyPreference,
  parseOntologyPreference,
} from "@/ontology/api/shared/preference";

describe("parseOntologyPreference", () => {
  it("解析合法值并去重过滤未知列键", () => {
    const preference = parseOntologyPreference([
      { name: "explore_columns", value: "name, description, bogus, name" },
      { name: "lineage_default_depth", value: "4" },
      { name: "graph_density", value: "spacious" },
    ]);
    expect(preference.exploreColumns).toEqual(["name", "description"]);
    expect(preference.lineageDefaultDepth).toBe(4);
    expect(preference.graphDensity).toBe("spacious");
  });

  it("非法深度/密度与缺失项回退内置默认", () => {
    const preference = parseOntologyPreference([
      { name: "lineage_default_depth", value: "9" },
      { name: "graph_density", value: "bogus" },
    ]);
    expect(preference.lineageDefaultDepth).toBe(DEFAULT_ONTOLOGY_PREFERENCE.lineageDefaultDepth);
    expect(preference.graphDensity).toBe(DEFAULT_ONTOLOGY_PREFERENCE.graphDensity);
    expect(preference.exploreColumns).toEqual([]);
  });

  it("全部缺失（null/未配置）返回默认偏好", () => {
    expect(parseOntologyPreference([])).toEqual(DEFAULT_ONTOLOGY_PREFERENCE);
    expect(parseOntologyPreference([{ name: "graph_density", value: null }])).toEqual(
      DEFAULT_ONTOLOGY_PREFERENCE
    );
  });
});

describe("getOntologyPreference", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("请求 UserSetting 端点并解析合并值", async () => {
    vi.mocked(get).mockResolvedValue({
      code: 200,
      msg: "success",
      data: {
        attributes: [
          { name: "explore_columns", value: "entityType" },
          { name: "lineage_default_depth", value: "5" },
          { name: "graph_density", value: "compact" },
        ],
      },
    } as never);
    const preference = await getOntologyPreference();
    expect(get).toHaveBeenCalledWith("/iam/console/v1/user-settings/ontology_preference");
    expect(preference.lineageDefaultDepth).toBe(5);
    expect(preference.graphDensity).toBe("compact");
    expect(preference.exploreColumns).toEqual(["entityType"]);
  });

  it("接口失败降级内置默认", async () => {
    vi.mocked(get).mockRejectedValue(new Error("网络异常"));
    const preference = await getOntologyPreference();
    expect(preference).toEqual(DEFAULT_ONTOLOGY_PREFERENCE);
  });
});
