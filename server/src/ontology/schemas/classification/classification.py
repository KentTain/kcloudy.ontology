"""classification 实体族 OM 契约 Schema（camelCase 保真，未知字段透传）"""

from pydantic import Field

from framework.schemas import BaseModel


class ClassificationCreate(BaseModel):
    """OM classification create 形态"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="分类名称")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    mutuallyExclusive: bool = Field(False, description="同层子分类是否互斥")
    category: str | None = Field(None, description="分类类别")


class TagCreate(BaseModel):
    """OM tag create 形态（classification 引用必填）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="标签名称")
    classification: str = Field(..., description="所属分类 FQN")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")


class TagFeedbackCreate(BaseModel):
    """OM RecognizerFeedback 提交体（识别器建议反馈）"""

    description: str = Field(..., description="反馈说明")
    updatedBy: str | None = Field(None, description="更新人")


class TagFeedbackReview(BaseModel):
    """反馈复核体（状态机 pending → accepted/rejected，终态不可回退）"""

    status: str = Field(..., description="复核状态（accepted/rejected）")
    reviewedBy: str | None = Field(None, description="复核人")
