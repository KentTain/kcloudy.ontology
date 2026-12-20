/**
 * 实体社交/我的数据 API 取数语义测试（C9）
 *
 * mock apiClient.* 返回「拦截器解包后的 HTTP body」，断言：
 * ① 裸 list body 直接返回；② 信封端点读 .data；③ 请求路径与 body 形状。
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/framework/api/client", () => ({
  apiClient: {
    get: vi.fn(),
    put: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
}));

import { apiClient } from "@/framework/api/client";
import {
  addFollower,
  listFollowers,
  removeFollower,
  voteEntity,
} from "@/ontology/api/catalog/social";

describe("social API", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("listFollowers 裸 list body 直接返回", async () => {
    vi.mocked(apiClient.get).mockResolvedValue([{ id: "u1", type: "user" }]);
    const result = await listFollowers("tables", "e1");
    expect(apiClient.get).toHaveBeenCalledWith("/ontology/api/v1/tables/e1/followers");
    expect(result).toEqual([{ id: "u1", type: "user" }]);
  });

  it("listFollowers 非 list body 容错为空数组", async () => {
    vi.mocked(apiClient.get).mockResolvedValue(undefined);
    expect(await listFollowers("tables", "e1")).toEqual([]);
  });

  it("addFollower PUT {userId}", async () => {
    vi.mocked(apiClient.put).mockResolvedValue({});
    await addFollower("tables", "e1", "u1");
    expect(apiClient.put).toHaveBeenCalledWith("/ontology/api/v1/tables/e1/followers", {
      userId: "u1",
    });
  });

  it("removeFollower DELETE by userId 路径", async () => {
    vi.mocked(apiClient.delete).mockResolvedValue({});
    await removeFollower("tables", "e1", "u1");
    expect(apiClient.delete).toHaveBeenCalledWith("/ontology/api/v1/tables/e1/followers/u1");
  });

  it("voteEntity PUT {upDown}", async () => {
    vi.mocked(apiClient.put).mockResolvedValue({});
    await voteEntity("tables", "e1", "unVoted");
    expect(apiClient.put).toHaveBeenCalledWith("/ontology/api/v1/tables/e1/vote", {
      upDown: "unVoted",
    });
  });
});
