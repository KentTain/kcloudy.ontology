/**
 * 用户详情页共享类型（user-detail-utils 消费面最小定义）
 */

import type { EntityReference } from "@/ontology/api/om";

/** 用户详情页签 */
export type UserDetailTab =
  | "access-token"
  | "activity_feed"
  | "following"
  | "mydata"
  | "permissions"
  | "task";

/** 入口来源面包屑项（from query 反序列化形态） */
export interface UserDetailBreadcrumbSource {
  label: string;
  to?: string;
}

/** 人员选择器选项（选人弹窗回显/提交共用） */
export interface UserReferenceOption {
  data?: EntityReference;
  label: string;
  type?: string;
  value: string;
}
