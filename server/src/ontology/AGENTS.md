# Ontology 模块开发指南

本文件为 Claude Code 在 `src/ontology/` 本体与元数据中心模块中工作时提供指导。项目结构、单中心 IA 与操作示例见 [README.md](README.md)。

## 模块定位

Ontology 负责本体与元数据治理，按**元数据单中心三级**组织（2026-11-02 去壳定稿；2026-11-20 菜单标签更名「本体中心」并增本体应用直达叶）：侧栏模块标签「本体中心」组下，概览/探索/血缘关系/洞察/本体应用 5 直达叶，数据市场/数据治理/数据观测 3 分组为组内折叠项（子叶三级；2026-11-03 采集任务直达叶退役；自定义属性叶 2026-11-20 注释下线）；本体应用工作区（可视化建模/SKOS 概念/映射/实例/CQ/规则推理/异步任务/质量合规/版本发布/语义服务）入口为「本体应用」直达叶（/ontology/console/applications，原资源中心「本体库」入口 2026-11-20 撤销）；服务连接入口迁资源中心「连接库」。

模块基于 **alon 项目**（`D:\Project\ai\Alon`，已改造的 OpenMetadata-1.31.0）改造（原双中心 IA 已于 2026-11-02 去壳为元数据单中心三级），并整体升级对齐 **OpenMetadata 2.0.7**（上游参考 `D:\Project\ai\marketplace\openmetadata`）。REST 契约对齐 OM 2.0.7 `/api/v1/{entity}`（camelCase、无 code/data 包装），ometa Python client 零补丁直连。它是业务模块，可以依赖 framework、tenant、iam。

## 依赖边界

```mermaid
graph LR
    ONT["ontology"] --> FW["framework（基础设施）"]
    ONT --> TENANT["tenant / iam（认证鉴权与用户/角色/Bot 映射，不重建）"]
```

- 不依赖其他业务模块；配套摄取模块 `metadata_ingestion/`、前端 `web/vue/src/ontology/`
- 模块声明 `module.py`（OntologyModule），schema `ontology`

## 目录职责

controllers/services/models/schemas 四层与 entities/ 均按**功能域**分子目录、文件名保持原样：

| 目录 | 职责 |
|------|------|
| module.py | 模块声明：路由装配顺序、元数据单中心三级 IA 18 节点（2026-11-20 标签更名「本体中心」：8 二级 = 概览/探索/血缘关系/洞察/本体应用 5 直达叶 + 市场/治理/数据观测 3 折叠分组，10 三级子叶；本体应用直达叶替代原资源中心「本体库」入口）+ 107 权限码（服务/管线三对码迁 meta 模块，MI 底座化批 C2）+ 3 默认角色（ontologyViewer/Steward/Admin，OM 语义梯度，通配符声明）、定时任务、监听器 |
| registry.py | EntitySpec 能力矩阵（ALL/DEFAULT/SOCIAL/BULK/CSV） |
| entities/ | EntitySpec 定义（按域分子模块）；`__init__` 聚合 re-export 全部 SPEC 常量并幂等登记——`from ontology.entities import GLOSSARY_SPEC` 等既有导入面零改动 |
| controllers/ | 实体控制器工厂 + 各功能域 extra 控制器 + workspace/（本体应用工作区 14 控制器）+ inner/（agent 工具面） |
| services/ | 业务逻辑（与 controllers 同套功能域子目录，另含 integration/） |
| models/ | 核心列 + payload JSONB + 版本表 + 共享边表（base.py/relation.py/data_plane.py 归实体引擎横切；`from ontology.models import Base` 包级导入不变） |
| schemas/ | OM camelCase 兼容契约（assets_v2/、workspace/ 子包） |
| glossary_pack_registry.py | 内置本体包常量（hr-open/fibo/fhir/gs1/epcis/isa-95，全 starter 形态无 typed 关系）+ 包校验/摘要 |
| common/ | 模块公共工具（jsonb_utils/json_patch/entity_link/exceptions） |
| tasks/ listeners/ | 定时任务（快照/KPI 评估/profiler）与消息监听（事件匹配投递） |
| migrations/versions/ | alembic 单一 001 全量初始（历史链 002~004 已并入） |

## 接口契约

| 面 | 前缀 | 说明 |
|----|------|------|
| 实体面 | `/ontology/api/v1/{collection}` | OM 2.0.7 camelCase 保真、无 `{code,data}` 包装；ometa `hostPort=http://<host>/ontology/api` 直连 |
| 工作区面 | `/ontology/api/v1/ontology/applications/{name}/...` | 本体应用工作区（本体应用 + 异步任务），路径内嵌应用段，router 级依赖校验应用存在并压应用上下文 |
| 运维面 | `/ontology/console/v1` | 图谱管理等 console 路由 |
| inner agent 工具面 | `/ontology/inner/v1/agent-tools` | E2.1 专属 LLM 消费面：38 个 GET 只读端点（目录 8 + workspace 30，含 OM 对齐补齐六组单条 get/工件版本/任务 get/SHACL 单条历史/质量报告）+ 40 个 PAT 写端点（含任务四类提交与 RDF 即席校验），统一 tag=agent-tools 供 ai 接口库 OpenAPI 按 tag 导入；X-Tenant-Id fail-closed 贯通；GET 经工具桥 read_only 按 method 自动免审、零凭证注册，写端点走 iam PAT + 权限码 + 审计 |
| inner shared 面 | `/ontology/inner/v1/shared` | 服务共用化批 A5：共用写面 11 端点（model/individual/concept/mapping/rule/artifact/release 写族 + shared-library-import + job-write + shacl/rdf-validate），身份走 X-Tenant-Id/X-User-Id 头（缺失 400 fail-closed）；权限码校验与审计收口 tool_gateway（编排见 `services/gateway/tool_gateway.py`），消费方 `framework/clients/ontology_client.py` |
| inner provision 面 | `/ontology/inner/v1/provision` | 服务共用化批 A6：provision 23 原语端点（实体查/建/改 + 服务/资产/域/术语/单位/指标 + 本体应用/工作区建模/SKOS/映射/实例生成/规则六原语，2026-11-19 HR 本体应用线扩面），仅 X-Tenant-Id 必（原语面无用户权限门无审计），租户隔离由原语级 TenantContext 压栈承载（`services/gateway/provision_gateway.py`） |
| inner ingestion 面 | `/metadata_ingestion/inner/v1/ingestion` | 管线 3 原语随域迁 mi（MI 底座化批 B5/B8，URL 前缀换 mi；OntologyClient ingestion 3 原语批 D6 退役） |
| 认证 | iam Bearer JWT | 权限码 `ontology:{resource}:{action}` 三段式；bot 服务账号走 iam PAT（`kpat_` 前缀分流） |
| 租户 | 全表 tenant_id 隔离 | 租户开关 SystemSetting `ontology_features`；用户偏好 `ontology_preference`（写通道唯一入口 `/iam/user-settings`，新增偏好模板须同时补 SettingFormPanel 分区） |

## 实体引擎

- EntitySpec 注册表驱动 Controller 工厂：`create_handler`/`delete_handler`/`response_transformer` 钩子，自动生成 CRUD/版本/软删/by-name FQN/分页列表等模式端点；能力开关决定 social/bulk/csv 面是否生成
- 存储：核心列（id/name/fqn/version/deleted/tenant_id）+ payload JSONB + 版本表快照（每次写递增 version）
- 共享边表 `entity_relation` 单表承载 termRelation/tagOf/assetOf/lineage/portOf/usageOf
- 资产族：v1 六类独立分表、v2 九类共享 `om_asset_entity`（entity_type 隔离）；create 走 `asset_service.create_asset`（父容器必须存在，FQN 层级链派生），columns 按 OM 行为内嵌 payload 不建独立实体
- 服务族：11 类共享 service_entity 单表与摄取管线实体**迁 metadata_ingestion**（MI 底座化批 B，实体内核共享注册表驱动；本模块目录资产族经注册表直读 mi 归属 spec）

## 开发规则

- Controller 只处理路由、参数校验、鉴权依赖和响应封装；Service 负责事务边界、业务校验和跨模型协作
- 新增实体类型：`entities/{域}/` 定义 SPEC → `entities/__init__.py` 登记 → 能力矩阵按 OM 例外集对齐 → 补迁移与注册表测试
- 新增 extra 控制器：**域路由必须先于工厂贪婪路由 `GET /name/{fqn:path}` 挂载**（module.py `get_routers` 返回顺序即挂载顺序，插入时注明原因），否则子路径被吞
- 同名前缀别名路由必须与工厂别名**路径集合不相交**——框架启动期对全部模块做 (method, 归一化路径) 唯一性校验 fail-loud（`route_validator.RouteConflictError`）；定向单测不触发校验器，新增别名后须跑一次全模块装配集成测试（tests/iam 任一 full-app 用例）
- payload 内嵌写统一经 `data_plane_service` → `repository.update_entity`（版本随写递增）
- **agent 工具面新增端点（E2.1）**：按 LLM 消费习惯设计——动词明确的工具名、query 参数少而语义化（禁 `{fqn:path}` 贪婪路径形态）、OpenAPI summary 按工具描述写法编写、恒挂 tag=agent-tools；领域异常统一映射 `_DOMAIN_ERRORS`（404 不存在/集合未注册、400 参数非法）
- 服务端物化的 payload 检索辅助键（如 pinyin）必须与 OM 契约字段集合同形，出站经 `entity_serializer.RESERVED_PAYLOAD_KEYS` 剥除（实体行/版本行双路径）；新增保留键须同步加清单，否则 vendored pydantic extra_forbidden 崩
- workspace 工作区：控制器 router 级依赖 `deps.current_application` 校验应用存在（404）并压 `graph_naming.CURRENT_APPLICATION` ContextVar（finally 复位）；服务层 `_graph()` 一律走 `current_workspace_graph()`，**禁止散落图常量**（新增图派生进 graph_naming 六函数）；默认应用 default 直通不查库

## 常见坑

| 坑 | 处理 |
|----|------|
| asyncpg JSONB 二次 dumps | payload 下标 `payload['k']`、`->` 右值、`CAST(str AS JSONB)` 参数会被 JSONB 绑定处理器二次序列化 → 统一走 `common/jsonb_utils.py`（内联键字面量 + `sa.literal(v, Text)`） |
| AGE 扩展不完整 | 开发库 graphid_ops 缺失，create_graph 失败；SQL 回退路径已真库全覆盖；AGE SQL 函数须 `ag_catalog.cypher` 全限定、递归 CTE 种子参数 CAST varchar、失败先 rollback |
| Postgres 递归 CTE | 递归项内禁多 UNION 分支（InvalidRecursionError，须单 SELECT + CASE 双步进）；asyncpg 协议层过不了 NUL 字节——恒假哨兵改 `name exists=false` 形态 |
| 本体包深层 FQN | install/upload 建术语时父引用按**父项已落 FQN 查表拼派**——深层链勿回退 `{glossary}.{parent}` 直拼，第三层起 404（isa-95 五级链先例）；目标 glossary 同名 409 零写入；包上限 2000 术语 |
| 关系类型注册表 | 建边 relationType 须已注册（未注册 400）；system 12 类（relatedTo/synonymOf/antonymOf/hypernymOf/hyponymOf/partOf/hasPart/calculatedFrom/usedToCalculate/seeAlso/subClassOf/superClassOf）systemDefined 禁改删；删除在用类型 409 |
| termRelation 边方向 | edge(from=A, to=B, hypernymOf) 约定 A 上位 B（集成测试钉死） |
| json_patch 子集 | PATCH 边走 `common/json_patch.py`（add/remove/replace/test 子集），**replace 目标键须已存在，首次设置须 add** |
| 血缘边细节契约 | edge_json 按 OM LineageDetails 归一化（sqlQuery/columnsLineage/pipeline/source/审计四键）；校验链：columnsLineage 列归属过滤、pipeline 引用不存在 400、source 枚举外 400 |
| 质量结果写入 | 唯一入口 `test_result_service.put_result`（副作用链与结果同事务；**副作用必须先于结果行落库**——副作用内 select 触发 autoflush 会把未回填 incidentId 的 result_data 先行 INSERT）；套件双形态判定统一走 `quality_service.suite_case_condition`；executionSummary 读时聚合不落库 |
| 质量 vendor runner | 非 postgres 类型 execute 走 vendored TestSuiteWorkflow 进程内执行——执行段迁 metadata_ingestion/services/test_suite_executor.py（批 D2，经 MetadataIngestionClient 调达），编排（目标解析/套件前置装配）留守（require_connector 门禁→bot PAT→配置构造→线程池）；**执行为套件级语义**（execute 前须 `ensure_suite_linkage` 前置装配）；vendor Timestamp 序列化为 epoch 毫秒 int；validatorClass 缺省按 PascalCase(name)+Validator 推导（缺失拼 `.None` 崩溃） |
| bot PAT | `iam_pat` 表 + `kpat_` 前缀认证分流；botPat 内嵌连接配置经 mask_service_response DROP_KEYS 出站脱敏；PAT 缺项 WorkflowConfigError→400 指引（禁 no-auth 假成功） |
| ometa client | ometa 直连 `POST` 必须用 `json=` 传 body——vendor client `_request` 对 dict `data` 走 httpx form-encode（400） |
| 任务审批流 | 任务状态机 Open→resolve(Approved\|Rejected)\|close(Completed\|Cancelled) 终态 409 不可逆；resolve 应用矩阵（DescriptionUpdate→PATCH description 版本递增 / TagUpdate→顶层 tags 键值写走 jsonb_utils / GlossaryApproval→term.status 随 resolutionType 流转，其余仅记录）——副作用与 resolution 同事务；resolve 权限 = assignee ∪ creator ∪ ontology:task:write |
| assignees 过滤 | 走 `assignee_ids` ARRAY 反规范化列 + GIN（**非 jsonb containment**，规避 JSONB 二次 dumps） |
| reactions/公告 | reactions 8 型枚举 toggle（jsonb 整列读改写）；公告 status Active/Expired **读时派生不落库** |
| 自定义属性 | `/types` 域定义 CRUD + **写值按定义校验接线**：顶层键 PATCH 命中定义按 propertyType 校验 400，未命中键保持自由键值 |
| profiler 直方图 | width_bucket 对 **value==max 返回 N+1 桶**——须 `min(bucket, N)` 并入末桶（右闭），否则 max 值行被丢弃频次合计不足 |
| 结构化检索 | `parse_query_filter` 双形态：平面未知键忽略 vs 结构化 must/must_not 未知 field/operator **400 fail-loud**（显式契约语义区分） |
| 租户填充（测试） | 集成测试自建 engine 需手动 `register_tenant_events()`；mock 会话必须 `session.info={}`（事件缓冲）+ FQN/id 感知桩 |
| 集成测试时区窗 | conftest `TZ=Asia/Shanghai` 使 `date.today()` 为上海日期，而事件分钟桶/聚合窗口 UTC——涉时间断言 UTC 同源取值（`datetime.now(timezone.utc).date()`），跨 UTC 午夜敏感的事件时间钉当日固定钟点（勿 now-Δ）；上海 00:00-08:00 运行窗口错位必现「全量红单文件绿」假象 |

## 测试

```bash
# 单元 + mock 集成
uv run pytest tests/ontology/ -v

# 真库集成（会落库，用后按租户 DELETE 清理）
uv run pytest tests/ontology/integration/ -v
```

前端（本环境 biome/vue-tsc/build 不可用，以 vitest 为唯一验证面）：

```bash
cd web/vue && pnpm test:unit tests/ontology/ --run
```
