/**
 * 连接身份判定（connection-identity）：同端点+库级标识视为同一连接，
 * 凭据与过滤规则不参与；无法提取身份的连接器返回 null（跳过查重）。
 */

import { describe, expect, it } from "vitest";
import { connectionIdentity } from "@/ontology/components/om/settings/services/connection-identity";

describe("connectionIdentity 连接身份判定", () => {
  it("数据库：同 hostPort+库名视为同一连接，凭据与过滤规则不影响", () => {
    const a = {
      hostPort: "10.0.0.1:5432",
      database: "analytics",
      username: "reader",
      password: "x",
    };
    const b = {
      hostPort: "10.0.0.1:5432",
      database: "analytics",
      username: "writer",
      password: "y",
      databaseFilterPattern: { includes: ["prod_*"] },
    };

    expect(connectionIdentity("Postgres", a)).toBe(connectionIdentity("Postgres", b));
  });

  it("数据库：端口或库名不同则身份不同", () => {
    const base = { hostPort: "10.0.0.1:5432", database: "analytics" };

    expect(connectionIdentity("Postgres", base)).not.toBe(
      connectionIdentity("Postgres", { ...base, hostPort: "10.0.0.1:5433" })
    );
    expect(connectionIdentity("Postgres", base)).not.toBe(
      connectionIdentity("Postgres", { ...base, database: "warehouse" })
    );
  });

  it("hostPort 归一化：忽略协议、大小写与尾斜杠", () => {
    const a = { hostPort: "HTTPS://Metabase.Example.com:3000/" };
    const b = { hostPort: "metabase.example.com:3000" };

    expect(connectionIdentity("Metabase", a)).toBe(connectionIdentity("Metabase", b));
  });

  it("mysql 用 databaseName 作为库级标识", () => {
    const a = { hostPort: "db.local:3306", databaseName: "Orders" };
    const b = { hostPort: "db.local:3306", databaseName: "orders" };

    expect(connectionIdentity("Mysql", a)).toBe(connectionIdentity("Mysql", b));
    expect(connectionIdentity("Mysql", { ...a, databaseName: "payments" })).not.toBe(
      connectionIdentity("Mysql", a)
    );
  });

  it("雪花：account+库名构成身份（无 hostPort）", () => {
    const a = { account: "xyz1234.us-east-1", database: "raw" };
    const b = { account: "XYZ1234.US-EAST-1", database: "RAW" };

    expect(connectionIdentity("Snowflake", a)).toBe(connectionIdentity("Snowflake", b));
    expect(connectionIdentity("Snowflake", { ...a, database: "mart" })).not.toBe(
      connectionIdentity("Snowflake", a)
    );
  });

  it("kafka bootstrapServers 按主机集合语义（顺序与空格不敏感）", () => {
    const a = { bootstrapServers: "b:9092, a:9092" };
    const b = { bootstrapServers: "a:9092,b:9092" };

    expect(connectionIdentity("Kafka", a)).toBe(connectionIdentity("Kafka", b));
    expect(connectionIdentity("Kafka", { bootstrapServers: "a:9092" })).not.toBe(
      connectionIdentity("Kafka", a)
    );
  });

  it("sftp 用 host+port 分离字段", () => {
    const a = { host: "files.example.com", port: 22 };
    const b = { host: "FILES.EXAMPLE.COM", port: "22" };

    expect(connectionIdentity("Sftp", a)).toBe(connectionIdentity("Sftp", b));
    expect(connectionIdentity("Sftp", { ...a, port: 2222 })).not.toBe(
      connectionIdentity("Sftp", a)
    );
  });

  it("s3 桶名集合语义且区域参与身份", () => {
    const a = { bucketNames: ["raw", "logs"], awsConfig: { awsRegion: "us-east-1" } };
    const b = { bucketNames: ["logs", "raw"], awsConfig: { awsRegion: "US-EAST-1" } };

    expect(connectionIdentity("S3", a)).toBe(connectionIdentity("S3", b));
    expect(connectionIdentity("S3", { ...a, awsConfig: { awsRegion: "cn-north-1" } })).not.toBe(
      connectionIdentity("S3", a)
    );
  });

  it("同端点不同 serviceType 视为不同连接", () => {
    const config = { hostPort: "shared.local:8080" };

    expect(connectionIdentity("Superset", config)).not.toBe(connectionIdentity("Airflow", config));
  });

  it("Custom 连接器与仅凭据型无法判定，返回 null", () => {
    expect(connectionIdentity("CustomDatabase", { connectionOptions: { a: "b" } })).toBeNull();
    expect(connectionIdentity("Kinesis", { awsConfig: { awsRegion: "us-east-1" } })).toBeNull();
    expect(connectionIdentity(undefined, { hostPort: "h:1" })).toBeNull();
  });
});
