/**
 * 实体详情 tab 注册表测试（二期 6.1：按实体类型启用集）
 */

import { describe, expect, it } from "vitest";

import {
  ENTITY_DETAIL_TABS,
  getEntityDetailConfig,
  getTabsForEntityType,
  supportsCsv,
} from "@/ontology/config/entityDetailRegistry";

function keysFor(entityType: string): string[] {
  return getTabsForEntityType(entityType).map((tab) => tab.key);
}

describe("entityDetailRegistry 数据面 tab 启用集", () => {
  it("table 启用全部分析类 tab", () => {
    const keys = keysFor("table");
    expect(keys).toContain("columns");
    expect(keys).toContain("sampleData");
    expect(keys).toContain("profiler");
    expect(keys).toContain("queries");
    expect(keys).toContain("joins");
    expect(keys).toContain("customMetric");
    expect(keys).toContain("activityFeed");
  });

  it("table 双轨收口进注册表：columns 仅 table，权限码入资产族（C2 4.1）", () => {
    expect(keysFor("topic")).not.toContain("columns");
    const config = getEntityDetailConfig("table");
    expect(config).toEqual({
      entityType: "table",
      collection: "tables",
      label: "数据表",
      readPermission: "ontology:asset:read",
    });
  });

  it("topic 仅启用样本数据（无 joins/customMetric）", () => {
    const keys = keysFor("topic");
    expect(keys).toContain("sampleData");
    expect(keys).not.toContain("joins");
    expect(keys).not.toContain("customMetric");
    expect(keys).not.toContain("profiler");
  });

  it("databaseSchema 启用画像但不启用样本/连接", () => {
    const keys = keysFor("databaseSchema");
    expect(keys).toContain("profiler");
    expect(keys).not.toContain("sampleData");
    expect(keys).not.toContain("joins");
  });

  it("dashboard 启用查询 tab", () => {
    expect(keysFor("dashboard")).toContain("queries");
    expect(keysFor("dashboardDataModel")).toContain("queries");
  });

  it("未启用数据面的类型仅基础 tab + 动态", () => {
    const keys = keysFor("pipeline");
    expect(keys).toContain("activityFeed");
    expect(keys).not.toContain("sampleData");
    expect(keys).not.toContain("joins");
  });

  it("概览在最前、版本在最后", () => {
    expect(ENTITY_DETAIL_TABS[0].key).toBe("overview");
    expect(ENTITY_DETAIL_TABS[ENTITY_DETAIL_TABS.length - 1].key).toBe("versions");
  });

  it("横切 tab：customProperties 资产族启用，observability 仅 table/databaseSchema（C2 1.3）", () => {
    expect(keysFor("topic")).toContain("customProperties");
    expect(keysFor("table")).toContain("customProperties");
    expect(keysFor("chart")).toContain("customProperties");
    expect(keysFor("databaseService")).not.toContain("customProperties");
    expect(keysFor("table")).toContain("observability");
    expect(keysFor("databaseSchema")).toContain("observability");
    expect(keysFor("topic")).not.toContain("observability");
    expect(keysFor("dashboard")).not.toContain("observability");
  });

  it("csv 能力映射与后端 entities.py 声明对齐（C2 1.3）", () => {
    for (const entityType of [
      "glossary",
      "glossaryTerm",
      "classification",
      "metric",
      "databaseService",
      "mlmodelService",
      "topic",
      "chart",
    ]) {
      expect(supportsCsv(entityType)).toBe(true);
    }
    for (const entityType of ["query", "tag", "domain", "table", "database", "testSuite", "kpi"]) {
      expect(supportsCsv(entityType)).toBe(false);
    }
  });

  it("contract 键 enabledFor table/dataProduct 且带权限守卫（C8 4.4）", () => {
    expect(keysFor("table")).toContain("contract");
    expect(keysFor("dataProduct")).toContain("contract");
    expect(keysFor("topic")).not.toContain("contract");
    const contractTab = ENTITY_DETAIL_TABS.find((tab) => tab.key === "contract");
    expect(contractTab?.permission).toBe("ontology:datacontract:read");
  });

  it("dataProduct 进通用详情注册表（C8 4.4：contract tab 生效前提）", () => {
    const config = getEntityDetailConfig("dataProduct");
    expect(config).toMatchObject({
      entityType: "dataProduct",
      collection: "dataProducts",
      readPermission: "ontology:dataproduct:read",
    });
  });

  it("testSuite 进注册表并启用质量两键（C8 5.1）", () => {
    const keys = keysFor("testSuite");
    expect(keys).toContain("testCases");
    expect(keys).toContain("suiteExecutions");
    expect(keysFor("table")).not.toContain("testCases");
    expect(keysFor("topic")).not.toContain("suiteExecutions");
    expect(getEntityDetailConfig("testSuite")).toMatchObject({
      entityType: "testSuite",
      collection: "testSuites",
      readPermission: "ontology:quality:read",
    });
  });
});
