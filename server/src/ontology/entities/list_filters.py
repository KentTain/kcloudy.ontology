"""实体列表过滤解析器（按实体族声明）

各实体 spec 经 list_filter_resolvers 声明自身查询参数 → SQL 条件的翻译；
签名 ``(session, spec, EntityListFilter) -> list``（可空）。工厂逐声明解析
器调用后并集下发仓储——工厂不感知任何实体族专属过滤语义。
"""

from sqlalchemy import func, or_

from framework.entity.controller_factory import EntityListFilter
from framework.entity.jsonb_utils import jsonb_extract_text


async def glossary_term_filter(session, spec, p: EntityListFilter) -> list:
    """治理树过滤（Gv1/Gv3）：术语归属术语表/直接子级/名称与展示名检索/状态"""
    model = spec.model
    conditions: list = []
    prefix = p.direct_children_of or p.glossary_fqn or p.glossary
    if prefix:
        conditions.append(model.fully_qualified_name.like(f"{prefix}.%"))
        if p.direct_children_of:
            # 直接子节点：FQN 相对父级恰好多一段
            conditions.append(
                ~model.fully_qualified_name.like(f"{p.direct_children_of}.%.%")
            )
    if p.q:
        conditions.append(
            or_(
                model.name.ilike(f"%{p.q}%"),
                jsonb_extract_text(model.payload, "displayName").ilike(f"%{p.q}%"),
            )
        )
    if p.entity_status:
        conditions.append(
            jsonb_extract_text(model.payload, "status") == p.entity_status
        )
    return conditions


async def tag_filter(session, spec, p: EntityListFilter) -> list:
    """治理树过滤（Gv1/Gv3）：标签按父分类直接子级"""
    model = spec.model
    if not p.parent:
        return []
    return [
        model.fully_qualified_name.like(f"{p.parent}.%"),
        ~model.fully_qualified_name.like(f"{p.parent}.%.%"),
    ]


async def asset_tree_filter(session, spec, p: EntityListFilter) -> list:
    """连接库左树资产族（CR-20261111-02）：service/parent 统一按「FQN 直接
    子级」过滤——资产 FQN 首段即根服务（asset_service_fqn 同语义，不依赖
    payload 富引用），前缀恰好多一段排除孙辈。注：服务名含点时段数歧义
    （树按服务 FQN 前缀匹配仍正确，孙辈排除可能误杀），OM 服务名惯例无点，
    登记即可。database=库下全量后代（profiler 抓取面 vendor
    DatabaseFetcherStrategy 表枚举 service+database 双参），取代直接子级
    语义；regex 三参为 profiler 服务端过滤（vendor 端 FilterPattern 已编译
    为单 regex：includes 优先取联合，否则 excludes）。
    """
    model = spec.model
    conditions: list = []
    prefix = p.parent or p.service or p.database_schema
    if p.database:
        conditions.append(model.fully_qualified_name.like(f"{p.database}.%"))
    elif prefix:
        conditions.append(model.fully_qualified_name.like(f"{prefix}.%"))
        conditions.append(~model.fully_qualified_name.like(f"{prefix}.%.%"))

    def _regex_cond(target_expr, regex: str):
        matched = target_expr.op("~")(regex)
        return ~matched if p.regex_mode == "exclude" else matched

    def _fqn_target(target_expr) -> object:
        # regexFilterByFqn=true：按 FQN 匹配；缺省按名
        return model.fully_qualified_name if p.regex_filter_by_fqn == "true" else target_expr

    if p.database_regex:
        conditions.append(_regex_cond(_fqn_target(model.name), p.database_regex))
    if p.table_regex:
        conditions.append(_regex_cond(_fqn_target(model.name), p.table_regex))
    if p.schema_regex:
        if spec.entity_type == "databaseSchema":
            conditions.append(_regex_cond(_fqn_target(model.name), p.schema_regex))
        else:
            # table 的归属 schema：无 FQN 过滤取 FQN 第 3 段，按 FQN
            # 过滤取前三段（schema FQN）
            if p.regex_filter_by_fqn == "true":
                target = func.concat(
                    func.split_part(model.fully_qualified_name, ".", 1),
                    ".",
                    func.split_part(model.fully_qualified_name, ".", 2),
                    ".",
                    func.split_part(model.fully_qualified_name, ".", 3),
                )
            else:
                target = func.split_part(model.fully_qualified_name, ".", 3)
            conditions.append(_regex_cond(target, p.schema_regex))
    return conditions
