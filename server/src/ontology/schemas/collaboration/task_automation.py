"""任务自动化规则请求 Schema（C14 · OM 对等补齐，camelCase 契约豁免同例）"""

from pydantic import Field

from framework.schemas import BaseModel


class AutomationRuleCreate(BaseModel):
    """POST /taskAutomationRules 请求体"""

    name: str = Field(..., description="规则名称（租户内唯一，≤128）")
    description: str | None = Field(None, description="规则描述")
    entityType: str = Field(..., description="触发实体类型（glossaryTerm 首期）")
    changeTypes: list[str] = Field(
        ..., description='触发变更类型 ["Created","Updated"]'
    )
    conditionFilter: dict | None = Field(
        None, description='条件过滤（首期 payload 字段等值 {"field","op","value"}）'
    )
    taskType: str = Field(..., description="任务类型（TaskType 子集）")
    assigneeStrategy: str = Field(
        ..., description="受理人解析：reviewers | owner | fixed"
    )
    fixedAssignees: list[dict] | None = Field(
        None, description="fixed 策略受理人 [{id,name}]"
    )
    enabled: bool = Field(True, description="是否启用")


class AutomationRuleUpdate(BaseModel):
    """PUT /taskAutomationRules/{id} 请求体（部分更新，未给字段保持原值）"""

    name: str | None = Field(None, description="规则名称")
    description: str | None = Field(None, description="规则描述")
    entityType: str | None = Field(
        None, description="触发实体类型（glossaryTerm 首期）"
    )
    changeTypes: list[str] | None = Field(
        None, description='触发变更类型 ["Created","Updated"]'
    )
    conditionFilter: dict | None = Field(
        None, description='条件过滤（首期 payload 字段等值 {"field","op","value"}）'
    )
    taskType: str | None = Field(None, description="任务类型（TaskType 子集）")
    assigneeStrategy: str | None = Field(
        None, description="受理人解析：reviewers | owner | fixed"
    )
    fixedAssignees: list[dict] | None = Field(
        None, description="fixed 策略受理人 [{id,name}]"
    )
    enabled: bool | None = Field(None, description="是否启用")
