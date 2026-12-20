"""任务表单字段域服务单元测试（C10 余项 B1 尾巴·IntakeForms 简化等价，组 3）

om_task_form_field CRUD：control 枚举校验、tenant+task_type+name 唯一 409、
按类型读取按 sort_order 排序。mock 会话。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.common.exceptions import EntityConflictError, EntityValidationError
from ontology.models.collaboration import OmTaskFormField
from ontology.schemas.collaboration.collaboration import TaskFormFieldCreate
from ontology.services.collaboration.task_form_service import task_form_service


def _result(first=None, all_=None) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    return result


def _session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.delete = AsyncMock()
    session.info = {}
    return session


def _field(**overrides) -> OmTaskFormField:
    defaults = dict(
        task_type="RequestApproval",
        name="reason",
        label="申请理由",
        control="textarea",
        required=True,
        options=[],
        sort_order=0,
        tenant_id="tenant-1",
    )
    defaults.update(overrides)
    return OmTaskFormField(**defaults)


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskFormFieldCrud:
    async def test_create_happy(self):
        session = _session()
        session.execute = AsyncMock(return_value=_result(first=None))
        schema = TaskFormFieldCreate(
            taskType="RequestApproval", name="reason", label="申请理由", control="textarea"
        )
        field = await task_form_service.create_field(session, schema)
        assert field.control == "textarea"
        session.add.assert_called_once()

    async def test_create_invalid_control_400(self):
        schema = TaskFormFieldCreate(
            taskType="RequestApproval", name="reason", label="x", control="signature"
        )
        with pytest.raises(EntityValidationError):
            await task_form_service.create_field(_session(), schema)

    async def test_create_duplicate_name_409(self):
        session = _session()
        session.execute = AsyncMock(return_value=_result(first=_field()))
        schema = TaskFormFieldCreate(
            taskType="RequestApproval", name="reason", label="x", control="input"
        )
        with pytest.raises(EntityConflictError):
            await task_form_service.create_field(session, schema)

    async def test_select_control_requires_options(self):
        schema = TaskFormFieldCreate(
            taskType="RequestApproval", name="tier", label="档位", control="select"
        )
        with pytest.raises(EntityValidationError):
            await task_form_service.create_field(_session(), schema)

    async def test_list_by_type_sorted(self):
        fields = [_field(sort_order=2), _field(name="tier", sort_order=1)]
        session = _session()
        session.execute = AsyncMock(return_value=_result(all_=fields))
        rows = await task_form_service.list_fields(session, task_type="RequestApproval")
        assert [row.name for row in rows] == ["reason", "tier"]

    async def test_update_and_delete(self):
        field = _field()
        session = _session()
        session.get = AsyncMock(return_value=field)
        await task_form_service.update_field(session, field.id, {"label": "新标签", "required": False})
        assert field.label == "新标签"
        assert field.required is False
        await task_form_service.delete_field(session, field.id)
        session.delete.assert_called_once_with(field)
