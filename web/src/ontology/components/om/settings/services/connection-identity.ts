/**
 * 服务连接身份：同 serviceType 下「端点 + 库级标识」相同即视为同一连接。
 *
 * - 凭据（password/token/credentials 等）与过滤规则不参与比对——同端点换账号
 *   或换过滤范围仍算同一连接；
 * - 端点/库级字段按连接器 schema 的实际字段名归集（hostPort 系、云端型
 *   account/project/bucket 系、kafka bootstrapServers、sftp host+port 等）；
 * - 提取不到可靠身份（Custom 族、仅凭据型云服务）返回 null，调用方跳过查重。
 */

/** 端点候选字段（按优先级取第一个非空） */
const ENDPOINT_FIELDS = [
  "hostPort",
  "bootstrapServers",
  "trackingUri",
  "registryUri",
  "account",
  "instanceDomain",
  "billingProjectId",
  "projectId",
  "organizationId",
  "driveId",
  "docURL",
  "apiURL",
];

/** 库级标识候选字段（databaseSchema 属过滤粒度，不参与） */
const SCOPE_FIELDS = [
  "database",
  "databaseName",
  "catalog",
  "bucketName",
  "bucketNames",
  "bucket",
  "catalogId",
];

function normalizeValue(value: unknown): string {
  if (Array.isArray(value)) {
    return value
      .map((item) => normalizeValue(item))
      .filter(Boolean)
      .sort()
      .join(",");
  }
  const raw = String(value ?? "")
    .trim()
    .toLowerCase();
  if (!raw) {
    return "";
  }
  // 逗号列表（bootstrapServers 多主机）按集合口径排序
  if (raw.includes(",") && !raw.includes("://")) {
    return normalizeValue(raw.split(","));
  }
  // 去协议前缀与尾斜杠，host:port 原样保留
  return raw.replace(/^[a-z][a-z0-9+.-]*:\/\//, "").replace(/\/+$/, "");
}

function pickEndpoint(config: Record<string, unknown>): string {
  for (const key of ENDPOINT_FIELDS) {
    const endpoint = normalizeValue(config[key]);
    if (endpoint) {
      return endpoint;
    }
  }
  // sftp/dagster 等 host 与 port 分离的字段形态
  const host = normalizeValue(config.host);
  if (!host) {
    return "";
  }
  const port = String(config.port ?? "").trim();
  return port ? `${host}:${port}` : host;
}

function pickScope(config: Record<string, unknown>): string {
  for (const key of SCOPE_FIELDS) {
    const scope = normalizeValue(config[key]);
    if (scope) {
      return scope;
    }
  }
  return "";
}

export function connectionIdentity(
  serviceType: string | undefined,
  config: Record<string, unknown> | null | undefined
): string | null {
  if (!config || !serviceType || /^custom/i.test(serviceType)) {
    return null;
  }
  const endpoint = pickEndpoint(config);
  const scope = pickScope(config);
  if (!endpoint && !scope) {
    return null;
  }
  const awsConfig = config.awsConfig;
  const region =
    awsConfig && typeof awsConfig === "object"
      ? normalizeValue((awsConfig as Record<string, unknown>).awsRegion)
      : "";
  return [serviceType.toLowerCase(), endpoint, scope, region].join("|");
}
