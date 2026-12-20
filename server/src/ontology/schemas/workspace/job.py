"""本体异步任务契约（双中心批 E，camelCase 对齐 alon jobs 形态）"""

from typing import Literal

from framework.schemas import BaseModel
from pydantic import Field

JobType = Literal[
    "INFERENCE", "INDIVIDUAL_GENERATION", "SHACL_VALIDATION", "RELEASE_PUBLISH"
]


class InferenceJobPayload(BaseModel):
    """推理任务（fork jobs/inference）：外部输入与物化互斥"""

    inferenceLevel: Literal["NONE", "RDFS", "OWL_LITE", "OWL_DL"] = Field(
        "RDFS", description="推理级别"
    )
    reasonerProvider: Literal["JENA", "HERMIT"] | None = Field(
        None, description="推理器（JENA/HERMIT）"
    )
    content: str | None = Field(None, description="RDF 内容（外部输入，与物化互斥）")
    format: str | None = Field(None, description="RDF 序列化格式")
    materialize: bool = Field(False, description="是否物化推理结果")
    maxMaterializedTriples: int = Field(
        5000, ge=1, le=50000, description="物化三元组上限"
    )


class IndividualGenerationJobPayload(BaseModel):
    """实例批量生成任务负载（fork generate 形态同构）"""

    class_: str = Field(alias="class", description="所属本体类 URI")
    rows: list[dict] = Field(..., description="行数据对象数组")
    businessKeyField: str | None = Field(None, description="业务键字段名")
    sourceSystem: str | None = Field(None, description="来源系统")
    mappings: list[dict] = Field(default_factory=list, description="字段→属性映射列表")


class ShaclValidationJobPayload(BaseModel):
    """SHACL 校验任务负载"""

    scope: str = Field("workspace", description="校验范围")
    content: str | None = Field(None, description="被校验 RDF 内容（缺省取工作区主图）")
    shapeContent: str | None = Field(
        None, description="SHACL 形状内容（缺省取共享形状图）"
    )


class ReleasePublishJobPayload(BaseModel):
    """版本发布任务负载"""

    releaseId: str = Field(..., description="待发布版本快照 ID")
