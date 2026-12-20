/**
 * 通用资产登记向导注册表单元测试（C14 任务 7.1）
 *
 * 五类齐（含父集合映射与必填特有字段）/ table、query 刻意不在册 /
 * 字段键与后端 CreateXxx Schema camelCase 对齐。
 */

import { describe, expect, it } from "vitest";

import {
  ASSET_WIZARD_REGISTRY,
  getAssetWizardConfig,
  isAssetWizardSupported,
} from "@/ontology/config/assetWizardRegistry";

describe("assetWizardRegistry 通用登记向导注册表", () => {
  it("首批五类在册且父集合映射正确（与后端 ASSET_PARENT_COLLECTION 对齐）", () => {
    expect(Object.keys(ASSET_WIZARD_REGISTRY).sort()).toEqual([
      "chart",
      "container",
      "dashboard",
      "mlmodel",
      "topic",
    ]);
    expect(ASSET_WIZARD_REGISTRY.dashboard).toMatchObject({
      collection: "dashboards",
      parentCollection: "dashboardServices",
    });
    expect(ASSET_WIZARD_REGISTRY.topic).toMatchObject({
      collection: "topics",
      parentCollection: "messagingServices",
    });
    expect(ASSET_WIZARD_REGISTRY.chart).toMatchObject({
      collection: "charts",
      parentCollection: "dashboardServices",
    });
    expect(ASSET_WIZARD_REGISTRY.mlmodel).toMatchObject({
      collection: "mlmodels",
      parentCollection: "mlmodelServices",
    });
    expect(ASSET_WIZARD_REGISTRY.container).toMatchObject({
      collection: "containers",
      parentCollection: "storageServices",
    });
  });

  it("mlmodel 特有字段 algorithm 必填（后端 MlModelCreate 契约）", () => {
    const algorithm = ASSET_WIZARD_REGISTRY.mlmodel.fields.find(
      (field) => field.key === "algorithm"
    );
    expect(algorithm?.required).toBe(true);
  });

  it("table/query 不在册：向导引导另走专属通道", () => {
    expect(getAssetWizardConfig("table")).toBeUndefined();
    expect(getAssetWizardConfig("query")).toBeUndefined();
    expect(isAssetWizardSupported("table")).toBe(false);
    expect(isAssetWizardSupported("query")).toBe(false);
    expect(isAssetWizardSupported("topic")).toBe(true);
  });

  it("字段键 camelCase 与后端 CreateXxx Schema 键名对齐", () => {
    const keys = new Set(
      Object.values(ASSET_WIZARD_REGISTRY).flatMap((config) =>
        config.fields.map((field) => field.key)
      )
    );
    for (const key of [
      "partitions",
      "schemaText",
      "messageType",
      "chartType",
      "sourceUrl",
      "algorithm",
      "target",
      "prefix",
      "fileFormats",
    ]) {
      expect(keys.has(key)).toBe(true);
    }
  });
});
