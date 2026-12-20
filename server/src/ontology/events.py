"""ontology 模块领域事件（兼容壳）

实体变更事件已下沉 framework/entity/events.py，本文件保留原导入路径。
"""

from framework.entity.events import ENTITY_CHANGED_STREAM, EntityChangedEvent

__all__ = ["ENTITY_CHANGED_STREAM", "EntityChangedEvent"]
