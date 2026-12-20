import { describe, expect, it } from "vitest";

/**
 * 批次编译冒烟：eager glob 强制编译 pages/om 与 components/om 全树，
 * 捕获断链导入/缺失依赖（本环境 vue-tsc/build 不可用，vitest 为唯一编译验证面）。
 * 已知的批 2/3 摘除项（lineage/knowledge-graph tab）不在树内，不参与编译。
 */

const componentModules = import.meta.glob("@/ontology/components/om/**/*.{vue,ts}", {
  eager: true,
});
const pageModules = import.meta.glob("@/ontology/pages/om/**/*.vue", {
  eager: true,
});

describe("ontology om 批次编译冒烟", () => {
  it("components/om 全树可编译（无断链导入）", () => {
    const loaded = Object.keys(componentModules).filter((key) => !key.endsWith(".test.ts"));
    // 阶段4: explore/asset-manager/search/common/lineage-layout 等 ≈60；
    // 批1 新增 settings/services（common 43 + database-service 26 + 连接Schema 由 utils glob 惰性加载）
    // + my-data/announcement/observability/governance 前置件
    expect(loaded.length).toBeGreaterThanOrEqual(150);
  });

  it("pages/om 全部页面可编译", () => {
    const loaded = Object.keys(pageModules);
    // explore/my-data/database/database-schema/database-table/api-collection
    expect(loaded.length).toBeGreaterThanOrEqual(6);
  });

  it("103 连接 Schema 经 glob 可枚举", async () => {
    // utils 内 schemaModules 为模块私有；测试侧同模式 glob 断言资源就位
    const schemas = import.meta.glob(
      "@/ontology/components/om/settings/services/connection-schemas/connections/**/*.json"
    );
    expect(Object.keys(schemas).length).toBeGreaterThanOrEqual(100);
  });
});
