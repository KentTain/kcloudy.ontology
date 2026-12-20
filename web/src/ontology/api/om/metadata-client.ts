import { DEFAULT_TENANT_ID } from "@/framework/constants/tenant";
import type { Success } from "./schemas";

/**
 * Metadata（OM 契约）请求客户端——自 Alon kbhub 移植。
 *
 * 与 `@/framework/api/client`（axios、信封解包）隔离的 fetch 实现，保留 OM 协议行为：
 * query 序列化、特殊 Content-Type（json-patch/yaml/turtle）、FormData、空/204/文本响应
 * 三态解析、AbortSignal、`auth:false` 免认证探测。基址 `/api/ontology` + OM 路径
 * `/api/v1/...`，经 vite 代理去 `/api` 前缀后命中后端 `/ontology/api/v1/...`。
 */

/** Metadata API 基址（vite 代理 /api → 后端，去前缀后为 /ontology/api/v1/...）。 */
const API_BASE_URL = "/api/ontology";

/** Metadata 请求的认证和未授权处理选项。 */
interface MetadataRequestOptions {
  auth?: boolean;
  handleUnauthorized?: boolean;
}

/** Metadata 后端返回的请求错误。 */
export class MetadataApiError extends Error {
  data: unknown;
  response: Response;
  status: number;

  constructor(response: Response, data: unknown) {
    const message = getErrorMessage(data) || `请求失败: ${response.status}`;
    super(message);
    this.name = "MetadataApiError";
    this.status = response.status;
    this.data = data;
    this.response = response;
  }
}

/** 从 Metadata 错误响应中提取可展示信息。 */
function getErrorMessage(data: unknown): string | undefined {
  if (!data || typeof data !== "object") return undefined;

  const record = data as Record<string, unknown>;
  const message = record.message ?? record.errorMessage ?? record.error;
  return typeof message === "string" ? message : undefined;
}

/** 拼接 Metadata API URL，保留绝对 URL 直通行为。 */
function buildUrl(url: string): string {
  if (/^https?:\/\//i.test(url)) return url;

  const baseUrl = API_BASE_URL.replace(/\/$/, "");
  const normalizedUrl = url.startsWith("/") ? url : `/${url}`;
  return `${baseUrl}${normalizedUrl}`;
}

/** 读取 iam JWT（与 framework client 同源：localStorage "token"）。 */
function getToken(): string | null {
  return localStorage.getItem("token");
}

/** 读取租户上下文（与 framework client 同源：非 admin 请求恒注入，缺失回退默认租户）。 */
function getTenantId(): string {
  return localStorage.getItem("tenant_id") ?? DEFAULT_TENANT_ID;
}

/** 解析 JSON、文本和空响应。 */
async function parseResponse(response: Response): Promise<unknown> {
  const responseText = await response.text();
  if (!responseText) return undefined;

  try {
    return JSON.parse(responseText);
  } catch {
    return responseText;
  }
}

/**
 * 发送 Metadata 请求。
 * 每次请求都读取当前 iam token，不维护第二套 Metadata 会话状态。
 */
export async function metadataRequest<T>(
  url: string,
  init: RequestInit = {},
  options: MetadataRequestOptions = {}
): Promise<T> {
  const { auth = true, handleUnauthorized = auth } = options;
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (auth) {
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    headers.set("X-Tenant-Id", getTenantId());
  }

  const response = await fetch(buildUrl(url), {
    ...init,
    headers,
  });
  const data = await parseResponse(response);

  if (!response.ok) {
    if (handleUnauthorized && response.status === 401) {
      handleUnauthorizedResponse();
    }
    throw new MetadataApiError(response, data);
  }

  return data as T;
}

/** 将 Metadata 401 接入本项目登录失效流程（对齐 framework client 行为）。 */
function handleUnauthorizedResponse() {
  localStorage.removeItem("token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("tenant_id");
  if (!window.location.pathname.includes("/login")) {
    window.location.href = "/login";
  }
}

/** 发送 Metadata FormData 请求。 */
export async function metadataRequestForm<T>(
  url: string,
  formData: FormData,
  init: Omit<RequestInit, "body" | "method"> = {}
): Promise<T> {
  return metadataRequest<T>(url, {
    ...init,
    body: formData,
    method: "POST",
  });
}

/** 构造源 Metadata 测试使用的成功响应。 */
export function metadataOk<T>(data: T): Success<T> {
  return { data };
}

// 兼容源 Definition 的内部导入名称，业务公开入口仍为 metadataClient。
export {
  MetadataApiError as ApiError,
  metadataOk as ok,
  metadataRequest as request,
  metadataRequestForm as requestForm,
};
