"""glossary 实体族 OM 契约 Schema（camelCase 保真，未知 OM 字段透传）

契约保真优先（design.md D3）：字段名与 OM openmetadata-spec 一致使用
camelCase，属于项目 snake_case 规范的已登记豁免。
"""

from typing import Literal

from pydantic import Field

from framework.schemas import BaseModel

TermStatus = Literal["Draft", "Approved", "Deprecated", "Rejected"]


class GlossaryCreate(BaseModel):
    """OM glossary create 形态（name 必填，其余 OM 字段透传）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="术语表名称")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    owner: dict | None = Field(None, description="负责人（EntityReference 形态）")


class GlossaryTermCreate(BaseModel):
    """OM glossaryTerm create 形态（glossary 引用必填）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="术语名称")
    # 所属术语表：兼容 str FQN 与 EntityReference dict（OM 形态，调用方传
    # {"fullyQualifiedName": ...} 时取其 FQN——监视轮㊼同族反向案例，52 条日志）
    glossary: str | dict = Field(..., description="所属术语表（FQN 或引用 dict）")
    parent: dict | None = Field(
        None, description='父术语引用（{"fullyQualifiedName": "..."}）'
    )
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    status: TermStatus = Field("Draft", description="术语状态")
    reviewers: list[dict] | None = Field(
        None, description="评审人列表（EntityReference）"
    )
    synonyms: list[str] | None = Field(None, description="同义词列表")
    references: list[dict] | None = Field(
        None, description="引用资源列表（[{name, endpoint}]）"
    )
    mutuallyExclusive: bool = Field(False, description="同层子术语是否互斥")
