/**
 * JSON 深度 diff 工具单元测试（P2 任务 6.4）
 */

import { describe, expect, it } from "vitest";

import { diffSnapshots } from "@/ontology/utils/jsonDiff";

describe("diffSnapshots", () => {
  it("标量变更标记 changed 并保留前后值", () => {
    const { payload } = diffSnapshots({ description: "旧描述" }, { description: "新描述" });
    expect(payload).toHaveLength(1);
    expect(payload[0].status).toBe("changed");
    expect(payload[0].before).toBe("旧描述");
    expect(payload[0].after).toBe("新描述");
  });

  it("新增字段（before 无 after 有）标记 added", () => {
    const { payload } = diffSnapshots({}, { tags: ["PII"] });
    expect(payload[0].status).toBe("added");
    expect(payload[0].after).toEqual(["PII"]);
    expect(payload[0].before).toBeUndefined();
  });

  it("删除字段（before 有 after 无）标记 removed", () => {
    const { payload } = diffSnapshots({ deprecated: true }, {});
    expect(payload[0].status).toBe("removed");
    expect(payload[0].before).toBe(true);
    expect(payload[0].after).toBeUndefined();
  });

  it("嵌套对象递归产生子节点路径，父节点收敛为 changed", () => {
    const { payload } = diffSnapshots(
      { votes: { upVotes: 1, downVotes: 0 } },
      { votes: { upVotes: 2, downVotes: 0 } }
    );
    expect(payload).toHaveLength(1);
    const votes = payload[0];
    expect(votes.status).toBe("changed");
    expect(votes.children).toHaveLength(2);
    const up = votes.children!.find((child) => child.key === "upVotes");
    expect(up!.path).toBe("votes.upVotes");
    expect(up!.status).toBe("changed");
    expect(up!.before).toBe(1);
    expect(up!.after).toBe(2);
  });

  it("嵌套对象全一致时父节点为 unchanged", () => {
    const { payload } = diffSnapshots(
      { owner: { id: "u1", name: "张三" } },
      { owner: { id: "u1", name: "张三" } }
    );
    expect(payload[0].status).toBe("unchanged");
  });

  it("核心列与 payload 分桶（entityId/name/fullyQualifiedName/version 入 core）", () => {
    const before = {
      entityId: "e1",
      name: "orders",
      fullyQualifiedName: "svc.db.orders",
      version: 1,
      description: "x",
    };
    const after = { ...before, version: 2 };
    const { core, payload } = diffSnapshots(before, after);
    expect(core.map((node) => node.key).sort()).toEqual([
      "entityId",
      "fullyQualifiedName",
      "name",
      "version",
    ]);
    expect(payload.map((node) => node.key)).toEqual(["description"]);
    const version = core.find((node) => node.key === "version");
    expect(version!.status).toBe("changed");
    expect(version!.after).toBe(2);
  });

  it("两份相同快照全部 unchanged", () => {
    const snapshot = { name: "orders", version: 1, description: "d" };
    const { core, payload } = diffSnapshots(snapshot, { ...snapshot });
    expect([...core, ...payload].every((node) => node.status === "unchanged")).toBe(true);
  });

  it("结果按变更优先排序（changed → added → removed → unchanged）", () => {
    const before = { removedKey: 1, unchangedKey: 2, changedKey: 3 };
    const after = { addedKey: 9, unchangedKey: 2, changedKey: 4 };
    const { payload } = diffSnapshots(before, after);
    expect(payload.map((node) => node.status)).toEqual([
      "changed",
      "added",
      "removed",
      "unchanged",
    ]);
  });
});
