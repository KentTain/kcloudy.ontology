import { request } from "../metadata-client";
import type {
  GlossaryTermRelationSettings,
  GlossaryTermRelationSettingsResponse,
  SecurityConfiguration,
  SettingsDynamicMenuItem,
  SettingsDynamicMenuResponse,
} from "../schemas";

const API_PREFIX = "/api/v1";

export const settings = {
  listApplications: () =>
    request<SettingsDynamicMenuResponse | SettingsDynamicMenuItem[]>(`${API_PREFIX}/apps`),
  getSecurityConfiguration: () =>
    request<SecurityConfiguration>(`${API_PREFIX}/system/security/config`),
  getGlossaryTermRelationSettings: async () => {
    const response = await request<GlossaryTermRelationSettingsResponse>(
      `${API_PREFIX}/system/settings/glossaryTermRelationSettings`
    );

    return response.config_value ?? { relationTypes: [] };
  },
  getRelationTypeUsageCounts: () =>
    request<Record<string, number>>(`${API_PREFIX}/glossaryTerms/relationTypes/usage`),
  updateGlossaryTermRelationSettings: (settings: GlossaryTermRelationSettings) =>
    request<unknown>(`${API_PREFIX}/system/settings`, {
      body: JSON.stringify({
        config_type: "glossaryTermRelationSettings",
        config_value: settings,
      }),
      method: "PUT",
    }),
};
