/**
 * ontology api 层取数契约测试（双层取数 bug 扫除回归）
 *
 * 心智模型：apiClient 响应拦截器 `(r) => r.data` 已解包一层，
 * await apiClient.get(...) 的结果就是 HTTP body。因此：
 * - OM 工厂列表（body = {data, paging}）→ 读 .data
 * - 信封端点（body = {code, data: payload}）→ 读 .data
 * - 裸体端点（body 即实体/值/字符串）→ 直接用 body
 * mock 一律返回「拦截器解包后的 body」。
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
import { getTable, listTables } from "@/ontology/api/catalog/assets";
import { getPipelineLog, listPipelineStatus } from "@/ontology/api/catalog/pipeline";
import {
  recommendations,
  semanticSearch,
  similarEntities,
  termSuggestions,
} from "@/ontology/api/catalog/rdf-search";
import { searchQuery } from "@/ontology/api/catalog/search";
import {
  getLatestKpiResult,
  getSubscriptionStatus,
  listEventSubscriptions,
  listIncidents,
  listSubscriptionEvents,
} from "@/ontology/api/catalog/subdomains";
import { listClassifications } from "@/ontology/api/governance/classification";
import { listGlossaries } from "@/ontology/api/governance/glossary";
import { getInsightsOverview, getLatestTestCaseResult } from "@/ontology/api/quality/quality";
import {
  getLatestTableProfile,
  getSampleData,
  listQueries,
  listTableProfiles,
} from "@/ontology/api/shared/entityDataPlane";
import { getEntityByName, listEntities, upsertEntity } from "@/ontology/api/shared/entityEngine";

const mocked = vi.mocked(apiClient, true);

describe("ontology api 取数契约（拦截器解包语义）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("OM 工厂列表：body {data, paging} 读 .data", async () => {
    const row = { id: "g1", fullyQualifiedName: "svc.db.schema.orders" };
    mocked.get.mockResolvedValue({ data: [row], paging: {} } as never);
    await expect(listGlossaries()).resolves.toEqual([row]);
    await expect(listClassifications()).resolves.toEqual([row]);
    await expect(listEventSubscriptions()).resolves.toEqual([row]);
    await expect(listEntities("tables")).resolves.toEqual([row]);
    await expect(listTables("svc.db.schema")).resolves.toEqual([row]);
  });

  it("裸实体端点：body 即实体（单层 .data 是反向 bug）", async () => {
    const entity = { id: "t1", name: "orders", fullyQualifiedName: "svc.db.schema.orders" };
    mocked.get.mockResolvedValue(entity as never);
    await expect(getTable("svc.db.schema.orders")).resolves.toEqual(entity);
    await expect(getEntityByName("tables", "orders")).resolves.toEqual(entity);
  });

  it("裸值端点：样本数据/画像/订阅状态直接用 body", async () => {
    mocked.get.mockResolvedValue({ columns: [{ name: "id" }], rows: [[1]] } as never);
    await expect(getSampleData("tables", "t1")).resolves.toEqual({
      columns: [{ name: "id" }],
      rows: [[1]],
    });
    const profile = { profiledAt: "2026-09-27", columnName: "id" };
    mocked.get.mockResolvedValue(profile as never);
    await expect(getLatestTableProfile("svc.db.schema.orders")).resolves.toEqual(profile);
    const status = { processedCount: 3 };
    mocked.get.mockResolvedValue(status as never);
    await expect(getSubscriptionStatus("s1")).resolves.toEqual(status);
  });

  it("信封端点：body {code, data} 读 .data", async () => {
    const payload = { result: { status: "Success" } };
    mocked.get.mockResolvedValue({ code: 200, data: payload } as never);
    await expect(getLatestTestCaseResult("svc.db.schema.orders.c1")).resolves.toEqual(payload);
    const overview = { totalAssets: 10 };
    mocked.get.mockResolvedValue(overview as never);
    await expect(getInsightsOverview()).resolves.toEqual(overview);
  });

  it("信封子资源：events/incidents/kpiResult 读 .data 再取内层键", async () => {
    mocked.get.mockResolvedValue({ code: 200, data: { events: [{ id: "e1" }] } } as never);
    await expect(listSubscriptionEvents("s1", "processedEvents")).resolves.toEqual([{ id: "e1" }]);
    mocked.get.mockResolvedValue({
      code: 200,
      data: { incidents: [{ id: "i1" }], count: 1 },
    } as never);
    await expect(listIncidents()).resolves.toEqual([{ id: "i1" }]);
    mocked.get.mockResolvedValue({ code: 200, data: { value: 7, metTarget: true } } as never);
    await expect(getLatestKpiResult("k1")).resolves.toEqual({ value: 7, metTarget: true });
  });

  it("search/query：整体返回 {data, paging, facets}", async () => {
    const body = {
      data: [{ id: "h1" }],
      paging: {},
      facets: { entityType: [], tag: [] },
    };
    mocked.post.mockResolvedValue(body as never);
    await expect(searchQuery({ q: "orders" })).resolves.toEqual(body);
  });

  it("数据面列表：profiles/queries 读 .data", async () => {
    mocked.get.mockResolvedValue({ data: [{ columnName: "id" }], paging: {} } as never);
    await expect(listTableProfiles("svc.db.schema.orders")).resolves.toEqual([
      { columnName: "id" },
    ]);
    await expect(listQueries()).resolves.toEqual([{ columnName: "id" }]);
  });

  it("纯文本日志：字符串体直读（transformResponse 已禁 JSON 解析）", async () => {
    mocked.get.mockResolvedValue("2026-09-27 run started" as never);
    await expect(getPipelineLog("fqn", "run1")).resolves.toBe("2026-09-27 run started");
  });

  it("运维列表：pipelineStatus 读 .data", async () => {
    mocked.get.mockResolvedValue({ data: [{ runId: "r1" }] } as never);
    await expect(listPipelineStatus("fqn")).resolves.toEqual([{ runId: "r1" }]);
  });

  it("C7 语义检索三端点：裸 body 直读（data/total 顶层键，禁双层取数）", async () => {
    const hit = {
      entityType: "table",
      id: "t1",
      name: "orders",
      fullyQualifiedName: "svc.db.schema.orders",
    };
    mocked.get.mockResolvedValue({ data: [hit], total: 1, paging: {} } as never);
    await expect(semanticSearch({ q: "订单" })).resolves.toEqual({
      data: [hit],
      total: 1,
      paging: {},
    });
    mocked.get.mockResolvedValue({ data: [hit], total: 1, vectorReady: true } as never);
    await expect(similarEntities("table", "t1")).resolves.toEqual({
      data: [hit],
      total: 1,
      vectorReady: true,
    });
    mocked.get.mockResolvedValue({ data: [], total: 0 } as never);
    await expect(recommendations("u1")).resolves.toEqual({ data: [], total: 0 });
  });

  it("C14 术语建议与 upsert 绑定通道：建议裸 body 直读，upsert 返回实体体", async () => {
    const suggestion = {
      id: "term-1",
      name: "客户",
      fullyQualifiedName: "gls.客户",
      score: 0.85,
      reasons: ["语义相似", "同域"],
    };
    mocked.get.mockResolvedValue({ data: [suggestion], total: 1, vectorReady: true } as never);
    await expect(termSuggestions("table", "t1")).resolves.toEqual({
      data: [suggestion],
      total: 1,
      vectorReady: true,
    });
    expect(mocked.get).toHaveBeenCalledWith(
      "/ontology/api/v1/rdf/search/termSuggestions/table/t1",
      { params: { limit: 10 } }
    );

    const entity = { id: "t1", name: "orders", fullyQualifiedName: "svc.orders" };
    mocked.put.mockResolvedValue(entity as never);
    const body = { name: "orders", fullyQualifiedName: "svc.orders", tags: [] };
    await expect(upsertEntity("tables", body)).resolves.toEqual(entity);
    expect(mocked.put).toHaveBeenCalledWith("/ontology/api/v1/tables", body);
  });
});
