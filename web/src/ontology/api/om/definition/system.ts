import { request } from "../metadata-client";
import type { AuthenticationConfiguration, ResourceFeatureLimitResponse } from "../schemas";

const API_PREFIX = "/api/v1";

export const system = {
  getAuthConfig: () => request<AuthenticationConfiguration>(`${API_PREFIX}/system/config/auth`),
  getResourceFeatureLimit: (
    resource: string,
    params: { cache?: boolean } = {},
    options: { signal?: AbortSignal } = {}
  ) => {
    const query = new URLSearchParams();
    if (params.cache !== undefined) {
      query.set("cache", String(params.cache));
    }
    const suffix = query.size ? `?${query.toString()}` : "";
    return request<ResourceFeatureLimitResponse>(
      `${API_PREFIX}/limits/features/${encodeURIComponent(resource)}${suffix}`,
      {
        ...(options.signal ? { signal: options.signal } : {}),
      }
    );
  },
};
