"""内置本体包注册表（C14 · OM 对等补齐，design D3；trunk 迁移扩包见 docs/openmetadata/integration/本体包迁移与扩展示例说明.md）

模块常量（无持久化表）：OM 主干 v2.1.x Ontology Library **六包全量迁移**
（hr-open/fibo/fhir/gs1/epcis/isa-95）——SKOS 概念名/层级边（broader→parent）
忠实搬运，displayName/description 为自写中文（fhir 只搬结构不搬词表），
无 typed 关系（trunk starter 形态）。hr-open 2026-11-01 用户裁定对齐本平台
hr 模块六域业务词汇重写；2026-11-04 两轮改造定稿为**根域层级树 + name 英文/
displayName 中文规范**（24 术语 = 根 HR + 6 域根 + 17 概念，18 层级边/4 relatedTo
族内边；域根 name 与 provision 子域 name 同名，两侧实体树同构镜像：
provision 域 `HR.Recruiting` ↔ 包术语 `hr-open.HR.Recruiting`），
安装后自动打标 HR人力资源类分类并挂载对应表资产（可选声明键，其他包不配不生效；
分类与表资产由 hr provision 先行注册）。原 trunk hr-open@2025Q1-om1
workforce 9 术语搬运形态退役，演进见下方包注释。

安装/上传导入统一走 glossary_pack_service 单事务通道。

term 结构（与 upload 包 JSON 契约同形）：
- name/displayName/description/synonyms/parent（包内术语 name）/relations
- relations[{to, relationType}]，to 为包内术语 name
- tables（可选）：挂载目标表资产 FQN 数组（安装后写入表 payload.terms 引用）
pack 顶层可选键：
- classification（可选）：安装后对 glossary+全部术语打标的分类 FQN
"""

# hr-open 平台对齐包（24 术语/18 层级边/4 relatedTo 边；2026-11-01 对齐本平台
# hr 模块六域 29 表：Workforce 8 / Recruiting 6 / Compensation 5 / Performance 3 /
# Attendance 5 / Approval 2，注册基线见 hr/services/ontology_provision_service.py。
# 2026-11-04 定稿字段规范 name 英文/displayName 中文 + 根域层级树（根 HR → 六域根
# → 概念，域根 name 与 provision 子域 name 同名，两侧实体树同构镜像），
# 带 classification 打标键与 tables 挂表键，安装后与 provision 治理资产自动关联；
# 口径与 provision 的 hr-domain 域术语表互补不重叠（域术语挂表为管理视角，
# 包概念术语挂表为业务视角，双挂并存）。
# 历史：原为 OM trunk hr-open@2025Q1-om1 workforce 9 术语忠实搬运，同日退役）
HR_OPEN_PACK = {
    "name": "hr-open",
    "displayName": "HR 本体语义包",
    "description": (
        "本平台 HR 模块业务词汇入门包：HR 根域下员工与组织/招聘/薪酬/绩效/考勤/审批"
        "六域层级树，口径对齐 hr 模块六业务域 29 张表（招聘/薪酬/绩效/考勤/假勤/审批），"
        "name 英文、displayName 中文，与 provision 域树（HR → 六子域）同构镜像；"
        "安装后自动挂载 HR人力资源类分类并关联对应表资产，"
        "与自动注册的 hr-domain 域术语表配合使用"
    ),
    "classification": "HR人力资源类",
    "terms": [
        # ── 根域 ──
        {
            "name": "HR",
            "displayName": "HR 人力资源域",
            "description": "HR 人力资源根域（与 provision 主域 HR 同名，下挂六业务域）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        # ── 六域根（name 与 provision 子域 name 一致）──
        {
            "name": "Workforce",
            "displayName": "员工与组织",
            "description": "HR 员工与组织业务域（HR.Workforce 子域：员工主档/岗位/异动/合同/附件/扩展属性）",
            "synonyms": [],
            "parent": "HR",
            "relations": [],
        },
        {
            "name": "Recruiting",
            "displayName": "招聘",
            "description": "HR 招聘业务域（HR.Recruiting 子域：需求/渠道发布/候选人/投递/面试/Offer）",
            "synonyms": [],
            "parent": "HR",
            "relations": [],
        },
        {
            "name": "Compensation",
            "displayName": "薪酬",
            "description": "HR 薪酬业务域（HR.Compensation 子域：薪资项目/薪级薪档/员工定薪/核算发放）",
            "synonyms": [],
            "parent": "HR",
            "relations": [],
        },
        {
            "name": "Performance",
            "displayName": "绩效",
            "description": "HR 绩效业务域（HR.Performance 子域：考核周期/目标/评估校准）",
            "synonyms": [],
            "parent": "HR",
            "relations": [],
        },
        {
            "name": "Attendance",
            "displayName": "考勤",
            "description": "HR 考勤假勤业务域（HR.Attendance 子域：考勤记录/导入批次/假期类型/余额/请假单）",
            "synonyms": [],
            "parent": "HR",
            "relations": [],
        },
        {
            "name": "Approval",
            "displayName": "审批",
            "description": "HR 审批业务域（HR.Approval 子域：审批请求/审批流水）",
            "synonyms": [],
            "parent": "HR",
            "relations": [],
        },
        # ── 员工与组织域概念 ──
        {
            "name": "Employee",
            "displayName": "员工",
            "description": "与组织建立劳动关系的在职人员（employees 表，员工与组织域核心主档）",
            "synonyms": [],
            "parent": "Workforce",
            "tables": ["hr-pg.ai_platform.hr.employees"],
            "relations": [],
        },
        {
            "name": "EmployeeChange",
            "displayName": "人事异动",
            "description": "员工的入职/转正/调岗/调薪等变动事件（employee_changes 表，含前后快照）",
            "synonyms": [],
            "parent": "Workforce",
            "tables": ["hr-pg.ai_platform.hr.employee_changes"],
            "relations": [{"to": "Employee", "relationType": "relatedTo"}],
        },
        {
            "name": "Position",
            "displayName": "职位",
            "description": "组织编制中的岗位及编制数（positions 表，含职级与在编状态）",
            "synonyms": [],
            "parent": "Workforce",
            "tables": ["hr-pg.ai_platform.hr.positions"],
            "relations": [],
        },
        # ── 招聘域概念 ──
        {
            "name": "JobRequisition",
            "displayName": "招聘需求",
            "description": "针对职位缺编发起的用人申请（job_requisitions 表，招聘域）",
            "synonyms": [],
            "parent": "Recruiting",
            "tables": ["hr-pg.ai_platform.hr.job_requisitions"],
            "relations": [{"to": "Position", "relationType": "relatedTo"}],
        },
        {
            "name": "Candidate",
            "displayName": "候选人",
            "description": "招聘流程中的求职者（candidates 表，含 AI 归一画像与渠道来源）",
            "synonyms": [],
            "parent": "Recruiting",
            "tables": ["hr-pg.ai_platform.hr.candidates"],
            "relations": [],
        },
        {
            "name": "Interview",
            "displayName": "面试",
            "description": "候选人的分轮次面试安排与结论（interviews 表，含 AI 面评）",
            "synonyms": [],
            "parent": "Recruiting",
            "tables": ["hr-pg.ai_platform.hr.interviews"],
            "relations": [{"to": "Candidate", "relationType": "relatedTo"}],
        },
        {
            "name": "Offer",
            "displayName": "录用通知",
            "description": "向候选人发出的录用与定薪快照（offers 表）",
            "synonyms": [],
            "parent": "Recruiting",
            "tables": ["hr-pg.ai_platform.hr.offers"],
            "relations": [{"to": "Candidate", "relationType": "relatedTo"}],
        },
        # ── 薪酬域概念 ──
        {
            "name": "SalaryItem",
            "displayName": "薪资项目",
            "description": "薪酬构成的基础项目定义（salary_items 表，编码不可改）",
            "synonyms": [],
            "parent": "Compensation",
            "tables": ["hr-pg.ai_platform.hr.salary_items"],
            "relations": [],
        },
        {
            "name": "SalaryBand",
            "displayName": "薪级薪档",
            "description": "按职级划分的版本化薪资区间（salary_bands 表）",
            "synonyms": [],
            "parent": "Compensation",
            "tables": ["hr-pg.ai_platform.hr.salary_bands"],
            "relations": [],
        },
        {
            "name": "PayrollRun",
            "displayName": "薪酬核算单",
            "description": "按月的薪酬核算批次与发放明细（payroll_runs/payroll_entries 表）",
            "synonyms": [],
            "parent": "Compensation",
            "tables": [
                "hr-pg.ai_platform.hr.payroll_runs",
                "hr-pg.ai_platform.hr.payroll_entries",
            ],
            "relations": [],
        },
        # ── 绩效域概念 ──
        {
            "name": "PerfCycle",
            "displayName": "绩效周期",
            "description": "考核周期（perf_cycles 表，五态单向状态机）",
            "synonyms": [],
            "parent": "Performance",
            "tables": ["hr-pg.ai_platform.hr.perf_cycles"],
            "relations": [],
        },
        {
            "name": "PerfGoal",
            "displayName": "绩效目标",
            "description": "周期内的考核目标与权重（perf_goals 表，权重合计 100）",
            "synonyms": [],
            "parent": "Performance",
            "tables": ["hr-pg.ai_platform.hr.perf_goals"],
            "relations": [],
        },
        {
            "name": "PerfReview",
            "displayName": "绩效评估",
            "description": "自评/评分/校准评级结果（perf_reviews 表）",
            "synonyms": [],
            "parent": "Performance",
            "tables": ["hr-pg.ai_platform.hr.perf_reviews"],
            "relations": [],
        },
        # ── 考勤域概念 ──
        {
            "name": "AttendanceRecord",
            "displayName": "考勤记录",
            "description": "员工按日的出勤明细（attendance_records 表，含工时/加班/异常状态）",
            "synonyms": [],
            "parent": "Attendance",
            "tables": ["hr-pg.ai_platform.hr.attendance_records"],
            "relations": [],
        },
        {
            "name": "LeaveType",
            "displayName": "假期类型",
            "description": "假期种类定义与额度规则（leave_types 表）",
            "synonyms": [],
            "parent": "Attendance",
            "tables": ["hr-pg.ai_platform.hr.leave_types"],
            "relations": [],
        },
        {
            "name": "LeaveRequest",
            "displayName": "请假申请",
            "description": "员工的请假申请与额度扣减（leave_requests/leave_balances 表）",
            "synonyms": [],
            "parent": "Attendance",
            "tables": [
                "hr-pg.ai_platform.hr.leave_requests",
                "hr-pg.ai_platform.hr.leave_balances",
            ],
            "relations": [],
        },
        # ── 审批域概念 ──
        {
            "name": "ApprovalRequest",
            "displayName": "审批申请",
            "description": "HR 业务流程审批单及动作记录（approval_requests/approval_actions 表，审批域）",
            "synonyms": [],
            "parent": "Approval",
            "tables": [
                "hr-pg.ai_platform.hr.approval_requests",
                "hr-pg.ai_platform.hr.approval_actions",
            ],
            "relations": [],
        },
    ],
}

# fibo 入门包（8 术语；OM trunk fibo@2025Q1-om1 foundations + business-entities 两模块合并，
# broader 层级边 6 条忠实迁移，无 typed 关系）
FIBO_PACK = {
    "name": "fibo",
    "displayName": "FIBO 金融本体入门包",
    "description": (
        "金融行业业务本体（FIBO）入门子集：金融概念/工具/合约/市场与业务/法人实体两族。"
        "参照 OM trunk fibo@2025Q1-om1 迁移（MIT），上游 spec.edmcouncil.org/fibo/"
    ),
    "terms": [
        {
            "name": "FinancialConcept",
            "displayName": "金融概念",
            "description": "金融领域基础概念的抽象根（FIBO Foundations 模块起点）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "FinancialInstrument",
            "displayName": "金融工具",
            "description": "可交易或有价证券化的金融合约载体（股票/债券/衍生品等的总称）",
            "synonyms": [],
            "parent": "FinancialConcept",
            "relations": [],
        },
        {
            "name": "FinancialContract",
            "displayName": "金融合约",
            "description": "约定资金流转权利义务的法律协议（金融工具的契约本质）",
            "synonyms": [],
            "parent": "FinancialConcept",
            "relations": [],
        },
        {
            "name": "FinancialMarket",
            "displayName": "金融市场",
            "description": "金融工具发行与交易的场所机制（FIBO Foundations 模块）",
            "synonyms": [],
            "parent": "FinancialConcept",
            "relations": [],
        },
        {
            "name": "BusinessEntity",
            "displayName": "业务实体",
            "description": "参与商业活动的主体抽象（FIBO Business Entities 模块起点）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "LegalEntity",
            "displayName": "法人实体",
            "description": "依法设立、具有独立民事权利义务的组织主体",
            "synonyms": [],
            "parent": "BusinessEntity",
            "relations": [],
        },
        {
            "name": "Organization",
            "displayName": "组织",
            "description": "开展经营活动的机构单元（法人或非法人形态）",
            "synonyms": [],
            "parent": "BusinessEntity",
            "relations": [],
        },
        {
            "name": "BusinessIdentifier",
            "displayName": "业务标识符",
            "description": "标识业务实体的编码体系（如 LEI/DUNS 等注册号）",
            "synonyms": [],
            "parent": "BusinessEntity",
            "relations": [],
        },
    ],
}

# fhir 入门包（12 术语；OM trunk fhir@5.0.0-om1 core + clinical + workflow 三模块合并。
# 迁移纪律：只搬结构不搬第三方词表内容，description 全部自写中文）
FHIR_PACK = {
    "name": "fhir",
    "displayName": "HL7 FHIR 医疗入门包",
    "description": (
        "HL7 FHIR 医疗互操作标准入门子集：资源/引用/标识符、临床记录族、工作流族三组。"
        "参照 OM trunk fhir@5.0.0-om1 迁移（CC0 1.0，不含第三方词表），上游 hl7.org/fhir/"
    ),
    "terms": [
        {
            "name": "Resource",
            "displayName": "FHIR 资源",
            "description": "FHIR 信息建模的基本单元（具有元数据/扩展与叙事结构的可交换对象）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "DomainResource",
            "displayName": "域资源",
            "description": "携带人文叙事与扩展字段的临床/管理域资源基型",
            "synonyms": [],
            "parent": "Resource",
            "relations": [],
        },
        {
            "name": "Reference",
            "displayName": "引用",
            "description": "指向另一资源的链接结构（按 id/标识符/逻辑 id 定位）",
            "synonyms": [],
            "parent": "Resource",
            "relations": [],
        },
        {
            "name": "Identifier",
            "displayName": "标识符",
            "description": "业务侧身份编码（命名空间 + 编码值，区别于资源内部 id）",
            "synonyms": [],
            "parent": "Resource",
            "relations": [],
        },
        {
            "name": "ClinicalRecord",
            "displayName": "临床记录",
            "description": "临床业务记录的抽象根（clinical 模块起点）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "PatientRecord",
            "displayName": "患者记录",
            "description": "患者维度汇聚的临床信息记录",
            "synonyms": [],
            "parent": "ClinicalRecord",
            "relations": [],
        },
        {
            "name": "ObservationRecord",
            "displayName": "观察记录",
            "description": "对患者的测量/判定类临床观察记录（检验/体征等）",
            "synonyms": [],
            "parent": "ClinicalRecord",
            "relations": [],
        },
        {
            "name": "MedicationRecord",
            "displayName": "用药记录",
            "description": "药物医嘱/配发/施用相关的临床记录",
            "synonyms": [],
            "parent": "ClinicalRecord",
            "relations": [],
        },
        {
            "name": "ClinicalWorkflow",
            "displayName": "临床工作流",
            "description": "临床业务流程编排的抽象根（workflow 模块起点）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "RequestWorkflow",
            "displayName": "请求工作流",
            "description": "以请求/指令驱动的临床流程（医嘱申请类）",
            "synonyms": [],
            "parent": "ClinicalWorkflow",
            "relations": [],
        },
        {
            "name": "EventWorkflow",
            "displayName": "事件工作流",
            "description": "以事件发生驱动的临床流程（状态迁移类）",
            "synonyms": [],
            "parent": "ClinicalWorkflow",
            "relations": [],
        },
        {
            "name": "DefinitionWorkflow",
            "displayName": "定义工作流",
            "description": "以知识定义驱动的临床流程（计划/协议类）",
            "synonyms": [],
            "parent": "ClinicalWorkflow",
            "relations": [],
        },
    ],
}

# gs1 核心词表包（8 术语；OM trunk gs1@2025Q1-om1 core-vocabulary 模块，四棵两级小树）
GS1_PACK = {
    "name": "gs1",
    "displayName": "GS1 核心词表包",
    "description": (
        "GS1 核心词表入门子集：产品/贸易品项、组织/品牌、地点/位置、报价/价格规格四组。"
        "参照 OM trunk gs1@2025Q1-om1 迁移（MIT），上游 gs1.org/voc/"
    ),
    "terms": [
        {
            "name": "Product",
            "displayName": "产品",
            "description": "GS1 词表中商品化对象的抽象根",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "TradeItem",
            "displayName": "贸易品项",
            "description": "供应链中可订购/计价的商品品项（GTIN 编码对象）",
            "synonyms": [],
            "parent": "Product",
            "relations": [],
        },
        {
            "name": "Organization",
            "displayName": "组织",
            "description": "参与供应链活动的机构主体（GLN 编码对象）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "Brand",
            "displayName": "品牌",
            "description": "组织持有的商品品牌标识",
            "synonyms": [],
            "parent": "Organization",
            "relations": [],
        },
        {
            "name": "Place",
            "displayName": "地点",
            "description": "物理或逻辑位置的抽象根",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "Location",
            "displayName": "位置",
            "description": "可寻址的具体位置实体（Place 的实例化层级）",
            "synonyms": [],
            "parent": "Place",
            "relations": [],
        },
        {
            "name": "Offer",
            "displayName": "报价",
            "description": "商品供给与价格要约的抽象根",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "PriceSpecification",
            "displayName": "价格规格",
            "description": "报价的价格构成规格（币种/税/有效期等结构）",
            "synonyms": [],
            "parent": "Offer",
            "relations": [],
        },
    ],
}

# epcis 事件模型包（10 术语；OM trunk epcis@2025Q1-om1 event-model 模块，事件 + 事件维度两棵树）
EPCIS_PACK = {
    "name": "epcis",
    "displayName": "EPCIS 供应链事件包",
    "description": (
        "EPCIS 供应链事件模型入门子集：四类事件与事件维度（业务步骤/处置/读取点/业务位置）。"
        "参照 OM trunk epcis@2025Q1-om1 迁移（MIT），上游 gs1.org/standards/epcis"
    ),
    "terms": [
        {
            "name": "Event",
            "displayName": "EPCIS 事件",
            "description": "供应链中「什么对象在何时何地发生了什么」的事件抽象根",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "ObjectEvent",
            "displayName": "对象事件",
            "description": "对象被观测/收发/持有的离散动作事件",
            "synonyms": [],
            "parent": "Event",
            "relations": [],
        },
        {
            "name": "AggregationEvent",
            "displayName": "聚合事件",
            "description": "对象间物理包装层级关系的组建/解散事件",
            "synonyms": [],
            "parent": "Event",
            "relations": [],
        },
        {
            "name": "TransactionEvent",
            "displayName": "交易事件",
            "description": "对象与业务交易关联的绑定事件",
            "synonyms": [],
            "parent": "Event",
            "relations": [],
        },
        {
            "name": "TransformationEvent",
            "displayName": "转换事件",
            "description": "输入对象经加工转换为输出对象的事件（消耗/产出）",
            "synonyms": [],
            "parent": "Event",
            "relations": [],
        },
        {
            "name": "EventDimension",
            "displayName": "事件维度",
            "description": "刻画事件发生上下文的维度抽象根",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "BusinessStep",
            "displayName": "业务步骤",
            "description": "事件对应的供应链环节（如发货/收货/盘点）",
            "synonyms": [],
            "parent": "EventDimension",
            "relations": [],
        },
        {
            "name": "Disposition",
            "displayName": "处置状态",
            "description": "事件后对象所处的业务状态（如可售/已退货/已销毁）",
            "synonyms": [],
            "parent": "EventDimension",
            "relations": [],
        },
        {
            "name": "ReadPoint",
            "displayName": "读取点",
            "description": "事件数据采集发生的位置（如某读写器工位）",
            "synonyms": [],
            "parent": "EventDimension",
            "relations": [],
        },
        {
            "name": "BusinessLocation",
            "displayName": "业务位置",
            "description": "事件发生时对象所处的业务场所（如某仓库/某门店）",
            "synonyms": [],
            "parent": "EventDimension",
            "relations": [],
        },
    ],
}

# isa-95 制造运营包（9 术语；OM trunk isa-95@2025Q1-om1 manufacturing-operations 模块，
# 设备层级五级链 + 资源三分类）
ISA95_PACK = {
    "name": "isa-95",
    "displayName": "ISA-95 制造运营包",
    "description": (
        "ANSI/ISA-95 制造运营入门子集：企业→站点→区域→工作中心→工作单元设备层级，"
        "与人员/设备/物料资源三分类。参照 OM trunk isa-95@2025Q1-om1 迁移（MIT），"
        "上游 isa.org（ISA-95 标准）"
    ),
    "terms": [
        {
            "name": "Enterprise",
            "displayName": "企业",
            "description": "制造体系设备层级模型的顶层（多站点法人主体）",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "Site",
            "displayName": "站点",
            "description": "企业内的工厂/制造场所层级",
            "synonyms": [],
            "parent": "Enterprise",
            "relations": [],
        },
        {
            "name": "Area",
            "displayName": "区域",
            "description": "站点内按工艺/职能划分的作业区域",
            "synonyms": [],
            "parent": "Site",
            "relations": [],
        },
        {
            "name": "WorkCenter",
            "displayName": "工作中心",
            "description": "区域内可独立排产的生产单元（车间/产线级）",
            "synonyms": [],
            "parent": "Area",
            "relations": [],
        },
        {
            "name": "WorkUnit",
            "displayName": "工作单元",
            "description": "设备层级底层的最小生产设备单元",
            "synonyms": [],
            "parent": "WorkCenter",
            "relations": [],
        },
        {
            "name": "Resource",
            "displayName": "资源",
            "description": "制造运营消耗与占用要素的抽象根",
            "synonyms": [],
            "parent": None,
            "relations": [],
        },
        {
            "name": "Personnel",
            "displayName": "人员",
            "description": "参与制造运营的人力资源（角色/资质维度）",
            "synonyms": [],
            "parent": "Resource",
            "relations": [],
        },
        {
            "name": "Equipment",
            "displayName": "设备",
            "description": "制造运营使用的机器设备资源",
            "synonyms": [],
            "parent": "Resource",
            "relations": [],
        },
        {
            "name": "Material",
            "displayName": "物料",
            "description": "制造运营投入的原材料/在制品/成品物料资源",
            "synonyms": [],
            "parent": "Resource",
            "relations": [],
        },
    ],
}

# 内置包注册表（name → 包定义；上传导入的包为一次性通道，不进入清单）
BUILTIN_PACKS: dict[str, dict] = {
    HR_OPEN_PACK["name"]: HR_OPEN_PACK,
    FIBO_PACK["name"]: FIBO_PACK,
    FHIR_PACK["name"]: FHIR_PACK,
    GS1_PACK["name"]: GS1_PACK,
    EPCIS_PACK["name"]: EPCIS_PACK,
    ISA95_PACK["name"]: ISA95_PACK,
}


def pack_summary(pack: dict) -> dict:
    """包清单条目（GET /ontologyPacks 响应形态）"""
    terms = pack.get("terms") or []
    relation_count = sum(len(term.get("relations") or []) for term in terms)
    return {
        "name": pack["name"],
        "displayName": pack.get("displayName"),
        "description": pack.get("description"),
        "termCount": len(terms),
        "relationCount": relation_count,
    }
