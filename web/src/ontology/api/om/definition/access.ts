import { request } from "../metadata-client";

const API_PREFIX = "/api/v1";

/** 权限评估请求（OM Permission 契约：操作 + 资源 + 用户） */
export interface EvaluatePermissionRequest {
  operation: string;
  resource: string;
  /** 资源 id（实体详情加载前调用方可能传入 undefined） */
  resourceId?: string;
  user: string;
}

/** 权限评估结果 */
export interface EvaluatePermissionResult {
  allowed: boolean;
}

/** access 域（OM /api/v1/permissions 权限评估；此前未迁，页面直接消费） */
export const access = {
  evaluatePermission: (body: EvaluatePermissionRequest, options?: { signal?: AbortSignal }) =>
    request<EvaluatePermissionResult>(`${API_PREFIX}/permissions/evaluate`, {
      body: JSON.stringify(body),
      method: "POST",
      signal: options?.signal,
    }),
};
