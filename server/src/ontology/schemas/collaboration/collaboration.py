"""任务与会话线程 OM 契约 Schema（camelCase 保真）

契约保真：字段名与 OM openmetadata-spec /v1/tasks、/v1/feed 一致使用
camelCase，属于项目 snake_case 规范的已登记豁免（glossary.py 同例）。
taskType 取子集 5 型、状态机裁剪 Open→resolve|close（design D2）。
"""

from datetime import datetime
from typing import Literal

from pydantic import Field

from framework.schemas import BaseModel

TaskType = Literal[
    "DescriptionUpdate", "TagUpdate", "RequestApproval", "GlossaryApproval", "Generic"
]
TaskCategory = Literal[
    "Approval", "DataAccess", "MetadataUpdate", "Incident", "Review", "Custom"
]
TaskPriority = Literal["Critical", "High", "Medium", "Low"]
OpenStatus = Literal["Open"]
ResolveStatus = Literal["Approved", "Rejected"]
CloseStatus = Literal["Completed", "Cancelled"]
TaskStatus = Literal["Open", "Approved", "Rejected", "Completed", "Cancelled"]
ThreadType = Literal["Conversation", "Announcement"]


class TaskCreate(BaseModel):
    """OM /v1/tasks POST 形态（about 为 entityLink，payload 携带建议值）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    type: TaskType = Field(..., description="任务类型")
    about: str = Field(..., description="关联实体 entityLink（<#E::{type}::{fqn}>）")
    name: str | None = Field(None, description="任务名称（缺省按 type+实体自动生成）")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    category: TaskCategory = Field("Custom", description="任务类别")
    priority: TaskPriority = Field("Medium", description="优先级")
    assignees: list[dict] | None = Field(
        None, description="受理人列表（[{id, name?}]）"
    )
    payload: dict | None = Field(None, description="任务负载（newValue/tags 等）")
    dueDate: datetime | None = Field(None, description="截止时间")


class TaskResolve(BaseModel):
    """OM resolveTask 形态：newValue 在处理时覆盖创建时建议值"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    resolutionType: ResolveStatus = Field(
        ..., description="处理结论（Approved/Rejected）"
    )
    comment: str | None = Field(None, description="处理意见")
    newValue: str | dict | None = Field(
        None, description="采纳的新值（覆盖创建时建议值）"
    )


class TaskClose(BaseModel):
    """close 语义（Completed/Cancelled），无实体副作用"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    status: CloseStatus = Field(..., description="关闭状态（Completed/Cancelled）")
    comment: str | None = Field(None, description="关闭说明")


class TaskCommentCreate(BaseModel):
    """任务评论新增"""

    message: str = Field(..., description="评论内容")


class TaskCommentUpdate(BaseModel):
    """任务评论编辑（仅创建人）"""

    message: str = Field(..., description="评论内容")


class ThreadCreate(BaseModel):
    """OM /v1/feed POST 建线程形态"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    type: ThreadType = Field(
        "Conversation", description="线程类型（Conversation/Announcement）"
    )
    about: str = Field(..., description="关联实体 entityLink（<#E::{type}::{fqn}>）")
    message: str = Field(..., description="消息内容")
    # OM 保留字段（Python 关键字，alias 对齐；创建人由登录态决定，透传忽略）
    from_: str | None = Field(
        None, alias="from", description="创建人（由登录态决定，透传忽略）"
    )


class ThreadPostCreate(BaseModel):
    """线程回帖"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    message: str = Field(..., description="回帖内容")


class ThreadPostUpdate(BaseModel):
    """帖子编辑（仅创建人）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    message: str = Field(..., description="回帖内容")


class ReactionToggle(BaseModel):
    """reactions 切换（C10 余项 B1 尾巴）：reactionType 8 型枚举由 service 校验（400）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    reactionType: str = Field(..., description="表情类型（8 型枚举）")


class AnnouncementCreate(BaseModel):
    """公告创建（C10 余项 B1 尾巴）：startTime/endTime 为 OM epoch 毫秒口径"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="公告名称")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述（Markdown）")
    entityLink: str = Field(..., description="关联实体 entityLink（<#E::type::fqn>）")
    startTime: int = Field(..., description="开始时间（epoch 毫秒）")
    endTime: int = Field(..., description="结束时间（epoch 毫秒）")


class TaskFormFieldCreate(BaseModel):
    """任务表单字段定义新增（IntakeForms 简化等价，design §4）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    taskType: str = Field(..., description="适用任务类型")
    name: str = Field(..., description="字段名")
    label: str = Field(..., description="字段标签")
    control: str = Field("input", description="控件类型（input/select 等）")
    required: bool = Field(False, description="是否必填")
    options: list[dict] | None = Field(
        None, description="选项列表（[{label, value}]，select 用）"
    )
    sortOrder: int = Field(0, description="排序号")


class TaskFormFieldUpdate(BaseModel):
    """任务表单字段定义编辑（部分更新）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str | None = Field(None, description="字段名")
    label: str | None = Field(None, description="字段标签")
    control: str | None = Field(None, description="控件类型")
    required: bool | None = Field(None, description="是否必填")
    options: list[dict] | None = Field(
        None, description="选项列表（[{label, value}]，select 用）"
    )
    sortOrder: int | None = Field(None, description="排序号")


class CustomPropertyCreate(BaseModel):
    """自定义属性定义新增（C10 余项 B3，design §5）

    propertyType ∈ string/int/boolean/markdown/enum/date；config 承载
    enum 的 options、string 的 maxLength。值仍走 C2 顶层键值写路。
    """

    model_config = {**BaseModel.model_config, "extra": "allow"}

    entityType: str = Field(..., description="适用实体类型")
    name: str = Field(..., description="属性名")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    propertyType: str = Field(
        ..., description="属性值类型（string/int/boolean/markdown/enum/date）"
    )
    config: dict | None = Field(
        None, description="类型配置（enum 的 options、string 的 maxLength）"
    )


class CustomPropertyUpdate(BaseModel):
    """自定义属性定义编辑（部分更新）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str | None = Field(None, description="属性名")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    propertyType: str | None = Field(None, description="属性值类型")
    config: dict | None = Field(None, description="类型配置")
