import { defineStore } from "pinia";

import { useUserStore } from "@/framework/stores";
import { resolveOmAdmin } from "@/ontology/api/om/permissions-adapter";
import type { OpenMetadataUser } from "@/ontology/api/om/schemas/user";

interface UserStoreState {
  user?: OpenMetadataUser;
}

/**
 * Metadata（OM 契约）用户上下文——自 Alon kbhub 移植并适配。
 *
 * 源实现经 `GET /users/loggedInUser` 拉取 OM 用户；本项目后端无 OM users 面
 * （用户/角色/权限归 iam，迁移计划 D1），改为由 iam userStore 同步投影
 * `OpenMetadataUser` 形状，保持 Alon 组件消费的字段兼容。权限判定经
 * `permissions-adapter` 由 iam 权限码映射，不在此处展开。
 */
export const useMetadataUserStore = defineStore("metadata-user", {
  actions: {
    clear_userinfo() {
      this.clearCurrentUser();
    },
    clearCurrentUser() {
      this.user = undefined;
    },
    async fetch_userinfo() {
      await this.fetchCurrentUser();
    },
    /** iam 用户 → OM 用户投影（无网络请求；iam 用户变化后下次进入路由自动刷新）。 */
    async fetchCurrentUser() {
      const iam = useUserStore();
      const info = iam.userInfo;
      this.user = {
        id: info?.id ?? "",
        name: info?.nickname ?? "",
        displayName: info?.nickname,
        email: info?.email,
        profile: info?.avatar
          ? { images: { image: info.avatar, image512: info.avatar } }
          : undefined,
        isAdmin: resolveOmAdmin(),
        roles: [],
        teams: [],
      };
      return this.user;
    },
  },
  getters: {
    avatarUrl: (state): string =>
      state.user?.profile?.images?.image ?? state.user?.profile?.images?.image512 ?? "",
    displayName: (state): string =>
      state.user?.displayName || state.user?.name || state.user?.email || "用户",
  },
  state: (): UserStoreState => ({
    user: undefined,
  }),
});
