"""工作区 TBox 建模契约（T14，camelCase 对齐 fork OntologyModelService 形态）"""

from typing import Any, Literal

from framework.schemas import BaseModel
from pydantic import Field


class GlossaryTermRef(BaseModel):
    """业务术语绑定引用（提交只发 id；fqn/name/version 仅服务端快照读回）"""

    id: str = Field(..., description="术语 ID")
    fqn: str | None = Field(None, description="术语 FQN（服务端快照读回）")
    name: str | None = Field(None, description="术语名称（服务端快照读回）")
    version: int | None = Field(None, description="术语版本（服务端快照读回）")


class WorkspaceClassCreate(BaseModel):
    """本体类创建（TBox 类节点）"""

    name: str = Field(..., description="类名")
    label: str = Field(..., description="展示标签")
    comment: str | None = Field(None, description="备注说明")
    parentClass: list[str] = Field(default_factory=list, description="父类 URI 列表")
    glossaryTerms: list[GlossaryTermRef] | None = Field(
        None, description="绑定的业务术语引用"
    )
    refreshGlossaryTerms: bool = Field(False, description="是否重算术语绑定")


class WorkspaceClassUpdate(BaseModel):
    """本体类编辑（乐观锁 expectedVersion）"""

    name: str = Field(..., description="类名")
    label: str = Field(..., description="展示标签")
    comment: str | None = Field(None, description="备注说明")
    parentClass: list[str] = Field(default_factory=list, description="父类 URI 列表")
    glossaryTerms: list[GlossaryTermRef] | None = Field(
        None, description="绑定的业务术语引用"
    )
    refreshGlossaryTerms: bool = Field(False, description="是否重算术语绑定")
    expectedVersion: int = Field(..., description="乐观锁版本号")


class WorkspacePropertyCreate(BaseModel):
    """本体属性创建（DATATYPE 数据属性 / OBJECT 对象属性）"""

    name: str = Field(..., description="属性名")
    label: str = Field(..., description="展示标签")
    comment: str | None = Field(None, description="备注说明")
    propertyType: Literal["DATATYPE", "OBJECT"] = Field(
        ..., description="属性类型（DATATYPE=数据属性/OBJECT=对象属性）"
    )
    domain: list[str] = Field(default_factory=list, description="定义域类 URI 列表")
    range: list[str] = Field(default_factory=list, description="值域类 URI 列表")
    glossaryTerms: list[GlossaryTermRef] | None = Field(
        None, description="绑定的业务术语引用"
    )
    refreshGlossaryTerms: bool = Field(False, description="是否重算术语绑定")


class WorkspacePropertyUpdate(WorkspacePropertyCreate):
    """本体属性编辑（乐观锁 expectedVersion）"""

    expectedVersion: int = Field(..., description="乐观锁版本号")


class SemanticQueryRequest(BaseModel):
    """语义查询请求（T15，fork query/semantic 去 applicationId 形态）"""

    query: str = Field(..., description="语义查询文本")
    entityType: str | None = Field(None, description="限定实体类型")
    limit: int = Field(10, description="返回条数上限")
    multiHop: bool = Field(False, description="是否多跳扩展")
    maxHops: int = Field(2, description="最大跳数")
    includeShared: bool = Field(False, description="是否包含共享库")


class ExplainRequest(BaseModel):
    """证据链请求（T15）"""

    entity: str = Field(..., description="实体 FQN 或 URI")
    limit: int = Field(20, description="证据条数上限")
    includeShared: bool = Field(False, description="是否包含共享库")


class RelationshipRequest(BaseModel):
    """关系路径请求（T15；from 为 Python 保留字走 alias）"""

    from_: str = Field(alias="from", description="起始实体")
    to: str = Field(..., description="目标实体")
    maxHops: int = Field(2, description="最大跳数")
    limit: int = Field(5, description="路径条数上限")
    includeShared: bool = Field(False, description="是否包含共享库")


class WorkspaceRuleCreate(BaseModel):
    """推理规则契约（T16，fork OntologyRuleService camelCase 形态）"""

    name: str = Field(..., description="规则名称")
    language: str = Field("SPARQL", description="规则语言（SPARQL 等）")
    content: str = Field(..., description="规则内容")
    description: str | None = Field(None, description="描述")
    status: str = Field("DRAFT", description="状态（DRAFT/ACTIVE 等）")


class WorkspaceRuleUpdate(WorkspaceRuleCreate):
    """推理规则编辑（乐观锁 expectedVersion）"""

    expectedVersion: int = Field(..., description="乐观锁版本号")


class WorkspaceRuleExecute(BaseModel):
    """规则执行请求（maxAppliedTriples 空缺走服务端默认 5000）"""

    maxAppliedTriples: int | None = Field(None, description="应用三元组上限")


class WorkspaceConceptSchemeCreate(BaseModel):
    """SKOS 体系契约（T17，fork OntologyConceptSchemeService camelCase 形态）"""

    prefLabel: str = Field(..., description="首选标签")
    description: str | None = Field(None, description="描述")
    status: str = Field("DRAFT", description="状态（DRAFT/ACTIVE 等）")


class WorkspaceConceptSchemeUpdate(WorkspaceConceptSchemeCreate):
    """SKOS 体系编辑（乐观锁 expectedVersion）"""

    expectedVersion: int = Field(..., description="乐观锁版本号")


class WorkspaceConceptCreate(BaseModel):
    """SKOS 概念契约（T17；scheme/broader/narrower 接受资源 id 或 URI）"""

    prefLabel: str = Field(..., description="首选标签")
    altLabel: list[str] = Field(default_factory=list, description="可替代标签列表")
    definition: list[str] = Field(default_factory=list, description="定义文本列表")
    scheme: str | None = Field(None, description="所属体系（资源 id 或 URI）")
    broader: list[str] = Field(
        default_factory=list, description="上位概念列表（资源 id 或 URI）"
    )
    narrower: list[str] = Field(
        default_factory=list, description="下位概念列表（资源 id 或 URI）"
    )
    status: str = Field("DRAFT", description="状态（DRAFT/ACTIVE 等）")


class WorkspaceConceptUpdate(WorkspaceConceptCreate):
    """SKOS 概念编辑（乐观锁 expectedVersion）"""

    expectedVersion: int = Field(..., description="乐观锁版本号")


class WorkspaceGlossaryTermImport(BaseModel):
    """术语库导入的源术语投影（T17，前端从 glossary API 字段映射后提交）"""

    fqn: str | None = Field(None, description="术语 FQN")
    fullyQualifiedName: str | None = Field(
        None, description="术语全限定名（OM 原始形态）"
    )
    name: str | None = Field(None, description="术语名称")
    displayName: str | None = Field(None, description="展示名")
    parentFqn: str | None = Field(None, description="父术语 FQN")
    parent: str | None = Field(None, description="父术语名称")
    description: str | None = Field(None, description="描述")
    synonyms: list[str] = Field(default_factory=list, description="同义词列表")


class WorkspaceConceptImport(BaseModel):
    """术语库导入请求（T17，fork importFromGlossary 去 applicationId 形态）"""

    glossary: dict[str, Any] | None = Field(
        None, description="源术语表引用（dict 形态）"
    )
    glossaryFqn: str | None = Field(None, description="源术语表 FQN")
    glossaryName: str | None = Field(None, description="源术语表名称")
    terms: list[WorkspaceGlossaryTermImport] = Field(
        default_factory=list, description="待导入术语列表"
    )


class WorkspaceMappingCreate(BaseModel):
    """字段→本体属性映射契约（T18；targetProperty 接受资源 id 或 URI，服务端规范化）"""

    sourceField: str = Field(..., description="源字段名")
    targetProperty: str = Field(..., description="目标本体属性（资源 id 或 URI）")
    sourceType: str | None = Field(None, description="源数据类型")
    confidence: float | None = Field(
        default=None, ge=0, le=1, description="置信度（0-1）"
    )
    status: str = Field("DRAFT", description="状态（DRAFT/ACTIVE 等）")


class WorkspaceMappingUpdate(WorkspaceMappingCreate):
    """字段→本体属性映射编辑（乐观锁 expectedVersion）"""

    expectedVersion: int = Field(..., description="乐观锁版本号")


class WorkspaceMappingReview(BaseModel):
    """映射审核动作（本体中心详情与映射治理增强 批 A；版本冲突 409）"""

    decision: str = Field(..., description="审核结论（ACCEPTED/REJECTED）", pattern="^(ACCEPTED|REJECTED)$")
    comment: str | None = Field(None, description="审核意见（驳回必填）")
    expectedVersion: int = Field(..., description="乐观锁版本号")


class WorkspaceMappingSuggestField(BaseModel):
    """推荐输入字段投影（T18；samples/glossaryTerms 为可选工作区证据信号）"""

    name: str = Field(..., description="字段名")
    description: str | None = Field(None, description="字段描述")
    dataType: str | None = Field(None, description="字段数据类型")
    samples: list[str] = Field(default_factory=list, description="样本值列表")
    glossaryTerms: list[str] = Field(default_factory=list, description="候选术语列表")


class WorkspaceMappingSuggest(BaseModel):
    """映射推荐请求（T18，fork suggest 去 applicationId 形态；确定性评分不落盘）"""

    fields: list[WorkspaceMappingSuggestField] = Field(
        default_factory=list, description="输入字段列表"
    )


class WorkspaceArtifactCreate(BaseModel):
    """本体文件库工件契约（T19，fork workspace/artifacts 形态；源文件整文提交）"""

    name: str | None = Field(None, description="工件名称")
    artifactType: str = Field(
        "ONTOLOGY", description="工件类型（ONTOLOGY/SHACL 形状等）"
    )
    format: Literal["TURTLE", "RDFXML", "JSONLD", "NTRIPLES"] = Field(
        "TURTLE", description="RDF 序列化格式"
    )
    content: str = Field(..., description="工件源文件内容")


class WorkspaceArtifactUpdate(WorkspaceArtifactCreate):
    """本体工件编辑（乐观锁 expectedVersion）"""

    expectedVersion: int = Field(..., description="乐观锁版本号")


class WorkspaceReleaseCreate(BaseModel):
    """版本快照创建（T20，fork workspace/releases 形态；快照→approve→publish 流）"""

    version: str = Field(..., description="版本号")
    notes: str | None = Field(None, description="版本说明")


class WorkspaceReleaseApprove(BaseModel):
    """版本快照审核（reviewer 必填，fork 同律）"""

    reviewer: str = Field(..., description="审核人")
    comment: str | None = Field(None, description="审核意见")


class WorkspaceRdfValidate(BaseModel):
    """RDF/OWL 结构校验请求（T21；content 缺省=CONSTRUCT 工作区主图）"""

    content: str | None = Field(
        None, description="被校验 RDF 内容（缺省=CONSTRUCT 工作区主图）"
    )
    format: str | None = Field(None, description="RDF 序列化格式")
    requireOntologyDeclaration: bool | None = Field(
        None, description="是否要求本体声明"
    )


class WorkspaceShaclValidate(BaseModel):
    """SHACL 校验请求（T21；形状三来源：内联 shapeContent/工件 shapeArtifactId/共享形状图）"""

    content: str | None = Field(None, description="被校验 RDF 内容")
    format: str | None = Field(None, description="RDF 序列化格式")
    shapeContent: str | None = Field(None, description="内联 SHACL 形状内容")
    shapeFormat: str | None = Field(None, description="形状序列化格式")
    shapeArtifactId: str | None = Field(None, description="形状工件 ID")


class WorkspaceInferenceRun(BaseModel):
    """RDFS/OWL RL 推理请求（T21；content 缺省=工作区主图+本体图合并）"""

    content: str | None = Field(
        None, description="RDF 内容（缺省=工作区主图+本体图合并）"
    )
    format: str | None = Field(None, description="RDF 序列化格式")
    inferenceLevel: str | None = Field(None, description="推理级别")
    materialize: bool | None = Field(None, description="是否物化推理结果")
    maxMaterializedTriples: int | None = Field(None, description="物化三元组上限")
