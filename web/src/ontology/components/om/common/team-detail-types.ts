/**
 * 团队详情页共享类型（team-detail-utils 消费面最小定义）
 */

/** 团队详情页签 */
export type TeamDetailTab = "assets" | "basic" | "policies" | "roles" | "teams" | "users";

/** 入口来源面包屑项（from query 反序列化形态） */
export interface TeamDetailBreadcrumbSource {
  label: string;
  to?: string;
}
