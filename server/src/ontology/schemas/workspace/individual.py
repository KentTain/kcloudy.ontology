"""工作区实例（ABox）契约（双中心批 C1，对齐 fork individuals 形态）

class 为 Python 保留字，字段名 class_ + CamelCase 别名 "class"（OM 契约
形态），framework BaseModel populate_by_name 双向兼容。
"""

from framework.schemas import BaseModel
from pydantic import Field


class IndividualCreate(BaseModel):
    """实例创建（class_ 为所属本体类 URI）"""

    class_: str = Field(alias="class", description="所属本体类 URI")
    businessKey: str | None = Field(None, description="业务键")
    name: str | None = Field(None, description="实例名称")
    sourceSystem: str | None = Field(None, description="来源系统")
    properties: dict = Field(default_factory=dict, description="实例属性键值")


class IndividualUpdate(BaseModel):
    """实例编辑（乐观锁 expectedVersion）"""

    class_: str = Field(alias="class", description="所属本体类 URI")
    businessKey: str | None = Field(None, description="业务键")
    name: str | None = Field(None, description="实例名称")
    sourceSystem: str | None = Field(None, description="来源系统")
    properties: dict = Field(default_factory=dict, description="实例属性键值")
    expectedVersion: int = Field(..., description="乐观锁版本号")


class IndividualGenerate(BaseModel):
    """同步批量生成（fork generate）：rows 非空对象数组；mappings 可空"""

    class_: str = Field(alias="class", description="所属本体类 URI")
    rows: list[dict] = Field(..., description="行数据对象数组")
    businessKeyField: str | None = Field(None, description="业务键字段名")
    sourceSystem: str | None = Field(None, description="来源系统")
    mappings: list[dict] = Field(default_factory=list, description="字段→属性映射列表")
