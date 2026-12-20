"""实体序列化（fields 裁剪）与分页契约单元测试"""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from ontology.common.paging import build_paging, decode_cursor, encode_cursor
from ontology.services.entity.entity_serializer import (
    entity_to_om_dict,
    version_row_to_om_dict,
)


class _FakeEntity:
    id = "entity-1"
    name = "crm"
    fully_qualified_name = "crm.glossary.sales"
    version = Decimal("0.2")
    deleted = False
    payload = {
        "displayName": "CRM",
        "description": "客户关系管理域",
        "owner": {"id": "user-1", "type": "user"},
        "tags": [{"tagFQN": "PII.Sensitive"}],
    }


@pytest.mark.unit
class TestEntitySerializer:
    """OM 形态序列化与 fields 裁剪"""

    def test_core_columns_use_camel_case(self):
        result = entity_to_om_dict(_FakeEntity())
        assert result["id"] == "entity-1"
        assert result["name"] == "crm"
        assert result["fullyQualifiedName"] == "crm.glossary.sales"
        assert result["version"] == 0.2
        assert result["deleted"] is False

    def test_payload_spread_into_response(self):
        result = entity_to_om_dict(_FakeEntity())
        assert result["displayName"] == "CRM"
        assert result["description"] == "客户关系管理域"

    def test_heavy_fields_dropped_by_default(self):
        result = entity_to_om_dict(_FakeEntity())
        assert "owner" not in result
        assert "tags" not in result

    def test_requested_fields_kept(self):
        result = entity_to_om_dict(_FakeEntity(), fields={"owner"})
        assert result["owner"] == {"id": "user-1", "type": "user"}
        assert "tags" not in result

    def test_all_heavy_fields_kept_when_all_requested(self):
        result = entity_to_om_dict(_FakeEntity(), fields={"owner", "tags"})
        assert "owner" in result
        assert "tags" in result

    def test_light_fields_always_present(self):
        result = entity_to_om_dict(_FakeEntity(), fields=set())
        assert result["description"] == "客户关系管理域"

    def test_reserved_payload_keys_stripped(self):
        """C7 D3 保留键出站剥除：vendored pydantic extra_forbidden 兼容。

        P3-B 起语义细化：默认（未显式请求）恒剥除；显式 fields 指名保留键
        时回读——「查看源文件」经 fields=documentFileId 消费 document 源引用。
        vendor 侧从不知晓保留键名，请求面不会携带，契约面默认形态不变。
        """
        entity = _FakeEntity()
        entity.payload = {
            "displayName": "CRM",
            "pinyin": {"full": "ke hu guan xi", "abbr": "k h g x"},
        }
        assert "pinyin" not in entity_to_om_dict(entity)
        assert "pinyin" not in entity_to_om_dict(entity, fields={"owner"})
        assert "pinyin" in entity_to_om_dict(entity, fields={"pinyin"})
        assert entity_to_om_dict(entity)["displayName"] == "CRM"

    def test_version_row_reserved_keys_stripped(self):
        version_row = SimpleNamespace(
            entity_id="entity-1",
            name="crm",
            fully_qualified_name="crm.glossary.sales",
            version=Decimal("0.3"),
            payload={"displayName": "CRM", "pinyin": {"full": "ke hu", "abbr": "k h"}},
        )
        result = version_row_to_om_dict(version_row)
        assert "pinyin" not in result
        assert result["displayName"] == "CRM"


@pytest.mark.unit
class TestPaging:
    """OM 游标分页契约：total 恒在，before/after 为 base64 偏移游标"""

    def test_encode_decode_roundtrip(self):
        cursor = encode_cursor(20)
        assert decode_cursor(cursor) == 20

    def test_total_always_present(self):
        # ometa client list_entities 无条件读取 paging.total
        assert build_paging(offset=0, limit=10, total=25)["total"] == 25
        assert build_paging(offset=0, limit=10, total=0)["total"] == 0
        assert build_paging(offset=10, limit=10, total=25)["total"] == 25

    def test_first_page_has_no_before(self):
        paging = build_paging(offset=0, limit=10, total=25)
        assert paging.get("before") is None
        assert decode_cursor(paging["after"]) == 10

    def test_middle_page_has_both(self):
        paging = build_paging(offset=10, limit=10, total=25)
        assert decode_cursor(paging["before"]) == 0
        assert decode_cursor(paging["after"]) == 20

    def test_last_page_has_no_after(self):
        paging = build_paging(offset=20, limit=10, total=25)
        assert decode_cursor(paging["before"]) == 10
        assert paging.get("after") is None

    def test_empty_result_has_no_cursors(self):
        paging = build_paging(offset=0, limit=10, total=0)
        assert paging.get("before") is None
        assert paging.get("after") is None
