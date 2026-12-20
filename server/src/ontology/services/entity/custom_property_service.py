"""自定义属性定义域服务（C10 余项 B3，add-ontology-c10-remaining 组 4）

om_custom_property 配置面：按 entityType 维护强类型属性定义
（propertyType 6 型裁剪，OM 15+ 型全集的等价子集，design §0/§5）。
值不迁 extension——实体经 data_plane 顶层键 PATCH 时按定义校验值形态
（``validate_patch_operations``），未命中定义的键保持 C2 自由键值放行。
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.models.collaboration import OmCustomProperty
from ontology.schemas.collaboration.collaboration import CustomPropertyCreate

# propertyType 枚举（6 型裁剪）
PROPERTY_TYPES = frozenset({"string", "int", "boolean", "markdown", "enum", "date"})


def custom_property_to_om_dict(definition: OmCustomProperty) -> dict:
    """定义出站契约（camelCase，propertyType 为 OM 形态 {name, config}）"""
    return {
        "id": definition.id,
        "entityType": definition.entity_type,
        "name": definition.name,
        "displayName": definition.display_name,
        "description": definition.description,
        "propertyType": {
            "name": definition.property_type,
            "config": definition.config or {},
        },
        "createdBy": definition.created_by,
        "updatedAt": definition.updated_at.isoformat() if definition.updated_at else None,
    }


def validate_value(definition: OmCustomProperty, value) -> None:
    """按 propertyType 校验单值形态（失败 EntityValidationError=400）

    int 排斥 bool（Python bool 是 int 子类，须显式排除）与浮点；
    date 要求严格 ISO ``YYYY-MM-DD`` 字符串。
    """
    kind = definition.property_type
    config = definition.config or {}
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise EntityValidationError(
                f"自定义属性 {definition.name} 须为整数（int），实际: {value!r}"
            )
    elif kind == "boolean":
        if not isinstance(value, bool):
            raise EntityValidationError(
                f"自定义属性 {definition.name} 须为布尔值（boolean），实际: {value!r}"
            )
    elif kind == "enum":
        options = config.get("options") or []
        if not isinstance(value, str) or value not in options:
            raise EntityValidationError(
                f"自定义属性 {definition.name} 须为枚举值 {options} 之一，实际: {value!r}"
            )
    elif kind == "date":
        if not isinstance(value, str):
            raise EntityValidationError(
                f"自定义属性 {definition.name} 须为 ISO 日期字符串（YYYY-MM-DD），实际: {value!r}"
            )
        try:
            date.fromisoformat(value)
        except ValueError as error:
            raise EntityValidationError(
                f"自定义属性 {definition.name} 须为 ISO 日期字符串（YYYY-MM-DD），实际: {value!r}"
            ) from error
    else:  # string / markdown
        if not isinstance(value, str):
            raise EntityValidationError(
                f"自定义属性 {definition.name} 须为字符串，实际: {value!r}"
            )
        max_length = config.get("maxLength")
        if isinstance(max_length, int) and len(value) > max_length:
            raise EntityValidationError(
                f"自定义属性 {definition.name} 超出 maxLength={max_length}"
            )


def extract_top_level_key(pointer: str) -> str | None:
    """JSON Pointer 顶层单段提取：``/key`` → ``key``；嵌套/非指针形态 → None

    仅顶层键命中定义才校验（customProperties 值为标量；嵌套路径属实体
    既有结构化字段，不在自定义属性域内）。
    """
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        return None
    tokens = pointer[1:].split("/")
    if len(tokens) != 1 or not tokens[0]:
        return None
    return tokens[0]


class CustomPropertyService:
    """自定义属性定义 CRUD + 实体 PATCH 值校验"""

    def _validate_property_type(self, property_type: str, config: dict | None) -> None:
        if property_type not in PROPERTY_TYPES:
            raise EntityValidationError(
                f"propertyType 枚举外: {property_type}（合法 {sorted(PROPERTY_TYPES)}）"
            )
        if property_type == "enum" and not ((config or {}).get("options")):
            raise EntityValidationError("enum 类型必须提供 config.options")

    async def create_definition(
        self, session: AsyncSession, schema: CustomPropertyCreate, *, user_id: str | None = None
    ) -> OmCustomProperty:
        """新增定义：propertyType 校验 + tenant+entityType+name 唯一（409）"""
        self._validate_property_type(schema.propertyType, schema.config)
        existing = await session.execute(
            select(OmCustomProperty).where(
                OmCustomProperty.entity_type == schema.entityType,
                OmCustomProperty.name == schema.name,
            )
        )
        if existing.scalars().first() is not None:
            raise EntityConflictError(
                f"属性定义已存在: {schema.entityType}.{schema.name}（同实体类型内 name 唯一）"
            )
        definition = OmCustomProperty(
            entity_type=schema.entityType,
            name=schema.name,
            display_name=schema.displayName,
            description=schema.description,
            property_type=schema.propertyType,
            config=schema.config or {},
            created_by=user_id,
        )
        session.add(definition)
        await session.flush([definition])
        return definition

    async def list_definitions(
        self, session: AsyncSession, *, entity_type: str | None = None
    ) -> list[OmCustomProperty]:
        """定义列表（可选 entityType 过滤，name 升序稳定排序）"""
        statement = select(OmCustomProperty).order_by(
            OmCustomProperty.name.asc(), OmCustomProperty.id.asc()
        )
        if entity_type:
            statement = statement.where(OmCustomProperty.entity_type == entity_type)
        result = await session.execute(statement)
        return list(result.scalars().all())

    async def update_definition(
        self, session: AsyncSession, definition_id: str, changes: dict, *, user_id: str | None = None
    ) -> OmCustomProperty:
        """部分更新；propertyType/config 变更时重新走类型校验，改名撞唯一约束 409"""
        definition = await session.get(OmCustomProperty, definition_id)
        if definition is None:
            raise EntityNotFoundError(f"属性定义不存在: {definition_id}")
        property_type = changes.get("propertyType") or definition.property_type
        config = changes.get("config", definition.config)
        self._validate_property_type(property_type, config)
        column_by_key = {
            "name": "name",
            "displayName": "display_name",
            "description": "description",
            "propertyType": "property_type",
            "config": "config",
        }
        for key, column in column_by_key.items():
            if key in changes and changes[key] is not None:
                setattr(definition, column, changes[key])
        new_name = changes.get("name")
        if new_name is not None and new_name != definition.name:
            existing = await session.execute(
                select(OmCustomProperty).where(
                    OmCustomProperty.entity_type == definition.entity_type,
                    OmCustomProperty.name == new_name,
                    OmCustomProperty.id != definition.id,
                )
            )
            if existing.scalars().first() is not None:
                raise EntityConflictError(
                    f"属性定义已存在: {definition.entity_type}.{new_name}（同实体类型内 name 唯一）"
                )
        if user_id is not None:
            definition.updated_by = user_id
        await session.flush([definition])
        return definition

    async def delete_definition(self, session: AsyncSession, definition_id: str) -> None:
        definition = await session.get(OmCustomProperty, definition_id)
        if definition is None:
            raise EntityNotFoundError(f"属性定义不存在: {definition_id}")
        await session.delete(definition)
        await session.flush()

    async def validate_patch_operations(
        self, session: AsyncSession, entity_type: str, operations: list[dict]
    ) -> None:
        """按定义校验 PATCH 顶层键值形态（写校验接线，design §5）

        仅校验 add/replace 的顶层单段路径；remove 不携带值、嵌套路径与
        未命中定义的键自由放行（C2 向后兼容）。租户隔离依赖 ORM 自动
        租户过滤（定义查询保留实体描述）。
        """
        if not operations:
            return
        result = await session.execute(
            select(OmCustomProperty).where(OmCustomProperty.entity_type == entity_type)
        )
        definition_by_name = {row.name: row for row in result.scalars().all()}
        if not definition_by_name:
            return
        for operation in operations:
            if operation.get("op") == "remove":
                continue
            key = extract_top_level_key(operation.get("path", ""))
            definition = definition_by_name.get(key) if key else None
            if definition is None or "value" not in operation:
                continue
            validate_value(definition, operation["value"])


custom_property_service = CustomPropertyService()
