/**
 * 测试库选项工具单元测试（e2e 冒烟暴露渲染崩溃的回归锚）
 *
 * 背景：后端 TestDefinition 行可缺 testPlatforms（OM 契约可选），
 * isExternalTestDefinition / renderPlatformsCell 曾直接读 .length 崩渲染。
 */

import { describe, expect, it } from "vitest";

import type { TestDefinition } from "@/ontology/api/om";
import {
  canToggleTestDefinition,
  formValuesFromTestDefinition,
  isExternalTestDefinition,
} from "@/ontology/components/om/observability/test-library/test-library-options";

function makeDefinition(overrides: Partial<TestDefinition> = {}): TestDefinition {
  return {
    entityType: "TABLE",
    name: "columnValuesToBeNotNull",
    ...overrides,
  } as TestDefinition;
}

describe("test-library-options 空值安全", () => {
  it("testPlatforms 缺省不崩且视为非外部（回归：undefined.length 渲染崩溃）", () => {
    const definition = makeDefinition();
    expect(() => isExternalTestDefinition(definition)).not.toThrow();
    expect(isExternalTestDefinition(definition)).toBe(false);
    expect(canToggleTestDefinition(definition)).toBe(true);
  });

  it("空数组同样视为非外部", () => {
    expect(isExternalTestDefinition(makeDefinition({ testPlatforms: [] }))).toBe(false);
  });

  it("仅外部平台视为外部（禁用切换）", () => {
    const external = makeDefinition({ testPlatforms: ["GreatExpectations"] });
    expect(isExternalTestDefinition(external)).toBe(true);
    expect(canToggleTestDefinition(external)).toBe(false);
  });

  it("含 OpenMetadata 视为非外部", () => {
    const mixed = makeDefinition({ testPlatforms: ["OpenMetadata", "Soda"] });
    expect(isExternalTestDefinition(mixed)).toBe(false);
  });

  it("表单回填 testPlatforms 缺省时兜底 OpenMetadata", () => {
    const values = formValuesFromTestDefinition(makeDefinition());
    expect(values.testPlatforms).toEqual(["OpenMetadata"]);
  });
});
