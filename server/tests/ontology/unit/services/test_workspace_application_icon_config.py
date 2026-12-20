"""应用图标配置单元测试（P3-A：config 扩展键 iconKey/iconFileId）

覆盖：图标两键读改写归一化、非法类型 400、存量 config 不含键零影响、
响应 schema 回读两字段（缺省 None 向后兼容）。
"""

import pytest

from ontology.common.exceptions import EntityValidationError
from ontology.schemas.workspace.application import OntologyApplicationConfig
from ontology.services.workspace.application_service import (
    OntologyApplicationService,
    _row_to_response,
)

service = OntologyApplicationService()


class TestNormalizeIconKeys:
    def test_icon_keys_roundtrip(self):
        config = service._normalize_config(
            {
                "productDomains": ["域A"],
                "iconKey": " Boxes ",
                "iconFileId": "doc-123",
            }
        )
        assert config["iconKey"] == "Boxes"
        assert config["iconFileId"] == "doc-123"
        assert config["productDomains"] == ["域A"]

    def test_icon_none_kept_as_none(self):
        config = service._normalize_config({"iconKey": None, "iconFileId": None})
        assert config["iconKey"] is None
        assert config["iconFileId"] is None

    def test_icon_empty_string_normalized_to_none(self):
        config = service._normalize_config({"iconKey": "   "})
        assert config["iconKey"] is None

    def test_icon_keys_absent_unchanged(self):
        """存量 config 不含图标键：归一化不注入新键（向后兼容）"""
        config = service._normalize_config({"linkedGlossaries": ["G1"]})
        assert "iconKey" not in config
        assert "iconFileId" not in config
        assert config == {"linkedGlossaries": ["G1"], "metadataSources": [], "productDomains": []}

    @pytest.mark.parametrize("bad", [123, ["Boxes"], {"name": "Boxes"}, True])
    def test_icon_invalid_type_rejected(self, bad):
        with pytest.raises(EntityValidationError):
            service._normalize_config({"iconKey": bad})
        with pytest.raises(EntityValidationError):
            service._normalize_config({"iconFileId": bad})

    def test_array_keys_still_validated(self):
        with pytest.raises(EntityValidationError):
            service._normalize_config({"productDomains": "not-a-list"})


class TestIconConfigResponse:
    def test_config_schema_defaults(self):
        config = OntologyApplicationConfig()
        assert config.iconKey is None
        assert config.iconFileId is None

    def test_row_response_reads_icon_keys(self):
        class _Row:
            id = "row-1"
            name = "app1"
            display_name = "应用一"
            description = None
            config = {"iconKey": "Boxes", "iconFileId": "doc-9"}
            created_at = None
            updated_at = None

        response = _row_to_response(_Row())
        assert response["config"]["iconKey"] == "Boxes"
        assert response["config"]["iconFileId"] == "doc-9"

    def test_row_response_without_icon_keys(self):
        """存量应用响应两字段缺省 None，前端回退首字占位"""

        class _Row:
            id = "row-2"
            name = "app2"
            display_name = None
            description = None
            config = {}
            created_at = None
            updated_at = None

        response = _row_to_response(_Row())
        assert response["config"]["iconKey"] is None
        assert response["config"]["iconFileId"] is None
