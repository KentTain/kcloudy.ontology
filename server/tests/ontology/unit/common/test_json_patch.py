"""JSON Patch（OM PATCH 语义）单元测试"""

import pytest

from ontology.common.exceptions import OntologyError
from ontology.common.json_patch import JsonPatchError, apply_json_patch


@pytest.mark.unit
class TestApplyJsonPatch:
    """RFC 6902 子集：add/remove/replace，原子应用"""

    def test_add_scalar_field(self):
        result = apply_json_patch({"displayName": "CRM"}, [{"op": "add", "path": "/description", "value": "desc"}])
        assert result["description"] == "desc"
        assert result["displayName"] == "CRM"

    def test_add_array_append_with_dash(self):
        result = apply_json_patch(
            {"tags": [{"tagFQN": "a"}]},
            [{"op": "add", "path": "/tags/-", "value": {"tagFQN": "b"}}],
        )
        assert [t["tagFQN"] for t in result["tags"]] == ["a", "b"]

    def test_add_creates_missing_top_key(self):
        result = apply_json_patch({}, [{"op": "add", "path": "/owner", "value": {"id": "u1"}}])
        assert result["owner"] == {"id": "u1"}

    def test_replace_existing(self):
        result = apply_json_patch({"a": 1}, [{"op": "replace", "path": "/a", "value": 2}])
        assert result["a"] == 2

    def test_replace_missing_raises(self):
        with pytest.raises(JsonPatchError):
            apply_json_patch({"a": 1}, [{"op": "replace", "path": "/b", "value": 2}])

    def test_remove_existing(self):
        result = apply_json_patch({"a": 1, "b": 2}, [{"op": "remove", "path": "/a"}])
        assert result == {"b": 2}

    def test_remove_missing_raises(self):
        with pytest.raises(JsonPatchError):
            apply_json_patch({"a": 1}, [{"op": "remove", "path": "/b"}])

    def test_nested_path(self):
        result = apply_json_patch(
            {"owner": {"id": "u1", "type": "user"}},
            [{"op": "replace", "path": "/owner/id", "value": "u2"}],
        )
        assert result["owner"]["id"] == "u2"

    def test_nested_missing_intermediate_raises(self):
        with pytest.raises(JsonPatchError):
            apply_json_patch({}, [{"op": "replace", "path": "/owner/id", "value": "u2"}])

    def test_unknown_op_raises(self):
        with pytest.raises(JsonPatchError):
            apply_json_patch({"a": 1}, [{"op": "move", "path": "/a", "value": "/b"}])

    def test_bad_path_raises(self):
        with pytest.raises(JsonPatchError):
            apply_json_patch({"a": 1}, [{"op": "add", "path": "a", "value": 1}])

    def test_atomic_rollback_on_second_op_failure(self):
        document = {"a": 1}
        operations = [
            {"op": "add", "path": "/b", "value": 2},
            {"op": "remove", "path": "/missing"},
        ]
        with pytest.raises(JsonPatchError):
            apply_json_patch(document, operations)
        assert document == {"a": 1}

    def test_json_patch_error_is_ontology_error(self):
        assert issubclass(JsonPatchError, OntologyError)
