import { describe, expect, it } from "vitest";

import {
  assetIconModules,
  getAssetEntityIconSrc,
} from "@/ontology/components/om/asset-manager/asset-icon-utils";
import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";

/**
 * 静态图标 glob 路径回归（Alon 先例踩坑：目录改名致图标映射全空）。
 * 相对层级契约：components/om/** → ../../../assets（asset-manager 深一层）、
 * components/om/ → ../../assets（根工具）。血缘 LineageEntityIcon 部分随批 2 迁移。
 */
describe("ontology om 静态图标路径（阶段 4 切片）", () => {
  it("实体与服务图标自 ontology/assets 目录可枚举且可解析", () => {
    expect(Object.keys(assetIconModules)).toContain("../../../assets/entity/ic-table.svg");
    expect(getAssetEntityIconSrc("table")).toBeTruthy();
    expect(getServiceIconSrc("Mysql")).toBeTruthy();
    expect(getServiceIconSrc("Postgres")).toBeTruthy();
  });
});
