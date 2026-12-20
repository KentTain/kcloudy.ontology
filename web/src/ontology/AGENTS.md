# Ontology 前端开发指南（Alon 迁移后）

本文件为 Claude Code 在 `src/ontology/` 本体模块前端中工作时提供指导。后端说明见 `server/python/src/ontology/AGENTS.md`。迁移过程与批次台账见 `docs/openmetadata/frontend/metadata前端Alon页面迁移实施记录.md`（源：Alon kbhub，方法论同 Alon 先例规格书）。

## 模块定位

本体中心前端：**Alon 版 OpenMetadata 界面**（2026-10 批次 1-8 迁移完成）+ 本项目特有协作功能，对接后端 `/ontology/api/v1`（OM 兼容契约，camelCase）。路由前缀 `/ontology`，权限码 `ontology:{resource}:{action}` 随菜单下发（module.py 元数据单中心三级 IA：模块标签「元数据」组下概览/探索/血缘/采集任务/洞察 5 直达叶 + 自定义属性叶为二级按钮，数据市场/数据治理/观测 3 折叠分组子叶为三级，16 叶——2026-11-02 去壳定稿，「本体库」入口迁资源中心 document.ontology-library；洞察/测试库/通知设置等旧路径一律 redirect 保书签）。

## 目录职责

| 目录 | 职责 |
|------|------|
| router/index.ts | 菜单级路由（Alon IA）+ 详情/设置树 + 旧路径 redirect（存量书签兼容）+ OM 用户上下文守卫（OntologyRoot beforeEnter） |
| pages/om/ | Alon 迁移页面：overview（T9 组装页：统计卡+资产/应用分析+KPI 卡）、catalog（explore/my-data）、database 详情链 4（表/库/结构 Header 带标注/挂域/编辑血缘快捷入口——T10）、governance（glossary/categories/metrics/ontology）、observability 4+1、data-marketplace 4、ingestion-tasks（T5 采集任务聚合页）、settings（6 实体页 + `pages.ts` 薄壳生成器——服务 8 类/自定义属性 23 类路由内联包装，**不逐文件建薄壳**）、lineage；data-insights 4 页已退役并入 overview（旧路径 redirect） |
| pages/{entity,collaboration,quality,import}/ | 本项目保留面：EntityDetailPage 通用详情兜底（服务 Alon 九类之外类型）、TasksPage/RuleInferencePage/NotificationTemplatesPage（特有功能，八工作台归质量运维/设置组）、import/ModelImportCenterPage（本体包/CSV 导入弹窗唯一流程入口，挂业务术语页头「导入」与直达路由） |
| api/om/ | **OM 契约客户端**：metadata-client.ts（fetch 实现，基址 `/api/ontology` + `/api/v1/*`；token/X-Tenant-Id 按请求注入 localStorage、401 对齐 framework 行为；json-patch/yaml/turtle/FormData/三态解析/AbortSignal/auth:false 协议保留）+ definition 26 域（members 为 iam 桥接投影：用户/团队/层级树 → iam console 端点，TAG 等检索索引透传 OM search）+ schemas 25 + models/metadata-asset + permissions-adapter（iam 权限码→OM 权限形状，38 类型映射） |
| api/{catalog,collaboration,governance,quality,shared}/ | 本项目保留 api（axios 信封面）：特有功能与兜底页消费（取数语义见下） |
| components/om/ | Alon 迁移组件（按业务域：asset-manager/explore/search/lineage/governance/settings/observability/data-*/my-data/announcement/common 选择器族） |
| components/{detail,collaboration,catalog,common,governance}/ | 本项目保留组件：详情 tab 族（兜底页挂载）、任务协作弹窗族、ConnectorStatusBadge/PipelineOpsDialog、StepWizard/InlineEdit/EntityImportDialog 与 governance/OntologyPackDialog（本体包·CSV 导入 D7 保留，挂载点 = import/ModelImportCenterPage） |
| vendor/ | （已收口）原 alon-* 7 族 + ui 10 族已并入 `@/components` 通用组件库与 `components/ui`（2026-10 收口，对齐 document 模块先例 4115a108）；om 组件域统一从 `@/components` 导入 |
| assets/ | 图标 137（entity 26/service 103/setting-apps 8）+ 图标 glob 回归测试锚点 |
| stores/ | metadata-user（iam 投影 OM 用户）、metadata-lineage（血缘状态机）、metadata-config（auth 桩值） |
| composables/ | use-explore-data/use-data-insights/useMessageBox/useAppBreadcrumbs（后者在模块壳 provide MessageBox） |

## 范式与约定（迁移后）

### 两套 UI 体系并存（重要）

- **om/ 树**：组件已全部收口至 `@/components`（DataTable/SmartTooltip/Select/UniversalSelect/TreeSelect/ShadcnTree/CodeMirrorEditor/calendar/stepper 等）；页面/组件结构保 OpenMetadata 原样（D4 不按本项目 ui-\* 范式重写）；样式基元同源（Tailwind v4 + reka-ui 2.9.8）
- **保留面**：遵循本项目 ui-\* skills 范式（ui-list-page/ui-data-table 等）
- 新功能按所在树选择范式；不跨树混用组件体系

### API 取数语义（双客户端）

- **om/ 树**：`metadataClient`（fetch，OM 裸响应——**禁写 `response.data.data`**）；mock 一律打底层 `api/om/metadata-client` 的 `request`（definition 内部直调，桶装 mock 无效）
- **保留面**：`apiClient`（axios，拦截器解包 body）三形态取数（OM 工厂列表读 `.data`；信封读 `.data`；裸体直读）

### 路由与菜单

- 菜单树由后端 `module.py get_module_definition()` 下发（八工作台 26 叶）；前端路由表与菜单一致性测试 `module.test.ts`（每个菜单 path 有对应路由——段级匹配，参数路由具体取值如 `settings/service/databases` 命中 `settings/service/:tab`）
- 新增 Alon 形态详情页：挂 `pages/om/` + 专属路由 + explore 页 `DEDICATED_DETAIL_TYPES` 集合并入；其余类型自动落 `entities/:entityType/:fqn` 兜底
- 旧路径不删：一律 redirect（存量书签零 404）

### 跨批次摘除回挂点（现况）

- 表详情 knowledge_graph tab：**仍摘除**（common/knowledge-graph 组件族未迁，G6 主页面已就绪，tab 回挂待后续批）
- 数据观测 tab：批 4 已回挂 ✅；lineage tab：批 2 已回挂 ✅

### 已知坑（迁移实测沉淀）

- `definePage` 剥离用括号平衡法（嵌套花括号，简单正则不匹配）
- Windows 批量 sed 一律 `find -exec`（`while read` 处理反斜杠路径会截断盘符）
- `/metadata/`→`/ontology/` 全局替换会误伤 `@/assets/metadata/*` 资产路径与相对 glob——sed 后必跑 `static-icon-paths.test.ts` 与编译冒烟
- cp 目标目录已存在时产生嵌套（`lineage/lineage/`）——拷贝后核对目录层级
- codemirror：vitest 仅内联 `codemirror-editor-vue3`（dist 顶层 import css；codemirror 本体外置保 node 单例）；组件内 simple.js addon 前置导入
- 排除域（users/teams/members/access/apps/bots）混装工具已收口 `components/om/common/{member-options,user-detail-utils,team-detail-utils}.ts`
- macOS `._*` 元数据文件会随源树混入——拷贝后 `find -name "._*" -delete`
- vitest 挂载重页面（database-table/my-data）需 30s 超时档；超时失败集合漂移先查 CPU 负载（假超时先例）
- 后端新增单段子路径端点会被工厂 `GET /{entity_id}` 吞噬——挂先于工厂的域路由（governance_data_plane/om_alias 先例）；路由唯一性校验器启动期 fail-loud

## 用户偏好

`ontology_preference` 模板写通道唯一入口仍是 `/iam/user-settings`（新增偏好模板须同时补 SettingFormPanel 分区）。

## 测试

```bash
cd web/vue && npx vitest run tests/ontology
cd server/python && uv run --all-groups --no-sync pytest tests/ontology -q
```

测试布局：`tests/ontology/unit/om/**`（迁移测试按域分子目录：definitions/lineage/governance/observability/data-insights/data-marketplace）+ 保留面测试 + `module.test.ts`（路由/菜单契约）+ `batch1-compile-smoke.test.ts`（**全树 eager 编译**——本环境 vue-tsc/build 不可用，vitest 为唯一编译验证面，新文件入树自动纳入断言）。浏览器级冒烟（登录→各域→CRUD→深链接）为环境依赖项，具备条件时按迁移记录 §阶段6 清单执行。
