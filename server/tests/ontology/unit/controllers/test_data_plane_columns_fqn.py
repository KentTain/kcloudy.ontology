"""数据面列端点列级 FQN 物化单测

回归：GET /tables/{id}/columns（及 columns/search）出口列缺 fullyQualifiedName，
前端保存标签时按 name 兜底拼 PUT /columns/name/{fqn} 400（缺所属表前缀）。
"""

from ontology.controllers.entity.data_plane_controller import _table_columns
from ontology.models.asset import TableEntity


def _table_entity(columns: list[dict]):
    return TableEntity(
        fully_qualified_name="hr-pg.ai_platform.hr.employees",
        payload={"columns": columns},
    )


def test_table_columns_materialize_fqn_when_missing():
    entity = _table_entity([{"name": "id_card_enc", "dataType": "VARCHAR"}])
    columns = _table_columns(entity)
    assert columns[0]["fullyQualifiedName"] == "hr-pg.ai_platform.hr.employees.id_card_enc"


def test_table_columns_keep_existing_fqn():
    fqn = "other.table.col"
    entity = _table_entity([{"name": "a", "fullyQualifiedName": fqn}])
    assert _table_columns(entity)[0]["fullyQualifiedName"] == fqn


def test_table_columns_no_columns_returns_empty():
    entity = TableEntity(fully_qualified_name="t", payload={})
    assert _table_columns(entity) == []
