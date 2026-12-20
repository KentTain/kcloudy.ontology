/**
 * 质量 C4 执行态 API 契约测试：execute 结果对象/执行摘要/basic 套件/logical 挂摘/失败样本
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
  createBasicTestSuite,
  executeTestCase,
  getExecutionSummary,
  getFailedRowsSample,
  listTestCases,
  listTestSuites,
  mountLogicalTestCases,
  removeLogicalTestCase,
} from "@/ontology/api/quality/quality";

const mocked = vi.mocked(apiClient, true);

describe("质量执行态 API 契约", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("executeTestCase 取信封 payload 为结果对象", async () => {
    // mock 语义 = 拦截器解包后的 HTTP body：{code, data: 结果}
    mocked.post.mockResolvedValue({
      code: 200,
      data: { testCaseStatus: "Success", testResultValue: 0 },
    } as never);
    const result = await executeTestCase("c1");
    expect(mocked.post).toHaveBeenCalledWith("/ontology/api/v1/testCases/c1/execute");
    expect(result).toEqual({ testCaseStatus: "Success", testResultValue: 0 });
  });

  it("getExecutionSummary 传 testSuiteId 查询参数并解包", async () => {
    mocked.get.mockResolvedValue({
      code: 200,
      data: { success: 2, failed: 1, aborted: 0, queued: 0, total: 3 },
    } as never);
    const summary = await getExecutionSummary("s1");
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/testSuites/executionSummary", {
      params: { testSuiteId: "s1" },
    });
    expect(summary).toEqual({ success: 2, failed: 1, aborted: 0, queued: 0, total: 3 });
  });

  it("createBasicTestSuite 以 basicEntityReference 为 body", async () => {
    mocked.post.mockResolvedValue({ code: 200, data: {} } as never);
    await createBasicTestSuite("pg.crm.public.orders");
    expect(mocked.post).toHaveBeenCalledWith("/ontology/api/v1/testSuites/basic", {
      basicEntityReference: "pg.crm.public.orders",
    });
  });

  it("mountLogicalTestCases bulk 传 testSuiteId 与 testCaseIds", async () => {
    mocked.put.mockResolvedValue({ code: 200, data: {} } as never);
    await mountLogicalTestCases("s1", ["c1", "c2"]);
    expect(mocked.put).toHaveBeenCalledWith("/ontology/api/v1/testCases/logicalTestCases/bulk", {
      testSuiteId: "s1",
      testCaseIds: ["c1", "c2"],
    });
  });

  it("removeLogicalTestCase 走 DELETE 路径参数", async () => {
    mocked.delete.mockResolvedValue({ code: 200, data: {} } as never);
    await removeLogicalTestCase("s1", "c1");
    expect(mocked.delete).toHaveBeenCalledWith("/ontology/api/v1/testCases/logicalTestCases/s1/c1");
  });

  it("getFailedRowsSample 响应体即 {columns, rows}", async () => {
    mocked.get.mockResolvedValue({
      columns: [{ name: "id" }],
      rows: [[7]],
    } as never);
    const sample = await getFailedRowsSample("c1");
    expect(mocked.get).toHaveBeenCalledWith("/ontology/api/v1/testCases/c1/failedRowsSample");
    expect(sample).toEqual({ columns: [{ name: "id" }], rows: [[7]] });
  });

  it("listTestSuites/listTestCases 取 OM 列表体 data 字段", async () => {
    mocked.get.mockResolvedValue({ data: [{ id: "s1" }], paging: {} } as never);
    const suites = await listTestSuites();
    expect(suites).toEqual([{ id: "s1" }]);
    const cases = await listTestCases();
    expect(cases).toEqual([{ id: "s1" }]);
  });
});
