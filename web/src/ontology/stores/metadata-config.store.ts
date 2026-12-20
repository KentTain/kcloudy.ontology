import { defineStore } from "pinia";

import type { AuthenticationConfiguration } from "@/ontology/api/om";

/** Metadata 后端能力配置状态。 */
interface MetadataConfigState {
  authConfig?: AuthenticationConfiguration;
  isInitialized: boolean;
  loadingPromise?: Promise<void>;
}

/**
 * 构造兜底认证配置。
 * 本项目后端无 `/system/config/auth` 面（降级台账 D3），用户域页面已随 D1
 * 排除——恒用桩值，不再发起 404 请求。
 */
function fallbackAuthConfig(): AuthenticationConfiguration {
  return {
    enableAutoRedirect: false,
    enableSelfSignup: true,
    provider: "basic",
    providerName: "OpenMetadata",
  };
}

const useMetadataConfigState = defineStore("metadata-config", {
  actions: {
    /** 按需初始化（桩值直给，无网络请求）。 */
    async fetchAuthConfig() {
      this.authConfig = fallbackAuthConfig();
      this.isInitialized = true;
    },
  },
  state: (): MetadataConfigState => ({
    authConfig: undefined,
    isInitialized: false,
    loadingPromise: undefined,
  }),
});

/** 获取 Metadata 配置 Store，并在首次使用时加载后端能力配置。 */
export function useMetadataConfigStore() {
  const store = useMetadataConfigState();
  void store.fetchAuthConfig();
  return store;
}
