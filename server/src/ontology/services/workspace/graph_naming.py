"""本体工作区 Fuseki 命名图派生（双中心改造批 A2 收敛点）

全部工作区相关图 URI 的单一来源。图按「租户 + 应用」隔离（http 形态——
Jena GSP graph 参数拒绝 urn: scheme）；应用名先经应用服务校验存在，
本模块不做二次正则校验（信任调用链）。

| 图                     | URI 规则                                        |
|------------------------|------------------------------------------------|
| 工作区主图             | {GRAPH_BASE}{tenant}/{app}                      |
| 推理物化图             | {GRAPH_BASE}{tenant}/{app}-inferred             |
| 生产图                 | {GRAPH_BASE}{tenant}/{app}-production           |
| 共享库元数据图（全局） | https://kcloudy.ai/ontology/graph/shared-ontology |
| 共享条目图             | .../shared-ontology/entry/{entryId}             |
| SHACL shapes 图（全局）| https://kcloudy.ai/ontology/graph/shapes        |

各 workspace 服务（model/artifact/concept/mapping/rule/release/query/
validation/inference/compliance/shacl）经本模块取图，禁止散落常量。
"""

from contextvars import ContextVar

from framework.tenant.context import TenantContext

from ontology.common.exceptions import TenantContextMissingError

OM_NAMESPACE = "https://kcloudy.ai/ontology/"
GRAPH_BASE = "http://kcloudy/ontology/"
DEFAULT_APPLICATION = "default"
SHARED_LIBRARY_GRAPH = OM_NAMESPACE + "graph/shared-ontology"
SHAPES_GRAPH = OM_NAMESPACE + "graph/shapes"

# 请求级当前应用：控制器依赖（current_application）解析并校验后 set，
# 服务层 _graph() 经 current_workspace_graph() 读取——服务签名零改动感知应用
CURRENT_APPLICATION: ContextVar[str] = ContextVar("ontology_current_application", default=DEFAULT_APPLICATION)


def set_current_application(application: str):
    """设置请求级当前应用（返回 reset token，依赖 finally 中复位）"""
    return CURRENT_APPLICATION.set(application)


def workspace_graph(tenant_id: str, application: str = DEFAULT_APPLICATION) -> str:
    """工作区主图（建模/概念/映射/实例/规则执行写入）"""
    return f"{GRAPH_BASE}{tenant_id}/{application}"


def inferred_graph(tenant_id: str, application: str = DEFAULT_APPLICATION) -> str:
    """推理物化图（异步推理先清空再写，对齐 alon -inferred 独立图）"""
    return workspace_graph(tenant_id, application) + "-inferred"


def production_graph(tenant_id: str, application: str = DEFAULT_APPLICATION) -> str:
    """生产图（发布/回滚替换）"""
    return workspace_graph(tenant_id, application) + "-production"


def snapshot_graph(tenant_id: str, application: str, release_id: str) -> str:
    """发布快照图（不可变版本快照）"""
    return f"{GRAPH_BASE}{tenant_id}/{application}-snapshot/{release_id}"


def shared_entry_graph(entry_id: str) -> str:
    """共享发布条目图（发布时快照的独立副本，全局唯一无租户段——共享语义）"""
    return f"{SHARED_LIBRARY_GRAPH}/entry/{entry_id}"


def current_workspace_graph(application: str | None = None) -> str:
    """从租户上下文+当前应用上下文取工作区主图（服务 _graph() 便捷入口）

    application 显式传参优先；缺省读请求级 ContextVar（默认应用）。
    """
    tenant_id = TenantContext.get_tenant_id()
    if not tenant_id:
        raise TenantContextMissingError("本体工作区要求租户上下文")
    app = application if application is not None else CURRENT_APPLICATION.get()
    return workspace_graph(tenant_id, app)
