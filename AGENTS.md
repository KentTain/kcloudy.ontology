# AGENTS.md

本文件为 Claude Code 在 ontology 子仓（kcloudy.ontology）中工作时提供指导。

## 仓库定位

本体与元数据中心业务模块独立子仓，目录体例与主仓（kcloudy.ai-platform）一致：`server/` 后端 + `web/` 前端。通过 git submodule 中性挂载于主仓 `server/python/src/modules/ontology`，主仓经三个 git symlink 将内容映射回原路径：

| 主仓路径 | 类型 | 指向（本仓内） |
|----------|------|---------------|
| `server/python/src/ontology` | symlink | `modules/ontology/server/src/ontology` |
| `web/vue/src/ontology` | symlink | `../../../server/python/src/modules/ontology/web/src/ontology` |
| `web/vue/tests/ontology` | symlink | `../../../server/python/src/modules/ontology/web/tests/ontology` |

## 关键纪律

| 纪律 | 说明 |
|------|------|
| 指针同步 | 改本仓必须「先 push 本仓（origin + github 双远端）、再 bump 主仓 gitlink」，禁止只做其一 |
| 依赖管理 | 不自建 pyproject/依赖清单——后端依赖统一主仓 `server/python/pyproject.toml` 依赖组 + `uv.lock`；前端依赖统一主仓 `web/vue/package.json` |
| 开发现场 | 日常开发在主仓挂载点内进行（import/HMR/测试全链零跳转）；本仓同级独立检出用于独立测试床（bootstrap/）与脱离主仓的验证 |
| 提交信息 | 中文，约定式提交（`类型(范围): 描述`） |
| 代码查找 | 优先使用 CodeGraph（`codegraph query/callers/impact/context` 等），避免 grep 扫描；本仓与主仓索引相互独立，跨仓查询切换工作目录 |
| 文档 | Markdown 中文撰写，配图用 Mermaid |

## 业务模块概览

本体与元数据中心模块，PostgreSQL schema `ontology`，声明依赖 `tenant`/`iam`/`metadata_ingestion`（菜单与权限码经 iam 体系下发；摄取执行面为进程内惰性依赖）。OM 2.0.7 REST 契约（camelCase、无 code/data 包装），ometa Python client 零补丁直连。权限码 `ontology:{资源}:{动作}`（module.py 声明 107 权限码 + 3 默认角色 ontologyViewer/Steward/Admin）；路由按实体面 `/ontology/api/v1/{collection}`、工作区面 `/ontology/api/v1/ontology/applications/{name}/...`、运维面 `/ontology/console/v1`、inner 工具面 `/ontology/inner/v1/*` 四分类。

| 业务域 | 内容 |
|--------|------|
| 元数据单中心三级 IA | 概览/探索/血缘关系/洞察/本体应用 5 直达叶 + 数据市场/数据治理/数据观测 3 折叠分组（10 三级子叶） |
| 本体应用工作区 | 可视化建模/SKOS 概念/映射/实例/CQ/规则推理/异步任务/质量合规/版本发布/语义服务（workspace 14 控制器） |
| 实体引擎 | EntitySpec 能力矩阵（entities/ 按域分模块， Glossary/hr-open/fibo/fhir/gs1/epcis/isa-95 内置包）+ 共享边表/版本表 |
| 摄取协同 | metadata_ingestion vendor 执行面进程内惰性依赖（连通测试/管线 ops 触发/接口导入摄取） |

## 文档总览

全仓 AGENTS.md 按「仓根 → 域层（server/web） → 模块/测试层」组织：上级只做索引与规范入口，具体规则写在最贴近代码的一层。

```mermaid
graph TD
    ROOT["仓根 AGENTS.md：定位 / 纪律 / 业务概览"]
    ROOT --> SERVER["server/AGENTS.md<br/>后端域层：技术栈 / 分层架构 / 命令 / 约束"]
    SERVER --> SRCH["server/src/ontology/AGENTS.md<br/>ontology 后端模块指南"]
    SERVER --> TESTB["server/tests/ontology/AGENTS.md<br/>后端测试指南"]
    ROOT --> WEB["web/AGENTS.md<br/>前端域层：技术栈 / 依赖边界 / 命令"]
    WEB --> WEBH["web/src/ontology/AGENTS.md<br/>ontology 前端模块指南"]
    WEB --> WEBT["web/tests/ontology/AGENTS.md<br/>前端测试指南"]
    ROOT --> TBR["bootstrap/README.md<br/>独立测试床"]
```

| 文档 | 说明 |
|------|------|
| [server/AGENTS.md](server/AGENTS.md) | 后端域层：技术栈/分层架构/核心命令/开发约束 |
| [server/src/ontology/AGENTS.md](server/src/ontology/AGENTS.md) | ontology 后端模块指南（自主仓随迁）：目录职责/接口契约/单中心 IA |
| [server/tests/ontology/AGENTS.md](server/tests/ontology/AGENTS.md) | 后端测试指南：conftest 自适应/测试规则 |
| [web/AGENTS.md](web/AGENTS.md) | 前端域层：技术栈/依赖边界/核心命令 |
| [web/src/ontology/AGENTS.md](web/src/ontology/AGENTS.md) | ontology 前端模块指南（自主仓随迁） |
| [web/tests/ontology/AGENTS.md](web/tests/ontology/AGENTS.md) | 前端测试指南：目录结构/运行命令/测试规则 |
| [bootstrap/README.md](bootstrap/README.md) | 独立测试床：隔离基础设施栈 + 一键自举 + 集成/e2e |

主仓侧关联文档（跨仓，文本路径）：`server/python/src/AGENTS.md`（Python 源码层规范）、`web/vue/src/AGENTS.md`（Vue 源码层规范）。

## 测试

| 层 | 位置 | 运行 |
|----|------|------|
| 后端 unit/integration | `server/tests/ontology/`（conftest 布局自适应：主仓工作区或本仓独立检出均可跑） | `python -m pytest server/tests/ontology -q`（主仓 venv；integration 触发数据库，用例自带隔离桩） |
| 前端 unit | `web/tests/ontology/` | 主仓工作区经 symlink：`cd web/vue && pnpm exec vitest run tests/ontology` |
| e2e | `web/tests/ontology/e2e/` | 独立测试床自举环境（bootstrap/） |
| 独立测试床 | `bootstrap/` | `bootstrap/bootstrap.sh` 一键自举 |

编写规范详见 [server/tests/ontology/AGENTS.md](server/tests/ontology/AGENTS.md) 与 [web/tests/ontology/AGENTS.md](web/tests/ontology/AGENTS.md)。

## 打包注意

主仓 hatch wheel `packages` 清单不含 ontology（子仓化起对齐 hr 既有事实，Docker COPY 路径不受影响）。若未来 wheel 清单补入 ontology，须同步排除挂载点内 `web/` 与 `server/tests/`（防御性要求）。

## 构建注意（主仓侧红线）

主仓构建后端镜像（task/listener/api 任意含 ontology 的档）与前端镜像前，须在主仓 `git submodule update --init` 物化挂载点——`server/python/src/ontology` 等三个 symlink 在挂载点未物化时为断链，前端 vite 构建与后端镜像加载期即崩。
