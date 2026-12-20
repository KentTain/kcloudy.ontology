"""资产实体族 OM 契约 Schema（camelCase 保真，未知字段透传）"""

from pydantic import Field

from framework.schemas import BaseModel


class AssetCreate(BaseModel):
    """资产 create 形态：parent = 父容器 FQN（服务/库/Schema/集合）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="资产名称")
    parent: str = Field(..., description="父容器 FQN（服务/库/Schema/集合）")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    owner: dict | None = Field(None, description="负责人（EntityReference 形态）")
