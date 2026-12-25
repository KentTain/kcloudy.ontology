# AGENTS.md

本文件为 Claude Code 在 ontology 子仓后端目录工作时提供指导。

## 目录定位

`server/` 为 ontology 模块后端（Python 技术栈）：源码 `src/ontology/`（Python 包 `ontology`），测试 `tests/ontology/`。主仓经 symlink 以 `server/python/src/ontology` 挂载，随主仓应用动态加载，不自建 venv 与依赖清单。

## 技术栈

| 类别 | 技术 |
|------|------|
| 语言 | Python 3.12+ |
| Web 框架 | FastAPI |
| ORM / 迁移 | SQLAlchemy 2.0（`Mapped`/`mapped_column`）、Alembic（单一 001 全量初始，历史链已并入） |
| 配置 / 校验 | Pydantic 2.x、YAML 配置（经主仓 framework） |
| 元数据契约 | OM 2.0.7 REST（camelCase、无 code/data 包装），ometa Python client 零补丁直连 |
| 图/RDF | Apache AGE（openCypher）+ Fuseki（工作区持久图）+ rdflib/pyshacl/owlrl |
| 定时任务 | APScheduler（快照/KPI 评估/profiler） |
| 数据服务 | PostgreSQL（模块级 schema `ontology` 隔离）、Redis（队列消费） |
| 测试 | pytest、pytest-asyncio |

### 依赖管理

主仓 `server/python/pyproject.toml` 依赖组 `ontology`（pyshacl/owlrl 等）+ 子域组随主仓 `uv.lock`（本仓无 pyproject）。

## 分层架构

`controllers/`（路由 + 实体控制器工厂 + workspace/inner 面板）→ `services/`（业务逻辑：事务边界/业务校验/跨模型协作）→ `models/`（SQLAlchemy 核心列 + payload JSONB + 版本表/共享边表）。

- `src/ontology/module.py`：路由装配、单中心三级 IA 18 节点、107 权限码、3 默认角色、定时任务、监听器
- `src/ontology/migrations/`：模块独立迁移（tenant/iam 闭包内执行）
- `src/ontology/entities/`：EntitySpec 能力矩阵（ALL/DEFAULT/SOCIAL/BULK/CSV）

详细模块指南见 [src/ontology/AGENTS.md](src/ontology/AGENTS.md)；测试见 [tests/ontology/AGENTS.md](tests/ontology/AGENTS.md)。

## 核心命令

```bash
# 启动/迁移/seed 均经主仓 manage.py（cwd={主仓}/server/python）
uv run python manage.py runserver

# 后端测试（主仓 venv；conftest 布局自适应）
python -m pytest server/tests/ontology -q
python -m pytest server/tests/ontology/unit -q
```

## 开发约束

- 迁移修订号 ≤32 字符（`alembic_version.version_num` varchar(32)，超长迁移事务回滚）
- TreeNodeMixin `parent_id` 禁止外键约束；OwnerMixin/TenantMixin/AuditMixin 按需使用（见主仓 `src/framework/AGENTS.md`）
- 新增 Python 依赖进主仓 `pyproject.toml` 依赖组 `ontology`，禁止堆公共段
- 异步测试 `@pytest.mark.asyncio`；编写规范见 [tests/ontology/AGENTS.md](tests/ontology/AGENTS.md)
