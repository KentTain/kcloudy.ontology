"""实体 Controller 工厂（兼容壳）——实现已下沉 framework/entity/controller_factory.py

MI 底座化批 A9：工厂迁内核后能力查提供者注册表、资产父字段/PATCH 守卫/
列表过滤/载荷归一均读 EntitySpec 声明（声明值落 mi/entities 与 ontology/entities 各文件）。
本壳保留原导入路径；botPat 守卫迁 metadata_ingestion/entities/service.py
（服务族声明随域迁移）。
"""

from framework.entity.controller_factory import (
    _ERROR_STATUS,
    _OmErrorRoute,
    _list_with_total,
    _run,
    build_entity_router,
)

__all__ = [
    "_ERROR_STATUS",
    "_OmErrorRoute",
    "_list_with_total",
    "_run",
    "build_entity_router",
]
