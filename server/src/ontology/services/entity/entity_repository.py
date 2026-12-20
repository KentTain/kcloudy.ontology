"""实体仓库泛型基类（兼容壳）——实现已下沉 framework/entity/repository.py，保留原导入路径。"""

from framework.entity.repository import EntityRepository, INITIAL_VERSION, ModelT, VERSION_STEP

__all__ = ["EntityRepository", "INITIAL_VERSION", "ModelT", "VERSION_STEP"]
