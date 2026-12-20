"""实体域租户功能开关（兼容壳）——实现已下沉 framework/entity/feature_flags.py，保留原导入路径。"""

from framework.entity.feature_flags import (
    CODE,
    DEFAULT_FLAGS,
    FeatureDisabledError,
    get_feature_flags,
    require_flag,
)

__all__ = ["CODE", "DEFAULT_FLAGS", "FeatureDisabledError", "get_feature_flags", "require_flag"]
