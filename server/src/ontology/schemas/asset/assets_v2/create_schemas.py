"""九类资产 v2 create Schema（OM CreateXxx 关键字段面 + 透传）

设计（design.md 风险对策）：同构单表弱化字段约束由每类独立 payload
Schema 补偿——关键字段强类型校验，OM 其余字段 extra=allow 透传进 payload。
"""

from typing import Literal

from pydantic import Field

from framework.schemas import BaseModel


class V2AssetCreateBase(BaseModel):
    """v2 资产公共字段（OM CreateXxx 通用项）"""

    model_config = {**BaseModel.model_config, "extra": "allow"}

    displayName: str | None = Field(None, description="展示名")
    description: str | None = Field(None, description="描述")
    owner: dict | None = Field(None, description="负责人（EntityReference 形态）")
    tags: list[dict] | None = Field(None, description="标签列表")
    extension: dict | None = Field(None, description="扩展属性")


class TopicCreate(V2AssetCreateBase):
    """OM CreateTopic：schemaText/partitions 等消息主题特征"""

    name: str = Field(..., description="主题名称")
    parent: str = Field(..., description="父容器 FQN")
    partitions: int | None = Field(None, description="分区数")
    schemaText: str | None = Field(None, description="Schema 文本")
    messageType: str | None = Field(None, description="消息类型（如 JSON/AVRO）")
    cleanupPolicies: list[str] | None = Field(
        None, description="清理策略（如 delete/compact）"
    )
    retentionSize: int | None = Field(None, description="保留大小（字节）")
    maximumMessageSize: int | None = Field(None, description="单条消息最大字节数")
    replicationFactor: int | None = Field(None, description="副本数")


class PipelineCreate(V2AssetCreateBase):
    """OM CreatePipeline：tasks/调度窗口等编排特征"""

    name: str = Field(..., description="管线名称")
    parent: str = Field(..., description="父容器 FQN")
    sourceUrl: str | None = Field(None, description="来源页面 URL")
    tasks: list[dict] | None = Field(None, description="任务列表")
    concurrency: int | None = Field(None, description="并发数")
    pipelineLocation: str | None = Field(
        None, description="管线位置（如 Airflow DAG 路径）"
    )
    startDate: int | None = Field(None, description="开始时间（epoch 毫秒）")
    endDate: int | None = Field(None, description="结束时间（epoch 毫秒）")
    scheduleInterval: str | None = Field(None, description="调度间隔（如 cron 表达式）")


class MlModelCreate(V2AssetCreateBase):
    """OM CreateMlModel：algorithm 必填 + 特征/超参/目标"""

    name: str = Field(..., description="模型名称")
    parent: str = Field(..., description="父容器 FQN")
    algorithm: str = Field(..., description="算法名称")
    mlFeatures: list[dict] | None = Field(None, description="模型特征列表")
    mlHyperParameters: dict | None = Field(None, description="超参数")
    target: str | None = Field(None, description="预测目标")
    server: dict | None = Field(None, description="模型服务部署信息")
    dashboard: str | None = Field(None, description="关联看板 FQN")


class ContainerCreate(V2AssetCreateBase):
    """OM CreateContainer：对象存储容器统计与格式"""

    name: str = Field(..., description="容器名称")
    parent: str = Field(..., description="父容器 FQN")
    prefix: str | None = Field(None, description="对象前缀")
    numberOfObjects: int | None = Field(None, description="对象数量")
    size: int | None = Field(None, description="存储大小（字节）")
    fileFormats: list[str] | None = Field(None, description="文件格式列表")
    partitioned: bool | None = Field(None, description="是否分区")
    dataModel: dict | None = Field(None, description="数据模型定义")


class StoredProcedureCreate(V2AssetCreateBase):
    """OM CreateStoredProcedure：代码体与方言（父 = databaseSchema FQN）"""

    name: str = Field(..., description="存储过程名称")
    parent: str = Field(..., description="父容器 FQN（databaseSchema）")
    # OM CreateStoredProcedure.storedProcedureCode 是 StoredProcedureCode
    # 对象（vendor bulk sink 序列化为 {language, code} dict 直传）——
    # str|dict 双收兼容存量调用方（2026-11-09 监视轮 ㉚：dict 被 str 契约拒
    # → bulk 500、hr_metadata_ingestion failed）
    storedProcedureCode: str | dict | None = Field(
        None, description="存储过程代码（str 或 {language, code} dict）"
    )
    language: str | None = Field(None, description="代码语言（方言）")


class QueryCreate(V2AssetCreateBase):
    """OM CreateQuery：无父容器，name 缺省由 query 文本派生"""

    query: str = Field(..., description="查询 SQL 文本")
    name: str | None = Field(None, description="名称（缺省由 query 文本派生）")
    duration: float | None = Field(None, description="执行时长（秒）")
    users: list[str] | None = Field(None, description="使用用户列表")
    queryUsedIn: list[dict] | None = Field(None, description="被使用的下游资产引用")
    queryDate: int | None = Field(None, description="查询日期")
    excludedSourceDatabases: list[str] | None = Field(
        None, description="排除的源数据库列表"
    )


class DashboardDataModelCreate(V2AssetCreateBase):
    """OM CreateDashboardDataModel：列定义与模型类型"""

    name: str = Field(..., description="数据模型名称")
    parent: str = Field(..., description="父容器 FQN")
    columns: list[dict] | None = Field(None, description="列定义列表")
    dataModelType: str | None = Field(None, description="数据模型类型")


class SearchIndexCreate(V2AssetCreateBase):
    """OM CreateSearchIndex：字段结构与检索调优"""

    name: str = Field(..., description="索引名称")
    parent: str = Field(..., description="父容器 FQN")
    fields: list[dict] | None = Field(None, description="字段结构列表")
    searchTerm: str | None = Field(None, description="检索字段")
    boost: float | None = Field(None, description="检索权重")


class ChartCreate(V2AssetCreateBase):
    """OM CreateChart：图表类型与来源页（独立可 CRUD 实体，
    与 dashboard.payload 内嵌 charts 数组的读取行为并存）"""

    name: str = Field(..., description="图表名称")
    parent: str = Field(..., description="父容器 FQN")
    chartType: str | None = Field(None, description="图表类型")
    sourceUrl: str | None = Field(None, description="来源页面 URL")


TOPIC_CREATE = TopicCreate
PIPELINE_CREATE = PipelineCreate
MLMODEL_CREATE = MlModelCreate
CONTAINER_CREATE = ContainerCreate
STORED_PROCEDURE_CREATE = StoredProcedureCreate
QUERY_CREATE = QueryCreate
DASHBOARD_DATA_MODEL_CREATE = DashboardDataModelCreate
SEARCH_INDEX_CREATE = SearchIndexCreate
CHART_CREATE = ChartCreate


class DirectoryCreate(V2AssetCreateBase):
    """OM CreateDirectory：目录树（父 = driveService 根目录或上级 directory）"""

    name: str = Field(..., description="目录名称")
    parent: str = Field(..., description="父容器 FQN（driveService 根目录或上级目录）")
    directoryType: (
        Literal[
            "Root",
            "MyDrive",
            "SharedDrive",
            "TeamDrive",
            "Folder",
            "SharePointSite",
            "SharePointLibrary",
        ]
        | None
    ) = Field(None, description="目录类型（Root/MyDrive/SharedDrive 等）")
    path: str | None = Field(None, description="目录路径")
    isShared: bool | None = Field(None, description="是否共享")
    numberOfFiles: int | None = Field(None, description="文件数量")
    numberOfSubDirectories: int | None = Field(None, description="子目录数量")
    totalSize: int | None = Field(None, description="总大小（字节）")


class FileCreate(V2AssetCreateBase):
    """OM CreateFile：文件资产（父 = directory FQN）"""

    name: str = Field(..., description="文件名称")
    parent: str = Field(..., description="父容器 FQN（directory）")
    fileType: (
        Literal[
            "Document",
            "Spreadsheet",
            "Presentation",
            "Image",
            "Video",
            "Audio",
            "PDF",
            "Archive",
            "Code",
            "Data",
            "CSV",
            "Text",
            "Other",
        ]
        | None
    ) = Field(None, description="文件类型（Document/Image 等）")
    mimeType: str | None = Field(None, description="MIME 类型")
    fileExtension: str | None = Field(None, description="文件扩展名")
    path: str | None = Field(None, description="文件路径")
    size: int | None = Field(None, description="文件大小（字节）")
    checksum: str | None = Field(None, description="校验和")
    webViewLink: str | None = Field(None, description="在线预览链接")
    downloadLink: str | None = Field(None, description="下载链接")


class SpreadsheetCreate(V2AssetCreateBase):
    """OM CreateSpreadsheet：电子表格（父 = directory FQN；worksheets 派生引用不收）"""

    name: str = Field(..., description="电子表格名称")
    parent: str = Field(..., description="父容器 FQN（directory）")
    mimeType: str | None = Field(None, description="MIME 类型")
    path: str | None = Field(None, description="文件路径")
    driveFileId: str | None = Field(None, description="网盘文件 ID")
    size: int | None = Field(None, description="文件大小（字节）")
    fileVersion: str | None = Field(None, description="文件版本")


class WorksheetCreate(V2AssetCreateBase):
    """OM CreateWorksheet：工作表（父 = spreadsheet FQN）"""

    name: str = Field(..., description="工作表名称")
    parent: str = Field(..., description="父容器 FQN（spreadsheet）")
    worksheetId: str | None = Field(None, description="工作表 ID")
    index: int | None = Field(None, description="工作表序号")
    rowCount: int | None = Field(None, description="行数")
    columnCount: int | None = Field(None, description="列数")


V2_ASSET_CREATE_SCHEMAS: dict[str, type[V2AssetCreateBase]] = {
    "topic": TopicCreate,
    "pipeline": PipelineCreate,
    "mlmodel": MlModelCreate,
    "container": ContainerCreate,
    "storedProcedure": StoredProcedureCreate,
    "query": QueryCreate,
    "dashboardDataModel": DashboardDataModelCreate,
    "searchIndex": SearchIndexCreate,
    "chart": ChartCreate,
    "file": FileCreate,
    "directory": DirectoryCreate,
    "spreadsheet": SpreadsheetCreate,
    "worksheet": WorksheetCreate,
}
