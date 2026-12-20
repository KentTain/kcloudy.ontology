/**
 * 连接器台账 composable 与添加服务门禁单测：
 * statusFor 按 serviceType 小写映射台账项、接口失败静默降级 undefined；
 * isConnectorReady 与状态徽章同源（ledger ready/missing），Custom* 前缀恒可用、
 * 台账未覆盖视同就绪（与后端 require_connector 放行语义一致）。
 */

import { flushPromises } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
}));

vi.mock("@/framework/api/client", () => ({
  apiClient: { get: mocks.get },
}));

const LEDGER = [
  {
    name: "kafka",
    category: "messaging",
    extras: "kafka",
    status: "ready",
    missingDeps: [],
    installHint: "",
  },
  {
    name: "redpanda",
    category: "messaging",
    extras: "redpanda",
    status: "missing",
    missingDeps: ["redpanda"],
    installHint: "uv pip install redpanda",
  },
] as never;

async function loadLedgerModule() {
  vi.resetModules();
  return import("@/ontology/components/om/settings/services/use-connector-ledger");
}

describe("use-connector-ledger", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("statusFor 按 serviceType 小写映射台账项", async () => {
    mocks.get.mockResolvedValue({ data: LEDGER });
    const mod = await loadLedgerModule();
    mod.useConnectorLedger();
    await flushPromises();

    expect(mod.statusFor("Kafka")?.status).toBe("ready");
    expect(mod.statusFor("Redpanda")?.status).toBe("missing");
    expect(mod.statusFor("Redpanda")?.missingDeps).toEqual(["redpanda"]);
    expect(mod.statusFor("not-in-ledger")).toBeUndefined();
    expect(mod.statusFor(undefined)).toBeUndefined();
  });

  it("台账接口失败静默降级为空表，不阻塞调用方", async () => {
    mocks.get.mockRejectedValue(new Error("network down"));
    const mod = await loadLedgerModule();
    expect(() => mod.useConnectorLedger()).not.toThrow();
    await flushPromises();

    expect(mod.statusFor("Kafka")).toBeUndefined();
  });

  it("connectorNameForServiceType 统一小写并容错空值", async () => {
    const mod = await loadLedgerModule();
    expect(mod.connectorNameForServiceType("QlikSense")).toBe("qliksense");
    expect(mod.connectorNameForServiceType(" ElasticSearch ")).toBe("elasticsearch");
    expect(mod.connectorNameForServiceType("")).toBeUndefined();
    expect(mod.connectorNameForServiceType(undefined)).toBeUndefined();
  });
});

describe("isConnectorReady 添加服务门禁", async () => {
  const { isConnectorReady } = await import(
    "@/ontology/components/om/settings/services/use-connector-ledger"
  );

  it("台账 ready 放行、missing 拦截（与状态徽章同源）", () => {
    expect(isConnectorReady("Kafka", LEDGER as never)).toBe(true);
    expect(isConnectorReady("Redpanda", LEDGER as never)).toBe(false);
    expect(
      isConnectorReady("postgres", [
        {
          name: "postgres",
          category: "database",
          extras: "postgres",
          status: "ready",
          missingDeps: [],
          installHint: "",
        },
      ] as never)
    ).toBe(true);
  });

  it("台账未覆盖的类型视同就绪（与后端 require_connector 放行语义一致）", () => {
    expect(isConnectorReady("Kinesis", LEDGER as never)).toBe(true);
    expect(isConnectorReady("Superset", LEDGER as never)).toBe(true);
  });

  it("Custom 前缀恒可用（通用兜底）", () => {
    expect(isConnectorReady("CustomMessaging", LEDGER as never)).toBe(true);
    expect(isConnectorReady("CustomStorage", LEDGER as never)).toBe(true);
  });

  it("空类型不放行", () => {
    expect(isConnectorReady("", LEDGER as never)).toBe(false);
    expect(isConnectorReady("  ", LEDGER as never)).toBe(false);
    expect(isConnectorReady(undefined, LEDGER as never)).toBe(false);
  });
});
