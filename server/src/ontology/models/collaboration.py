"""协作域模型：讨论串 / 任务 / 公告 / 自定义属性 / 表单字段 / 任务自动化规则"""

from datetime import datetime
from sqlalchemy import ARRAY, Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel


ASSIGNEE_STRATEGIES = ("reviewers", "owner", "fixed")


class OmThread(BaseModel, TenantMixin):
    """实体会话线程：about 为 OM entityLink `<#E::{type}::{fqn}>`"""

    __tablename__ = "om_thread"
    __table_comment__ = "实体会话线程"

    type: Mapped[str] = mapped_column(String(32), nullable=False, comment="Conversation/Announcement（预留）")
    about: Mapped[str] = mapped_column(String(2048), nullable=False, comment="OM entityLink")
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="目标实体类型")
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="目标实体 ID")
    message: Mapped[str] = mapped_column(Text, nullable=False, comment="首帖内容（Markdown）")
    posts_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="帖子数（不含首帖）")
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="会话是否已收束")
    reactions: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]",
        comment="线程级 reactions [{reactionType,user,reactedAt}]（019 补列）",
    )
    created_by: Mapped[str] = mapped_column(String(256), nullable=False, comment="创建人（iam 用户 ID）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index("ix_om_thread_entity", "tenant_id", "entity_type", "entity_id", "created_at"),
            Index("ix_om_thread_recent", "tenant_id", "created_at"),
            {"comment": cls.__table_comment__},
        )


class OmThreadPost(BaseModel, TenantMixin):
    """线程帖子：reactions 字段预留不做交互"""

    __tablename__ = "om_thread_post"
    __table_comment__ = "线程回帖"

    thread_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="所属线程")
    message: Mapped[str] = mapped_column(Text, nullable=False, comment="帖子内容（Markdown）")
    reactions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, comment="reactions 预留")
    created_by: Mapped[str] = mapped_column(String(256), nullable=False, comment="发帖人（iam 用户 ID）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (Index("ix_om_thread_post_thread", "tenant_id", "thread_id", "created_at"), {"comment": cls.__table_comment__})


class OmTask(BaseModel, TenantMixin):
    """任务：Open → resolve(Approved|Rejected) | close(Completed|Cancelled)，终态不可逆

    assignee_ids 为 assignees jsonb 的 ID 反规范化列（ARRAY + GIN），
    规避 JSONB containment 参数二次 dumps 陷阱（实施记录 §19 记档）。
    """

    __tablename__ = "om_task"
    __table_comment__ = "协作任务"

    name: Mapped[str] = mapped_column(String(256), nullable=False, comment="任务名称（缺省自动生成）")
    display_name: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="展示名")
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment="任务说明")
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="Custom", comment="Approval/DataAccess/MetadataUpdate/Incident/Review/Custom")
    type: Mapped[str] = mapped_column(String(64), nullable=False, comment="DescriptionUpdate/TagUpdate/RequestApproval/GlossaryApproval/Generic")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Open", comment="Open/Approved/Rejected/Completed/Cancelled")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="Medium", comment="Critical/High/Medium/Low")
    about: Mapped[str] = mapped_column(String(2048), nullable=False, comment="OM entityLink")
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="目标实体类型")
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="目标实体 ID")
    entity_fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="目标实体 FQN")
    assignees: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, comment="受派人引用 [{id,name}]")
    assignee_ids: Mapped[list] = mapped_column(
        ARRAY(String(36)), nullable=False, default=list, comment="受派人 ID 反规范化（过滤索引列）"
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="建议值（newValue/tags 等）")
    resolution: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="{type,resolvedBy,resolvedAt,comment}"
    )
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, comment="截止时间")
    comment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="任务评论数")
    created_by: Mapped[str] = mapped_column(String(256), nullable=False, comment="发起人（iam 用户 ID）")
    updated_by: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="最近操作人")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index("ix_om_task_status", "tenant_id", "status", "created_at"),
            Index("ix_om_task_creator", "tenant_id", "created_by", "created_at"),
            Index("ix_om_task_entity", "tenant_id", "entity_type", "entity_id"),
            Index(
                "ix_om_task_assignees",
                "assignee_ids",
                postgresql_using="gin",
            ),
            {"comment": cls.__table_comment__},
        )


class OmTaskComment(BaseModel, TenantMixin):
    """任务评论：comment_count 由 task_service 同事务维护"""

    __tablename__ = "om_task_comment"
    __table_comment__ = "任务评论"

    task_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="所属任务")
    message: Mapped[str] = mapped_column(Text, nullable=False, comment="评论内容（Markdown）")
    created_by: Mapped[str] = mapped_column(String(256), nullable=False, comment="评论人（iam 用户 ID）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (Index("ix_om_task_comment_task", "tenant_id", "task_id", "created_at"), {"comment": cls.__table_comment__})


class OmAnnouncement(BaseModel, TenantMixin):
    """实体公告（C10 余项 B1 尾巴）：OM 2.0 一等实体裁剪为域表（无版本链诉求，design §0）

    status Active/Expired 读时派生（startTime <= now < endTime），不落库。
    """

    __tablename__ = "om_announcement"
    __table_comment__ = "实体公告"

    name: Mapped[str] = mapped_column(String(256), nullable=False, comment="公告名（租户内唯一语义由业务校验）")
    display_name: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="展示名")
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment="公告内容（Markdown）")
    entity_link: Mapped[str] = mapped_column(String(2048), nullable=False, comment="OM entityLink <#E::type::fqn>")
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="目标实体类型")
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="目标实体 ID")
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, comment="生效时间")
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, comment="失效时间")
    created_by: Mapped[str] = mapped_column(String(256), nullable=False, comment="发布人（iam 用户 ID）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index("ix_om_announcement_entity", "tenant_id", "entity_type", "entity_id"),
            Index("ix_om_announcement_window", "tenant_id", "end_time"),
            {"comment": cls.__table_comment__},
        )


class OmCustomProperty(BaseModel, TenantMixin):
    """自定义属性定义（C10 余项 B3）：值不迁 extension，保持 C2 顶层键值写路（design §0）"""

    __tablename__ = "om_custom_property"
    __table_comment__ = "自定义属性定义"

    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="适用实体类型")
    name: Mapped[str] = mapped_column(String(256), nullable=False, comment="属性键名")
    display_name: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="展示名")
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment="说明")
    property_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="string/int/boolean/markdown/enum/date")
    config: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}", comment="类型配置（enum options / maxLength 等）"
    )
    created_by: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="创建人")
    updated_by: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="最近操作人")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id", "entity_type", "name", name="uq_om_custom_property_tenant"
            ),
            Index("ix_om_custom_property_type", "tenant_id", "entity_type"),
            {"comment": cls.__table_comment__},
        )


class OmTaskFormField(BaseModel, TenantMixin):
    """任务表单字段定义（C10 余项 B1 尾巴·IntakeForms 简化等价，design §4）

    task_type 取值 = C10-B1 的 5 型 taskType；control ∈ input/textarea/select/number/date/people。
    """

    __tablename__ = "om_task_form_field"
    __table_comment__ = "任务表单字段定义"

    task_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="适用任务类型（5 型）")
    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="字段键名")
    label: Mapped[str] = mapped_column(String(256), nullable=False, comment="字段标签")
    control: Mapped[str] = mapped_column(String(32), nullable=False, comment="input/textarea/select/number/date/people")
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"), comment="是否必填")
    options: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]", comment="select 选项 [{label,value}]"
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0", comment="排序号")
    created_by: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="创建人")
    updated_by: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="最近操作人")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (Index("ix_om_task_form_field_type", "tenant_id", "task_type", "sort_order"), {"comment": cls.__table_comment__})


class TaskAutomationRule(BaseModel, TenantMixin):
    """任务自动化规则：触发（entityType+changeTypes）→ 条件过滤 → 建任务"""

    __tablename__ = "om_task_automation_rule"
    __table_comment__ = "任务自动化规则"

    name: Mapped[str] = mapped_column(String(128), nullable=False, comment="规则名称")
    description: Mapped[str | None] = mapped_column(String(1024), nullable=True, comment="说明")
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="触发实体类型（glossaryTerm 首期）")
    change_types: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]", comment='触发变更类型 ["Created","Updated"]'
    )
    condition_filter: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
        comment='条件过滤（首期 payload 字段等值 {"field":"status","op":"eq","value":"Draft"}）',
    )
    task_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="任务类型（TaskType 子集，如 GlossaryApproval）")
    assignee_strategy: Mapped[str] = mapped_column(
        String(16), nullable=False, comment="受理人解析：reviewers | owner | fixed"
    )
    fixed_assignees: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]", comment='fixed 策略受理人 [{id,name}]'
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="规则开关")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "name",
                name=f"uq_{cls.__tablename__}_tenant_name",
            ),
            {"comment": cls.__table_comment__},
        )
