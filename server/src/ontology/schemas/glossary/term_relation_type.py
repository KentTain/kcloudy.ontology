"""术语关系类型注册表请求 Schema（C14 · OM 对等补齐）

camelCase 契约（collaboration.py 同例豁免）。
出站响应由 service 层 dict 构造（relation_type_to_dict）。
"""

from pydantic import Field

from framework.schemas import BaseModel


class RelationTypeCreate(BaseModel):
    """POST /glossaryTermRelationTypes 请求体"""

    code: str = Field(..., description="类型代码（租户内唯一，≤64）")
    displayName: str = Field(..., description="展示名")
    description: str | None = Field(None, description="类型描述")
    inverse: str | None = Field(None, description="逆关系类型 code")
    rdfPredicate: str | None = Field(None, description="RDF 谓词")
    characteristics: dict | None = Field(
        None, description='特征（首期仅 {"symmetric": bool}）'
    )
