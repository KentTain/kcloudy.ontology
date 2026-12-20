"""质量定义实体 OM 契约 Schema（camelCase 保真，未知字段透传）"""

from pydantic import Field

from framework.schemas import BaseModel


class TestSuiteCreate(BaseModel):
    """OM testSuite create 形态（basic 形态带 basicEntityReference）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str | None = Field(None, description="套件名称")
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    basicEntityReference: str | None = Field(None, description="basic 形态关联实体 FQN")


class TestCaseCreate(BaseModel):
    """OM testCase create 形态（testSuite 缺省时按 entityLink 隐式派生 basic 套件）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    name: str = Field(..., description="用例名称")
    testSuite: str | None = Field(None, description="所属测试套件 FQN")
    entityLink: str | None = Field(
        None, description="被测实体 entityLink（如 <#E::table::pg.crm.public.orders>）"
    )
    testDefinition: str | dict | None = Field(
        None, description="测试定义（fqn 串或引用 dict）"
    )
    parameterValues: dict | None = Field(
        None, description="参数值（含阈值 threshold 等）"
    )
    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
