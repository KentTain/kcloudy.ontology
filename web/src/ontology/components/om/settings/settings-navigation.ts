/**
 * OM 设置域导航残留（2026-11-02 配置中心归一改造清理）：
 * settingsMenu/分类查找/面包屑工具随配置中心退役删除，本文件仅保留
 * OM 管理员投影判定（详情页权限门禁 10+ 处消费）。
 */

import type { OpenMetadataUser } from "@/ontology/api/om";

export function isAdminUser(user?: OpenMetadataUser) {
  if (!user) {
    return false;
  }

  if (user.isAdmin) {
    return true;
  }

  const names = [...(user.roles ?? []), ...(user.teams ?? [])].map((item) =>
    (item.name ?? item.displayName ?? "").toLowerCase()
  );

  return names.some((name) =>
    ["admin", "admins", "administrator", "administrators"].includes(name)
  );
}
