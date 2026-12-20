"""本体应用契约（双中心改造批 A，camelCase 对齐 fork 应用形态）"""

from typing import Literal

from framework.schemas import BaseModel
from pydantic import Field


class OntologyApplicationConfig(BaseModel):
    """关联配置三组 + 图标扩展（业务域 / 关联数据源（库 FQN）/ 关联术语表 / 图标）"""

    productDomains: list[str] = Field(default_factory=list, description="业务域列表")
    metadataSources: list[str] = Field(
        default_factory=list, description="关联数据源（库 FQN 列表）"
    )
    linkedGlossaries: list[str] = Field(
        default_factory=list, description="关联术语表列表"
    )
    iconKey: str | None = Field(None, max_length=128, description="图标键")
    iconFileId: str | None = Field(None, max_length=64, description="图标文件 ID")


class OntologyApplicationCreate(BaseModel):
    """本体应用创建（name 为 3-64 位字母开头的稳定标识，创建后不可改）"""

    name: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[a-zA-Z][a-zA-Z0-9_]{2,63}$",
        description="应用标识（3-64 位，字母开头）",
    )
    displayName: str | None = Field(None, max_length=256, description="展示名")
    description: str | None = Field(None, description="描述")
    config: OntologyApplicationConfig = Field(
        default_factory=OntologyApplicationConfig, description="关联配置"
    )


class OntologyApplicationUpdate(BaseModel):
    """编辑仅 displayName/description（name 稳定标识不可改；config 编辑走独立端点）"""

    displayName: str | None = Field(None, max_length=256, description="展示名")
    description: str | None = Field(None, description="描述")


class OntologyApplicationConfigUpdate(BaseModel):
    """本体应用关联配置编辑（整体替换）"""

    config: OntologyApplicationConfig = Field(..., description="关联配置")


class OntologyApplicationResponse(BaseModel):
    """本体应用详情响应"""

    id: str = Field(..., description="应用 ID")
    name: str = Field(..., description="应用标识")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    config: OntologyApplicationConfig = Field(
        default_factory=OntologyApplicationConfig, description="关联配置"
    )
    createdAt: str | None = Field(None, description="创建时间")
    updatedAt: str | None = Field(None, description="更新时间")


class OntologyApplicationListResponse(BaseModel):
    """本体应用列表响应"""

    data: list[OntologyApplicationResponse] = Field(..., description="应用列表")
    paging: dict = Field(default_factory=dict, description="分页信息")


class ApplicationGraphRequest(BaseModel):
    """应用级图查询（fork alon applications/{name}/graph 契约）"""

    scope: Literal["application", "workspace", "all"] = Field(
        "application", description="查询范围（application/workspace/all）"
    )
    mode: Literal["model", "data"] = Field(
        "model", description="视图模式（model=建模图/data=实例图）"
    )
    limit: int = Field(1000, ge=1, le=10000, description="返回上限")
