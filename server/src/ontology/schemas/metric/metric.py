"""metric 实体 OM 契约 Schema（camelCase 保真，未知字段透传）"""

from pydantic import Field

from framework.schemas import BaseModel


class MetricCreate(BaseModel):
    """OM metric create 形态（指标为元数据定义，不含计算执行）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="指标名称")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    metricType: str | None = Field(None, description="指标类型")
    unitOfMeasurement: str | None = Field(None, description="计量单位")
    granularity: str | None = Field(None, description="统计粒度")
    expression: str | None = Field(None, description="计算表达式")
    owner: dict | None = Field(None, description="负责人（EntityReference 形态）")
    domain: str | None = Field(None, description="所属域 FQN")
