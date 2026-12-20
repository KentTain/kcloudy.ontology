"""domain 实体族 OM 契约 Schema（camelCase 保真，未知字段透传）"""

from pydantic import Field

from framework.schemas import BaseModel


class DomainCreate(BaseModel):
    """OM domain create 形态（parent 为父域 FQN，可选）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="域名称")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    domainType: str | None = Field(None, description="域类型（OM DomainType）")
    parent: str | None = Field(None, description="父域 FQN")
    experts: list[dict] | None = Field(
        None, description="领域专家列表（EntityReference）"
    )
    owner: dict | None = Field(None, description="负责人（EntityReference 形态）")


class DataProductCreate(BaseModel):
    """OM dataProduct create 形态（domain 引用必填）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="数据产品名称")
    domain: str = Field(..., description="所属域 FQN")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    owner: dict | None = Field(None, description="负责人（EntityReference 形态）")
