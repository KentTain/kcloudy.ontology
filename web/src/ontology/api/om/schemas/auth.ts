/** Metadata 认证配置（OM /system/config/auth 契约形状；本项目桩值消费，D3 降级台账）。 */
export interface AuthenticationConfiguration {
  provider?: string;
  providerName?: string;
  enableAutoRedirect?: boolean;
  enableSelfSignup?: boolean;
  secureAdminUsers?: boolean;
  providers?: Array<{ provider?: string }>;
  callbackUrl?: string;
  webAuthConfig?: Record<string, unknown>;
  samlConfiguration?: Record<string, unknown>;
  jwtPrincipalClaims?: string[];
  oidcConfiguration?: Record<string, unknown>;
}
