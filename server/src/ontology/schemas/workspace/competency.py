"""能力问题（CQ）契约（双中心批 G，camelCase 对齐 fork 形态；批 E 扩展结构化模型）"""

from typing import Literal

from framework.schemas import BaseModel
from pydantic import Field


class CompetencyQuestionSave(BaseModel):
    """有 kind 为结构化问题；仅有 sparql 为 legacy SPARQL 模式（宽读严写）"""

    name: str = Field(..., description="问题名称")
    description: str | None = Field(None, description="描述")
    sparql: str | None = Field(None, description="SPARQL 查询（legacy 模式）")
    expectedVersion: int | None = Field(None, description="乐观锁版本号")
    kind: Literal["list", "filter", "relationship"] | None = Field(
        None, description="结构化问题类别（list/filter/relationship）"
    )
    classUri: str | None = Field(None, description="类 URI")
    propertyUri: str | None = Field(None, description="属性 URI")
    operator: str | None = Field(None, description="比较运算符")
    value: str | None = Field(None, description="比较值")
    assertion: str | None = Field(None, description="断言类型")
    expectedCount: int | None = Field(None, ge=0, le=5000, description="期望数量断言")
    # legacy 期望为 dict；结构化 exact 断言为 URI 列表（≤5000）
    expected: list[str] | dict | None = Field(
        None, description="期望结果（legacy dict 或结构化 exact URI 列表）"
    )
    purpose: str | None = Field(None, description="问题目的")
    required: bool = Field(False, description="是否必答")


class CompetencyQuestionCreate(CompetencyQuestionSave):
    """CQ 创建（继承 Save 全字段；expectedVersion 服务端管理，创建时不收）"""

    expectedVersion: int | None = Field(
        None, exclude=True, description="乐观锁版本号（服务端管理）"
    )
