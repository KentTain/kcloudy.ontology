/**
 * 连接库类型注册表单测：节点编解码、资产链推导、类型配置派生
 */

import { describe, expect, it } from "vitest";

import {
  assetChainParent,
  assetChainStep,
  connectionTypeConfig,
  connectionTypeConfigs,
  encodeConnectionNode,
  parseConnectionNode,
} from "@/ontology/components/om/settings/services/connection-type-registry";
import { serviceCategoryOptions } from "@/ontology/components/om/settings/services/services-options";

describe("连接库类型注册表", () => {
  it("类型注册表 = 全量选项剔除 security（无 securityService 实体面）", () => {
    expect(connectionTypeConfigs).toHaveLength(serviceCategoryOptions.length - 1);
    expect(connectionTypeConfigs.some((config) => config.tab === "security")).toBe(false);
    expect(connectionTypeConfigs.some((config) => config.tab === "databases")).toBe(true);
  });

  it("数据观测不可新增（无服务集合），其余类型可新增", () => {
    expect(connectionTypeConfig("data-observability")?.addable).toBe(false);
    expect(connectionTypeConfig("databases")?.addable).toBe(true);
    expect(connectionTypeConfig("databases")?.serviceCategory).toBe("databaseServices");
  });

  it("数据库类型登记全链资产链，其余类型按二期登记", () => {
    expect(connectionTypeConfig("databases")?.assetChain.map((step) => step.entityType)).toEqual([
      "database",
      "databaseSchema",
      "table",
    ]);
    expect(connectionTypeConfig("messaging")?.assetChain.map((step) => step.entityType)).toEqual([
      "topic",
    ]);
    // chart 父容器建模为 service，不构成 dashboard 子层——链收敛单层
    expect(connectionTypeConfig("dashboards")?.assetChain.map((step) => step.entityType)).toEqual([
      "dashboard",
    ]);
    expect(connectionTypeConfig("api")?.assetChain.map((step) => step.entityType)).toEqual([
      "apiCollection",
      "apiEndpoint",
    ]);
    expect(connectionTypeConfig("drives")?.assetChain.map((step) => step.entityType)).toEqual([
      "directory",
      "file",
    ]);
    // mlmodel 详情路由沿用 mlModel 口径
    expect(connectionTypeConfig("ml-models")?.assetChain[0]).toMatchObject({
      entityType: "mlmodel",
      detailType: "mlModel",
    });
    // 元数据（同步通道）与数据观测（无服务）为空链
    expect(connectionTypeConfig("metadata")?.assetChain).toEqual([]);
    expect(connectionTypeConfig("data-observability")?.assetChain).toEqual([]);
  });

  it("节点编码 kind::value 形态", () => {
    expect(encodeConnectionNode("type", "databases")).toBe("type::databases");
    expect(encodeConnectionNode("service", "hr-pg")).toBe("service::hr-pg");
    expect(encodeConnectionNode("table", "pg.shop.public.orders")).toBe(
      "table::pg.shop.public.orders"
    );
  });

  it("节点解析往返一致", () => {
    expect(parseConnectionNode("type::databases")).toEqual({ kind: "type", tab: "databases" });
    expect(parseConnectionNode("service::hr-pg")).toEqual({
      kind: "service",
      fqn: "hr-pg",
      entityType: undefined,
    });
    expect(parseConnectionNode("database::pg.shop")).toEqual({
      kind: "database",
      fqn: "pg.shop",
      entityType: "database",
    });
    expect(parseConnectionNode("table::pg.shop.public.orders")).toEqual({
      kind: "table",
      fqn: "pg.shop.public.orders",
      entityType: "table",
    });
  });

  it("非法节点参数返回 undefined", () => {
    expect(parseConnectionNode(undefined)).toBeUndefined();
    expect(parseConnectionNode("")).toBeUndefined();
    expect(parseConnectionNode("no-separator")).toBeUndefined();
    expect(parseConnectionNode("::empty-value")).toBeUndefined();
    expect(parseConnectionNode("type::not-a-type")).toBeUndefined();
    expect(parseConnectionNode("unknownKind::x")).toBeUndefined();
    expect(parseConnectionNode("type::")).toBeUndefined();
  });

  it("FQN 含点号不被 kind 分隔符截断（分隔符取首个 ::）", () => {
    expect(parseConnectionNode("table::svc.db.schema.tbl")?.fqn).toBe("svc.db.schema.tbl");
  });

  it("资产链步与父参数推导", () => {
    expect(assetChainStep("database")?.collection).toBe("databases");
    expect(assetChainStep("databaseSchema")?.collection).toBe("databaseSchemas");
    expect(assetChainStep("table")?.collection).toBe("tables");
    expect(assetChainStep("topic")?.collection).toBe("topics");
    expect(assetChainStep("nonexistent")).toBeUndefined();

    expect(assetChainParent("database")).toEqual({ parentEntityType: null });
    expect(assetChainParent("databaseSchema")?.parentEntityType).toBe("database");
    expect(assetChainParent("table")?.parentEntityType).toBe("databaseSchema");
    expect(assetChainParent("apiEndpoint")?.parentEntityType).toBe("apiCollection");
    expect(assetChainParent("file")?.parentEntityType).toBe("directory");
    expect(assetChainParent("topic")?.parentEntityType).toBeNull();
    // chart 不入树链（父容器建模为 service）
    expect(assetChainParent("chart")).toBeUndefined();
    expect(assetChainParent("service")).toBeUndefined();
  });

  it("?node= 资产 kind 全类型可解析（多类型链派生）", () => {
    expect(parseConnectionNode("topic::kafka_prod.orders_topic")).toEqual({
      kind: "topic",
      fqn: "kafka_prod.orders_topic",
      entityType: "topic",
    });
    expect(parseConnectionNode("dashboard::superset.sales")).toEqual({
      kind: "dashboard",
      fqn: "superset.sales",
      entityType: "dashboard",
    });
    expect(parseConnectionNode("directory::sftp.docs")?.kind).toBe("directory");
  });
});
