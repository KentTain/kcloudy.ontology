"""ontology 模块领域异常（兼容壳）

实体内核异常族已下沉 framework/entity/exceptions.py，本文件保留原导入路径；
TaskPermissionDeniedError / OntologyWorkspaceUnavailableError 为 ontology 专属，
继续定义于此（继承内核基类）。
"""

from framework.entity.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
    InvalidFqnError,
    OntologyError,
    TenantContextMissingError,
)

__all__ = [
    "EntityConflictError",
    "EntityNotFoundError",
    "EntitySpecNotFoundError",
    "EntityValidationError",
    "InvalidFqnError",
    "OntologyError",
    "TenantContextMissingError",
    "TaskPermissionDeniedError",
    "OntologyWorkspaceUnavailableError",
]


class TaskPermissionDeniedError(OntologyError):
    """任务操作权限不足（非 assignee/creator/权限码持有者，映射 403）"""


class OntologyWorkspaceUnavailableError(OntologyError):
    """工作区图存储（Fuseki）不可达/失败，映射 503（预置通道据此跳过工作区段）"""
