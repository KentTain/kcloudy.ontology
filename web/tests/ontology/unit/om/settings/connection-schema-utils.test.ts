/**
 * 连接 schema 工具：title 中文 label 映射 + 基本/高级配置分组。
 * 需求：编辑连接表单 label 中文化；配置项多的连接器分基本配置（必填平铺）
 * 与高级配置（选填，默认折叠）。
 */

import { describe, expect, it } from "vitest";
import { connectionLabelZh } from "@/ontology/components/om/settings/services/connection-label-zh";
import {
  type ConnectionSchemaField,
  getConnectionSchemaFields,
  schemaToFields,
  splitBasicAdvancedFields,
} from "@/ontology/components/om/settings/services/connection-schema-utils";

describe("connectionLabelZh 中文映射", () => {
  it("命中返回中文，未命中返回 undefined", () => {
    expect(connectionLabelZh("Username")).toBe("用户名");
    expect(connectionLabelZh("Host and Port")).toBe("主机和端口");
    expect(connectionLabelZh("Basic Auth")).toBe("基础认证");
    expect(connectionLabelZh("未收录的长尾字段")).toBeUndefined();
    expect(connectionLabelZh(undefined)).toBeUndefined();
  });
});

describe("schemaToFields 中文 label", () => {
  it("真实 Postgres schema：label 走中文映射、oneOf 选项中文化", () => {
    const fields = getConnectionSchemaFields("databaseServices", "Postgres");
    const byKey = new Map(fields.map((field) => [field.key, field]));

    expect(byKey.get("username")?.label).toBe("用户名");
    expect(byKey.get("hostPort")?.label).toBe("主机和端口");
    expect(byKey.get("database")?.label).toBe("数据库");
    expect(byKey.get("sslMode")?.label).toBe("SSL 模式");
    expect(byKey.get("connectionOptions")?.label).toBe("连接选项");

    // oneOf 类型选择器选项中文化（认证配置类型）
    const authType = byKey.get("authType");
    const optionLabels = authType?.oneOfOptions?.map((option) => option.label) ?? [];
    expect(optionLabels).toContain("基础认证");
    expect(optionLabels).toContain("IAM 认证配置");
  });

  it("未命中映射的字段回退 schema title 原文", () => {
    const fields = schemaToFields({
      properties: {
        custom: { title: "Custom Long Tail Field", type: "string" },
      },
    });
    expect(fields[0]?.label).toBe("Custom Long Tail Field");
  });
});

describe("splitBasicAdvancedFields 基本/高级分组", () => {
  it("顶层必填入基本配置、选填入高级配置", () => {
    const fields = [
      { key: "a", required: true },
      { key: "b", required: false },
      { key: "c", required: true },
      { key: "d", required: false },
    ] as unknown as ConnectionSchemaField[];
    const { advanced, basic } = splitBasicAdvancedFields(fields);
    expect(basic.map((field) => field.key)).toEqual(["a", "c"]);
    expect(advanced.map((field) => field.key)).toEqual(["b", "d"]);
  });

  it("extraBasicKeys 将指定选填字段补入基本配置", () => {
    const fields = [
      { key: "a", required: true },
      { key: "b", required: false },
    ] as unknown as ConnectionSchemaField[];
    const { advanced, basic } = splitBasicAdvancedFields(fields, ["b"]);
    expect(basic.map((field) => field.key)).toEqual(["a", "b"]);
    expect(advanced).toEqual([]);
  });

  it("Postgres schema（数据库服务）：required + 连接协议/认证配置为基本，其余进高级", () => {
    const fields = getConnectionSchemaFields("databaseServices", "Postgres");
    const { advanced, basic } = splitBasicAdvancedFields(fields, ["scheme", "authType"]);
    expect(basic.map((field) => field.key).sort()).toEqual([
      "authType",
      "database",
      "hostPort",
      "scheme",
      "username",
    ]);
    expect(advanced.map((field) => field.key)).toContain("sslConfig");
    expect(advanced.map((field) => field.key)).toContain("connectionOptions");
    // 认证配置类型不落高级区（其内含密码子字段）
    expect(advanced.map((field) => field.key)).not.toContain("authType");
  });
});
