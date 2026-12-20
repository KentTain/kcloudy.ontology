/**
 * 契约域 API 契约测试（C8 任务 4.1）
 * 八函数：list/create/byId/byName/byEntity/search/results GET+PUT/validate
 * 裸 body 契约（{data,paging} 列表读 .data、单实体/校验体直用）
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/framework/api/client", () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
    patch: vi.fn(),
  },
}));

import { apiClient } from "@/framework/api/client";
import {
  createContract,
  getContractById,
  getContractByName,
  getContractResults,
  getProductContract,
  listContracts,
  listContractsByEntity,
  putContractResult,
  searchContracts,
  validateContractDraft,
} from "@/ontology/api/quality/contract";

const mocked = vi.mocked(apiClient, true);

describe("契约域 API 契约", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("listContracts 读工厂列表 .data", async () => {
    mocked.get.mockResolvedValue({ data: [{ id: "dc1" }], paging: { total: 1 } } as never);
    const rows = await listContracts();
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/dataContracts", {
      params: { limit: 20, offset: 0 },
    });
    expect(rows).toEqual([{ id: "dc1" }]);
  });

  it("createContract 裸 body POST", async () => {
    mocked.post.mockResolvedValue({ id: "dc1", name: "c" } as never);
    const body = {
      name: "orders-contract",
      entity: { type: "table", fullyQualifiedName: "pg.db.s.orders" },
    };
    const created = await createContract(body);
    expect(mocked.post).toHaveBeenCalledWith("/ontology/api/v1/dataContracts", body);
    expect(created).toEqual({ id: "dc1", name: "c" });
  });

  it("getContractById / getContractByName 裸实体", async () => {
    mocked.get.mockResolvedValue({ id: "dc1", name: "c" } as never);
    await getContractById("dc1");
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/dataContracts/dc1");
    await getContractByName("pg.db.s.orders.c");
    expect(mocked.get).toHaveBeenCalledWith(
      `/ontology/api/v1/dataContracts/name/${encodeURIComponent("pg.db.s.orders.c")}`
    );
  });

  it("listContractsByEntity 传 entityFQN 查询参数并读 .data", async () => {
    mocked.get.mockResolvedValue({ data: [{ id: "dc1" }], paging: { total: 1 } } as never);
    const rows = await listContractsByEntity("pg.db.s.orders");
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/dataContracts/entity", {
      params: { entityFQN: "pg.db.s.orders", limit: 10, offset: 0 },
    });
    expect(rows).toEqual([{ id: "dc1" }]);
  });

  it("searchContracts 传 q 并读 .data", async () => {
    mocked.get.mockResolvedValue({ data: [], paging: { total: 0 } } as never);
    const rows = await searchContracts("订单");
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/dataContracts/search", {
      params: { q: "订单", limit: 10, offset: 0 },
    });
    expect(rows).toEqual([]);
  });

  it("getProductContract 裸实体（数据产品挂接形态）", async () => {
    mocked.get.mockResolvedValue({ id: "dc1", name: "dp-contract" } as never);
    const contract = await getProductContract("dp-1");
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/dataProducts/dp-1/dataContract");
    expect(contract).toEqual({ id: "dc1", name: "dp-contract" });
  });

  it("getContractResults 读 {data,paging} 的 data；putContractResult 裸体回传", async () => {
    mocked.get.mockResolvedValue({
      data: [{ contractExecutionStatus: "Failed" }],
      paging: { total: 1 },
    } as never);
    const rows = await getContractResults("dc1");
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/dataContracts/dc1/results");
    expect(rows).toEqual([{ contractExecutionStatus: "Failed" }]);

    mocked.put.mockResolvedValue({ id: "dc1" } as never);
    const body = { id: "res-1", contractExecutionStatus: "Failed", timestamp: 1727600000000 };
    await putContractResult("dc1", body);
    expect(mocked.put).toHaveBeenCalledWith("/ontology/api/v1/dataContracts/dc1/results", body);
  });

  it("validateContractDraft POST 校验体并解包 errors", async () => {
    mocked.post.mockResolvedValue({ valid: false, errors: ["entity 引用不存在"] } as never);
    const result = await validateContractDraft({ name: "c" });
    expect(mocked.post).toHaveBeenCalledWith("/ontology/api/v1/dataContracts/entity/validate", {
      name: "c",
    });
    expect(result.errors).toEqual(["entity 引用不存在"]);
  });
});
