"""ometa 直连冒烟（C5 临时冒烟沉淀 + C7 任务 1.2 404 nullable 真验入基线）

进程内 uvicorn（IAMAuthMiddleware + OntologyModule 全路由）+ bot PAT，
asyncio.to_thread 承载同步 ometa client：

- 握手 /system/version（client 构造期健康探测契约）
- 404 nullable 真验：工厂错误体 OM 三键化后，vendor ometa 读不存在实体/
  服务族 name 无命中返回 None（C5 沉淀：依赖响应体含 code 键包装 APIError，
  旧 {"detail"} 体为裸 HTTPError 逃逸——本用例为该缺口的关闭守护）
- 服务族写路径别名链（/services/databaseServices）：create_or_update →
  get_by_name 脱敏回读 → list_entities → update → hard_delete → 失联确认
- glossary 读删链
- dataContract 契约写读链（C8 7.4）：POST /dataContracts（glossary 宿主
  + FQN 派生 {entityFQN}.{name}）→ name 回读（entity 归一化/sla 透传）→ 删

itest 专用租户（itest-om）用后清理。
"""

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
import uvicorn
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from iam.middlewares.iam_auth_middleware import IAMAuthMiddleware
from iam.services import pat_service
from metadata_ingestion.vendor_bootstrap import ensure_vendor_on_path

ensure_vendor_on_path()

from metadata.generated.schema.api.data.createGlossary import (  # noqa: E402
    CreateGlossaryRequest,
)
from metadata.generated.schema.api.services.createDatabaseService import (  # noqa: E402
    CreateDatabaseServiceRequest,
)
from metadata.generated.schema.entity.data.glossary import Glossary  # noqa: E402
from metadata.generated.schema.entity.data.glossaryTerm import (  # noqa: E402
    GlossaryTerm,
)
from metadata.generated.schema.entity.services.databaseService import (  # noqa: E402
    DatabaseService,
)

from metadata_ingestion.services.ometa_bridge import (  # noqa: E402
    OmetaBridgeConfig,
    create_ometa_client,
)

register_tenant_auto_filter()
register_tenant_events()

TENANT = "itest-om"
SVC = "itest-om-svc"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "om_data_contract_entity_version",
    "om_data_contract_entity",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
    "service_entity_version",
    "service_entity",
)

_IAM_CLEANUP_TABLES = ("audit_log", "task_background_log", "pats", "users")


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_side_channel(monkeypatch):
    """实体写入副作用通道桩化（事件发布/嵌入/图谱投影），断言只看目录读写"""
    from ontology.listeners.services.queue import (
        graph_projection_consumer as projection_module,
    )
    from ontology.services.search import embedding_service as embedding_module
    from framework.entity import repository as repository_module

    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    monkeypatch.setattr(repository_module, "event_publisher", publisher)
    monkeypatch.setattr(embedding_module, "submit_embedding_task", AsyncMock())
    monkeypatch.setattr(projection_module, "submit_graph_projection_task", AsyncMock())


@pytest_asyncio.fixture()
async def om_engine(postgres_engine, init_redis, integration_settings):
    async def _cleanup():
        async with postgres_engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE '{TENANT}%'")
                )
            for table in _IAM_CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM iam.{table} WHERE tenant_id LIKE '{TENANT}%'")
                )

    await _cleanup()
    from framework.database.core.engine_pool import init_default_engine

    init_default_engine(integration_settings.sqlalchemy.url)
    yield postgres_engine
    await _cleanup()
    from framework.database.core.engine_pool import get_engine_pool

    await get_engine_pool().close()


def _start_server(app: FastAPI):
    config = uvicorn.Config(app, host="127.0.0.1", port=0, loop="asyncio", log_level="warning")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    serve_task = asyncio.create_task(server.serve())
    return server, serve_task


async def _wait_started(server, serve_task):
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.05)
    assert server.started, "ontology uvicorn 启动失败"
    port = server.servers[0].sockets[0].getsockname()[1]
    return f"http://127.0.0.1:{port}"


@pytest_asyncio.fixture()
async def ometa(om_engine):
    """bot PAT + vendored ometa client（指向进程内服务的 /ontology/api 前缀）"""
    from framework.tasks.store_protocol import register_task_store_provider
    from iam.services.task_store_provider import iam_task_store_provider

    register_task_store_provider(iam_task_store_provider)

    from ontology.module import OntologyModule

    import metadata_ingestion.entities  # noqa: F401  生产依赖序 mi 先行
    from metadata_ingestion.module import MetadataIngestionModule

    app = FastAPI()
    app.add_middleware(IAMAuthMiddleware)
    for module in (MetadataIngestionModule(), OntologyModule()):
        for router, prefix, tags in module.get_routers():
            app.include_router(router, prefix=prefix, tags=tags)

    async with _session(om_engine) as session:
        bot = await pat_service.create_bot(
            session, username=f"{TENANT}-bot", nickname="ometa 冒烟机器人"
        )
        _, token = await pat_service.issue_pat(session, user_id=bot.id, name="冒烟令牌")
        await session.commit()

    server, serve_task = _start_server(app)
    base = await _wait_started(server, serve_task)
    # client 构造期 validate_versions 同步拉 /system/version——必须入线程池，
    # 否则阻塞事件循环致同循环 uvicorn 永不响应（同循环死锁，C5 沉淀③）
    client = await asyncio.to_thread(
        create_ometa_client,
        OmetaBridgeConfig(host_port=f"{base}/ontology/api", token=token),
    )
    yield client
    client.close()
    server.should_exit = True
    await serve_task


def _service_payload(description: str | None = None) -> CreateDatabaseServiceRequest:
    return CreateDatabaseServiceRequest.model_validate(
        {
            "name": SVC,
            "serviceType": "Postgres",
            "description": description,
            "connection": {
                "config": {
                    "type": "Postgres",
                    "username": "svc",
                    "authType": {"password": "secret"},
                    "hostPort": "localhost:5432",
                    "database": "db",
                }
            },
        }
    )


@pytest.mark.integration
class TestOmetaSmoke:
    async def test_handshake_version(self, ometa):
        """握手：/system/version 可达（client 构造期健康探测契约）"""
        version = await asyncio.to_thread(ometa.client.get, "/system/version")
        assert isinstance(version, dict)
        assert version["version"].startswith("2.0.2")

    async def test_404_nullable_returns_none_not_http_error(self, ometa):
        """真验：不存在实体/服务族 name 无命中返回 None（C5 缺口关闭守护）"""
        svc = await asyncio.to_thread(
            ometa.get_by_name, DatabaseService, "itest-om-ghost-svc"
        )
        assert svc is None
        term = await asyncio.to_thread(
            ometa.get_by_name, GlossaryTerm, "itest-om-ghost-term"
        )
        assert term is None

    async def test_service_alias_write_chain(self, ometa):
        """服务族别名链：create_or_update → 脱敏回读 → list → update → hard_delete → 失联"""
        created = await asyncio.to_thread(ometa.create_or_update, _service_payload())
        assert created.name.root == SVC

        read = await asyncio.to_thread(ometa.get_by_name, DatabaseService, SVC)
        assert read is not None
        assert str(read.connection.config.authType.password) == "**********"

        listing = await asyncio.to_thread(ometa.list_entities, DatabaseService)
        assert listing.total >= 1
        assert any(e.name.root == SVC for e in listing.entities)

        updated = _service_payload(description="updated-by-smoke")
        upserted = await asyncio.to_thread(ometa.create_or_update, updated)
        assert upserted.description.root == "updated-by-smoke"
        assert Decimal(str(upserted.version.root)) > Decimal("0.1")

        await asyncio.to_thread(
            ometa.delete, DatabaseService, str(created.id.root), hard_delete=True
        )
        gone = await asyncio.to_thread(ometa.get_by_name, DatabaseService, SVC)
        assert gone is None

    async def test_data_contract_write_read_chain(self, ometa):
        """C8 契约写读链：POST /dataContracts → name 回读 → 删（glossary 宿主）"""
        glossary = await asyncio.to_thread(
            ometa.create_or_update,
            CreateGlossaryRequest.model_validate(
                {
                    "name": "itest-om-glossary",
                    "displayName": "契约宿主",
                    "description": "",
                }
            ),
        )
        host_fqn = glossary.fullyQualifiedName.root
        contract_fqn = f"{host_fqn}.itest-om-contract"

        created = await asyncio.to_thread(
            ometa.client.post,
            "/dataContracts",
            json={
                "name": "itest-om-contract",
                "displayName": "冒烟契约",
                "entity": {"type": "glossary", "fullyQualifiedName": host_fqn},
                "sla": {"freshness": 24},
            },
        )
        assert created["fullyQualifiedName"] == contract_fqn
        # entity 引用归一化为已解析身份（id + 归一 FQN）
        assert created["entity"]["fullyQualifiedName"] == host_fqn

        read = await asyncio.to_thread(
            ometa.client.get, f"/dataContracts/name/{contract_fqn}"
        )
        assert read["name"] == "itest-om-contract"
        assert read["sla"] == {"freshness": 24}
        assert read["entity"]["type"] == "glossary"

        await asyncio.to_thread(
            ometa.client.delete, f"/dataContracts/name/{contract_fqn}"
        )
        await asyncio.to_thread(
            ometa.delete, Glossary, str(glossary.id.root), hard_delete=True
        )

    async def test_glossary_read_delete_chain(self, ometa):
        """glossary 读删链：create_or_update → get_by_name → hard_delete → 失联"""
        glossary = CreateGlossaryRequest.model_validate(
            {
                "name": "itest-om-glossary",
                "displayName": "冒烟术语表",
                "description": "",
            }
        )
        created = await asyncio.to_thread(ometa.create_or_update, glossary)
        assert created.name.root == "itest-om-glossary"

        read = await asyncio.to_thread(
            ometa.get_by_name, Glossary, "itest-om-glossary"
        )
        assert read is not None
        assert read.displayName == "冒烟术语表"

        await asyncio.to_thread(
            ometa.delete, Glossary, str(created.id.root), hard_delete=True
        )
        gone = await asyncio.to_thread(
            ometa.get_by_name, Glossary, "itest-om-glossary"
        )
        assert gone is None
