/**
 * 应用详情侧栏菜单静态配置（应用详情布局改造批 A2/B2，设计 D1/D9）：
 * 总览为根项不分组，两组继承本体中心 IA。权限码与路由 meta.permissions、
 * 后端权限体系三处同源——一致性由 tests/ontology/unit/module.test.ts 断言。
 */

import {
  ArrowLeftRight,
  Boxes,
  LayoutDashboard,
  ListChecks,
  ListTodo,
  ListTree,
  Rocket,
  Shapes,
  ShieldCheck,
  TextSearch,
  Workflow,
} from "lucide-vue-next";
import type { Component } from "vue";

export interface ApplicationDetailNavItem {
  icon: Component;
  path: string;
  permission?: string;
  title: string;
}

/** 虚拟默认应用（后端直通不查库），不在候选列表中也视为有效上下文。 */
export const DEFAULT_APPLICATION = "default";
export const APPLICATION_DETAIL_BASE = "/ontology/console/applications";

export const applicationDetailRootItem: ApplicationDetailNavItem = {
  icon: LayoutDashboard,
  path: "dashboard",
  title: "总览",
};

export const applicationDetailGroups: { items: ApplicationDetailNavItem[]; label: string }[] = [
  {
    items: [
      { icon: Shapes, path: "modeling", permission: "ontology:model:read", title: "可视化建模" },
      { icon: ListTree, path: "concepts", permission: "ontology:skos:read", title: "SKOS 概念" },
      {
        icon: ArrowLeftRight,
        path: "mappings",
        permission: "ontology:mapping:read",
        title: "映射与推荐",
      },
      {
        icon: Boxes,
        path: "individuals",
        permission: "ontology:individual:read",
        title: "实例工厂",
      },
    ],
    label: "建模与数据",
  },
  {
    items: [
      { icon: Workflow, path: "rules", permission: "ontology:rule:read", title: "规则与推理" },
      {
        icon: ShieldCheck,
        path: "quality",
        permission: "ontology:compliance:read",
        title: "质量与合规",
      },
      { icon: ListTodo, path: "jobs", permission: "ontology:job:read", title: "异步任务中心" },
      {
        icon: ListChecks,
        path: "competency-questions",
        permission: "ontology:cq:read",
        title: "能力问题 · CQ",
      },
      { icon: Rocket, path: "releases", permission: "ontology:release:read", title: "版本发布" },
      { icon: TextSearch, path: "semantic", permission: "ontology:query:read", title: "语义服务" },
    ],
    label: "推理与治理",
  },
];
