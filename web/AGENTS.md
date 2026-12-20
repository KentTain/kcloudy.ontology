# AGENTS.md

本文件为 Claude Code 在 ontology 子仓前端目录工作时提供指导。

## 目录定位

`web/` 为 ontology 模块前端（Vue 技术栈）：源码 `src/ontology/`，测试 `tests/ontology/`。主仓经 symlink 以 `web/vue/src/ontology` 与 `web/vue/tests/ontology` 挂载，依赖经主仓 `web/vue/node_modules`（pnpm）提供，本仓无 package.json。

## 技术栈

| 类别 | 技术 |
|------|------|
| 框架 | Vue 3.5 + TypeScript |
| 状态 | Pinia 3（setup store） |
| UI | shadcn-vue（reka-ui 原语）+ Tailwind CSS v4，经主仓 `@/components` 统一入口 |
| 图可视化 | @antv/g6 5.x（探索主图/血缘图谱）、vue-flow |
| 请求 | axios，经 `@/framework/api/client`（apiClient）封装 |
| 测试 | Vitest + @vue/test-utils、Playwright（e2e） |

## 模块导航

| 目录 | 说明 | 详细文档 |
|------|------|----------|
| src/ontology/ | ontology 前端源码（页面/组件/API/路由/类型） | [src/ontology/AGENTS.md](src/ontology/AGENTS.md) |
| tests/ontology/ | 前端 unit 测试 + e2e | [tests/ontology/AGENTS.md](tests/ontology/AGENTS.md) |

## 依赖边界

- 业务模块（src/ontology）可依赖 framework 与跨模块共享组件（`@/components`），反向禁止
- ontology 不定义静态菜单：菜单树由后端 `module.py get_module_definition()` 下发（按权限过滤）
- 模块经 `index.ts` ModuleDescriptor（name=`ontology`，getRoutes）注册进主仓模块系统

## 核心命令

```bash
# 前端 unit（主仓工作区内，经 symlink 呈现）
cd {主仓}/web/vue && pnpm exec vitest run tests/ontology

# e2e（独立测试床自举环境）
cd bootstrap/.work/kcloudy.ai-platform/web/vue
E2E_BASE_URL=http://127.0.0.1:15173 pnpm exec playwright test --config tests/ontology/e2e/playwright.config.ts
```

## 开发约束

- 页面范式与技能同主仓口径（ui-list-page/ui-data-table 等 `.claude/skills/ui-*/`）；存量页面改哪儿像哪儿
- 根路径落地页映射在主仓 `web/vue/src/framework/router/index.ts` `MODULE_LANDING`（单模块构建必补，否则 404——hr 线事故教训）
- 模块指南见 [src/ontology/AGENTS.md](src/ontology/AGENTS.md)；测试结构见 [tests/ontology/AGENTS.md](tests/ontology/AGENTS.md)
