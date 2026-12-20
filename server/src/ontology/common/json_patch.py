"""JSON Patch 工具（兼容壳）——实现已下沉 framework/entity/json_patch.py，保留原导入路径。"""

from framework.entity.json_patch import JsonPatchError, apply_json_patch

__all__ = ["JsonPatchError", "apply_json_patch"]
