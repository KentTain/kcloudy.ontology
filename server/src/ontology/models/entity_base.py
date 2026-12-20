"""ontology 实体表通用基类（兼容层）

列形状已下沉 framework/entity/base.py 列混入；本文件以 ontology 模块
BaseModel 派生具体基类（绑 ontology schema），原导入路径与类名保留。
"""

from framework.database.mixins.tenant import TenantMixin
from framework.entity.base import EntityColumnMixin, EntityVersionColumnMixin
from ontology.models import BaseModel


class OntologyEntityBase(BaseModel, TenantMixin, EntityColumnMixin):
    """OM 实体通用形状：核心列 + 整体 JSON payload"""

    __abstract__ = True


class OntologyEntityVersionBase(BaseModel, TenantMixin, EntityVersionColumnMixin):
    """实体版本历史通用形状：不可变快照行"""

    __abstract__ = True
