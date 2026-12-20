"""任务表单字段域服务（C10 余项 B1 尾巴·IntakeForms 简化等价，组 3）

om_task_form_field 配置面：按任务类型维护附加字段定义（control 6 型），
RequestTaskDialog 读取后动态渲染，提交值并入任务 payload.formValues
（OM TaskFormSchema/IntakeForm 版本链+校验引擎的简化等价，design §0/§4）。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityConflictError, EntityNotFoundError, EntityValidationError
from ontology.models.collaboration import OmTaskFormField
from ontology.schemas.collaboration.collaboration import TaskFormFieldCreate

# 控件枚举（6 型）
FIELD_CONTROLS = frozenset({"input", "textarea", "select", "number", "date", "people"})


def field_to_om_dict(field: OmTaskFormField) -> dict:
    """字段定义出站契约（camelCase）"""
    return {
        "id": field.id,
        "taskType": field.task_type,
        "name": field.name,
        "label": field.label,
        "control": field.control,
        "required": field.required,
        "options": field.options or [],
        "sortOrder": field.sort_order,
    }


class TaskFormService:
    """任务表单字段定义 CRUD"""

    def _validate_control(self, control: str, options: list[dict] | None) -> None:
        if control not in FIELD_CONTROLS:
            raise EntityValidationError(
                f"control 枚举外: {control}（合法 {sorted(FIELD_CONTROLS)}）"
            )
        if control == "select" and not options:
            raise EntityValidationError("select 控件必须提供 options（[{label, value}]）")

    async def create_field(
        self, session: AsyncSession, schema: TaskFormFieldCreate, *, user_id: str | None = None
    ) -> OmTaskFormField:
        """新增字段定义：control 校验 + tenant+task_type+name 唯一（409）"""
        self._validate_control(schema.control, schema.options)
        existing = await session.execute(
            select(OmTaskFormField).where(
                OmTaskFormField.task_type == schema.taskType,
                OmTaskFormField.name == schema.name,
            )
        )
        if existing.scalars().first() is not None:
            raise EntityConflictError(
                f"字段已存在: {schema.taskType}.{schema.name}（同任务类型内 name 唯一）"
            )
        field = OmTaskFormField(
            task_type=schema.taskType,
            name=schema.name,
            label=schema.label,
            control=schema.control,
            required=schema.required,
            options=schema.options or [],
            sort_order=schema.sortOrder,
            created_by=user_id,
        )
        session.add(field)
        await session.flush([field])
        return field

    async def list_fields(self, session: AsyncSession, *, task_type: str) -> list[OmTaskFormField]:
        """按任务类型读取（sort_order 升序稳定排序）"""
        result = await session.execute(
            select(OmTaskFormField)
            .where(OmTaskFormField.task_type == task_type)
            .order_by(OmTaskFormField.sort_order.asc(), OmTaskFormField.id.asc())
        )
        return list(result.scalars().all())

    async def update_field(
        self, session: AsyncSession, field_id: str, changes: dict, *, user_id: str | None = None
    ) -> OmTaskFormField:
        """部分更新（label/control/required/options/sortOrder/name）"""
        field = await session.get(OmTaskFormField, field_id)
        if field is None:
            raise EntityNotFoundError(f"字段定义不存在: {field_id}")
        control = changes.get("control") or field.control
        options = changes.get("options", field.options)
        self._validate_control(control, options)
        column_by_key = {
            "name": "name",
            "label": "label",
            "control": "control",
            "required": "required",
            "options": "options",
            "sortOrder": "sort_order",
        }
        for key, column in column_by_key.items():
            if key in changes and changes[key] is not None:
                setattr(field, column, changes[key])
        if user_id is not None:
            field.updated_by = user_id
        await session.flush([field])
        return field

    async def delete_field(self, session: AsyncSession, field_id: str) -> None:
        field = await session.get(OmTaskFormField, field_id)
        if field is None:
            raise EntityNotFoundError(f"字段定义不存在: {field_id}")
        await session.delete(field)
        await session.flush()


task_form_service = TaskFormService()
