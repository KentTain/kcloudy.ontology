/**
 * ODCS 3.1.0 契约导入面（OM 2.0.7 批 C）
 * API 透传 createTestCases（默认 true）；规则工具保留 id 命中。
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

import { database } from "@/ontology/api/om/definition/database";
import { compactQualityRules } from "@/ontology/components/om/settings/services/common/contracts/contract-utils";

const CONTRACT_RESPONSE = {
  id: "contract-1",
  name: "orders-contract",
  fullyQualifiedName: "svc.db.public.orders.orders-contract",
};

describe("ODCS 导入 API（createTestCases 透传）", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue(CONTRACT_RESPONSE);
  });

  it("导入缺省 createTestCases=true", async () => {
    await database.importContractFromOdcsYaml("kind: DataContract", {
      entityId: "svc.db.public.orders",
      entityType: "table",
    });
    const url = new URL(String(mocks.request.mock.calls[0]?.[0]), "http://localhost");
    expect(url.pathname).toBe("/api/v1/dataContracts/odcs/yaml");
    expect(url.searchParams.get("createTestCases")).toBe("true");
  });

  it("导入显式 createTestCases=false 不生成用例", async () => {
    await database.importContractFromOdcsYaml("kind: DataContract", {
      createTestCases: false,
      entityId: "svc.db.public.orders",
      entityType: "table",
    });
    const url = new URL(String(mocks.request.mock.calls[0]?.[0]), "http://localhost");
    expect(url.searchParams.get("createTestCases")).toBe("false");
  });

  it("创建或更新透传 mode 与 createTestCases", async () => {
    await database.createOrUpdateContractFromOdcsYaml("kind: DataContract", {
      createTestCases: false,
      entityId: "svc.db.public.orders",
      entityType: "table",
      mode: "replace",
    });
    const url = new URL(String(mocks.request.mock.calls[0]?.[0]), "http://localhost");
    expect(url.searchParams.get("mode")).toBe("replace");
    expect(url.searchParams.get("createTestCases")).toBe("false");
  });
});

describe("compactQualityRules（id 命中保留）", () => {
  it("仅有 id 的规则不被压缩丢弃", () => {
    const kept = compactQualityRules([
      { id: "rule-not-null", column: "order_no", metric: "notNull" },
      { description: "无任何标识键" },
    ] as never);
    expect(kept).toHaveLength(1);
    expect(kept[0]?.id).toBe("rule-not-null");
  });
});
