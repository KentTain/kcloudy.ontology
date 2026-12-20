"""dataContract 实体 OM 契约 Schema（camelCase 保真，区块字段透传）"""

from pydantic import Field

from framework.schemas import BaseModel


class DataContractCreate(BaseModel):
    """OM dataContract create 形态（entity 引用必填，schema/sla/semantics 等透传）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="契约名称")
    entity: dict = Field(..., description="关联实体引用（EntityReference 形态）")
