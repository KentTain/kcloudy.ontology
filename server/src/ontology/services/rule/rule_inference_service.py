"""规则推理服务（C13 add-ontology-rule-inference，读时推理 · 零新表）

四条代码定义规则（design §1）：
- tag-subtree-expansion 标签子树展开（FQN 前缀，含自身/软删过滤）
- tag-inheritance 实体继承标签推理（直挂标签 FQN 段上溯 + 存在性校验）
- term-hierarchy-closure 术语上下位闭包（parent 段链 + hypernymOf/hyponymOf
  有向递归 CTE；方向约定：edge(from=A,to=B,type=hypernymOf) 即 A 是 B 的上位）
- lineage-impact-closure 血缘影响闭包（委托 lineage_service.get_lineage，不双轨）

全部只读：不写实体、不递增版本、不落缓存（读时推理，design §0 裁定 1）。
"""

from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
    InvalidFqnError,
    OntologyError,
)
from ontology.common.fqn import validate_fqn
from ontology.entities import GLOSSARY_TERM_SPEC, TAG_SPEC
from ontology.models.entity_relation import EntityRelationEdge
from ontology.registry import get_entity_spec
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.feature_flags import get_feature_flags

# 闭包深度上限（design §0 裁定 2：CTE 深度截断保证终止，环免疫）
MAX_CLOSURE_DEPTH = 20
TERM_RELATION_EDGE = "termRelation"
RULE_FLAG_KEY = "rule_inference_enabled"


class RuleNotFoundError(OntologyError):
    """规则未注册（映射 404）"""


@dataclass(frozen=True)
class RuleSpec:
    """代码定义规则描述（注册表条目）"""

    code: str
    name: str
    description: str
    category: str
    input_hint: str

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "inputHint": self.input_hint,
        }


RULES: dict[str, RuleSpec] = {
    spec.code: spec
    for spec in (
        RuleSpec(
            code="tag-subtree-expansion",
            name="标签子树展开",
            description="按 FQN 前缀展开标签（含嵌套子标签），返回子树清单与相对层级；"
            "分类树语义下「查父标签即查全部后代」的推理基础",
            category="数据治理",
            input_hint="{tagFqn}",
        ),
        RuleSpec(
            code="tag-inheritance",
            name="标签继承推理",
            description="计算实体有效标签：直挂标签沿 FQN 段上溯祖先，"
            "经存在性校验后得到继承标签（不写回实体）；缺失或已删祖先记 skipped",
            category="数据治理",
            input_hint="{entityType, fqn}",
        ),
        RuleSpec(
            code="term-hierarchy-closure",
            name="术语上下位闭包",
            description="合并 parent 段链与 hypernymOf/hyponymOf 有向边闭包，"
            "返回术语的全部上位/下位术语（via 标注来源；深度上限 20 防环）",
            category="语义建模",
            input_hint="{termFqn, direction: ancestors|descendants|both}",
        ),
        RuleSpec(
            code="lineage-impact-closure",
            name="血缘影响闭包",
            description="委托既有血缘查询计算上游/下游影响闭包（最浅层级），"
            "depth 超过平台上限（5）自动截断并置 truncated",
            category="数据治理",
            input_hint="{collection, ref, direction, depth}",
        ),
    )
}


def _ancestor_fqns(fqn: str) -> list[str]:
    """FQN 段链祖先（纯函数，近→远）：DS.High.Income -> [DS.High, DS]"""
    segments = validate_fqn(fqn)
    return [".".join(segments[:index]) for index in range(len(segments) - 1, 0, -1)]


def list_rule_definitions() -> list[dict]:
    """注册表清单（不含开关状态；controller/调用方合并 enabled）"""
    return [spec.to_dict() for spec in RULES.values()]


async def list_rules(session: AsyncSession) -> list[dict]:
    """规则清单 + 租户开关 enabled（模块级入口，开关关闭清单仍可读，design §4）"""
    return await rule_inference_service.list_rules(session)


def _require_str(payload: dict, key: str, *, rule_code: str) -> str:
    value = payload.get(key)
    if value is None or not str(value).strip():
        raise EntityValidationError(f"规则 {rule_code} 输入缺少必填项: {key}")
    return str(value).strip()


def _tag_display_name(entity) -> str:
    payload = entity.payload or {}
    return str(payload.get("displayName") or entity.name)


class RuleInferenceService:
    """读时规则推理（无状态单例）"""

    def __init__(self) -> None:
        self.tag_repository = EntityRepository(TAG_SPEC)
        self.term_repository = EntityRepository(GLOSSARY_TERM_SPEC)

    async def list_rules(self, session: AsyncSession) -> list[dict]:
        """规则清单 + 租户开关 enabled（开关关闭清单仍可读，design §4）"""
        flags = await get_feature_flags(session)
        enabled = bool(flags.get(RULE_FLAG_KEY, True))
        return [{**spec.to_dict(), "enabled": enabled} for spec in RULES.values()]

    # ------------------------------------------------------------------
    # tag-subtree-expansion
    # ------------------------------------------------------------------
    async def expand_tag_subtree(self, session: AsyncSession, tag_fqn: str) -> dict:
        validate_fqn(tag_fqn)
        model = TAG_SPEC.model
        prefix = f"{tag_fqn}.%"
        query = (
            select(model)
            .where(
                model.deleted.is_(False),
                (model.fully_qualified_name == tag_fqn)
                | model.fully_qualified_name.like(prefix),
            )
            .order_by(model.fully_qualified_name)
        )
        rows = list((await session.execute(query)).scalars().all())
        if not any(row.fully_qualified_name == tag_fqn for row in rows):
            raise EntityNotFoundError(f"标签不存在: {tag_fqn}")
        root_depth = tag_fqn.count(".")
        tags = [
            {
                "tagFqn": row.fully_qualified_name,
                "displayName": _tag_display_name(row),
                "level": row.fully_qualified_name.count(".") - root_depth,
            }
            for row in rows
        ]
        return {"rootTagFqn": tag_fqn, "tags": tags, "total": len(tags)}

    # ------------------------------------------------------------------
    # tag-inheritance
    # ------------------------------------------------------------------
    async def effective_tags(
        self, session: AsyncSession, entity_type: str, fqn: str
    ) -> dict:
        validate_fqn(fqn)
        spec = get_entity_spec(entity_type)
        entity = await EntityRepository(spec).get_by_fqn(session, fqn)
        if entity is None:
            raise EntityNotFoundError(f"实体不存在: {entity_type}/{fqn}")

        direct: list[dict] = []
        candidates: dict[str, str] = {}  # 祖先 FQN -> via（首个来源，近->远）
        for raw in (entity.payload or {}).get("tags") or []:
            tag_fqn = str(raw.get("tagFQN") or "").strip()
            if not tag_fqn:
                continue
            direct.append(
                {
                    "tagFqn": tag_fqn,
                    "labelType": raw.get("labelType") or "Manual",
                    "state": raw.get("state") or "Confirmed",
                }
            )
            for ancestor in _ancestor_fqns(tag_fqn):
                candidates.setdefault(ancestor, tag_fqn)

        # 存在性校验（缺失/软删祖先不推断，记 skipped；design §1）
        found = {
            row.fully_qualified_name
            for row in await self.tag_repository.get_by_fqns(session, candidates)
        }
        inferred = [
            {"tagFqn": ancestor, "via": f"ancestor-of {via}"}
            for ancestor, via in candidates.items()
            if ancestor in found
        ]
        skipped = sorted(fqn_ for fqn_ in candidates if fqn_ not in found)
        return {
            "entityType": entity_type,
            "entityFqn": fqn,
            "direct": direct,
            "inferred": inferred,
            "skipped": skipped,
        }

    # ------------------------------------------------------------------
    # term-hierarchy-closure
    # ------------------------------------------------------------------
    async def term_closure(
        self, session: AsyncSession, term_fqn: str, direction: str = "both"
    ) -> dict:
        if direction not in ("ancestors", "descendants", "both"):
            raise EntityValidationError(
                f"direction 非法: {direction}（允许 ancestors/descendants/both）"
            )
        validate_fqn(term_fqn)
        term = await self.term_repository.get_by_fqn(session, term_fqn)
        if term is None:
            raise EntityNotFoundError(f"术语不存在: {term_fqn}")

        ancestors: dict[str, dict] = {}
        descendants: dict[str, dict] = {}

        if direction in ("both", "ancestors"):
            # parent 段链（纯字符串祖先，经存在性校验）
            chain = _ancestor_fqns(term_fqn)
            chain_rows = await self.term_repository.get_by_fqns(session, chain)
            found = {row.fully_qualified_name: row for row in chain_rows}
            for ancestor_fqn in chain:
                if ancestor_fqn in found:
                    ancestors[ancestor_fqn] = {
                        "termFqn": ancestor_fqn,
                        "via": "parent-chain",
                    }
            # 关系闭包与段链复合：种子 = 自身 + 段链祖先（跨树上位链场景，design §1）
            truncated = await self._relation_closure(
                session,
                [term.id, *(row.id for row in chain_rows)],
                "ancestors",
                ancestors,
            )
        else:
            truncated = False

        if direction in ("both", "descendants"):
            # parent 段链后代（FQN 前缀子树，一次 SQL 全深度）
            model = GLOSSARY_TERM_SPEC.model
            query = select(model).where(
                model.deleted.is_(False),
                model.fully_qualified_name.like(f"{term_fqn}.%"),
            )
            subtree_rows = list((await session.execute(query)).scalars().all())
            for row in subtree_rows:
                descendants.setdefault(
                    row.fully_qualified_name,
                    {"termFqn": row.fully_qualified_name, "via": "parent-chain"},
                )
            truncated_desc = await self._relation_closure(
                session,
                [term.id, *(row.id for row in subtree_rows)],
                "descendants",
                descendants,
            )
            truncated = truncated or truncated_desc

        return {
            "termFqn": term_fqn,
            "direction": direction,
            "ancestors": sorted(ancestors.values(), key=lambda item: item["termFqn"]),
            "descendants": sorted(
                descendants.values(), key=lambda item: item["termFqn"]
            ),
            "truncated": truncated,
        }

    async def _relation_closure(
        self,
        session: AsyncSession,
        seed_ids: list[str],
        direction: str,
        output: dict[str, dict],
    ) -> bool:
        """termRelation 有向边递归闭包（CTE，深度截断终止；design §0 裁定 3）

        多种子：与 parent 段链复合（跨树上位链场景）。
        祖先步进：incoming hypernymOf ∪ outgoing hyponymOf
        后代步进：outgoing hypernymOf ∪ incoming hyponymOf
        返回是否触达深度上限（truncated）。
        """
        seed_ids = [seed for seed in seed_ids if seed]
        if not seed_ids:
            return False
        # 单 SELECT 双步进（Postgres 递归项内禁止多 UNION 分支——
        # (seed UNION b1) UNION b2 会使 b1 落入非递归项触发 InvalidRecursionError）
        if direction == "ancestors":
            step = """
                SELECT
                  CASE
                    WHEN jsonb_extract_path_text(e.edge_json, 'relationType') = 'hypernymOf'
                    THEN e.from_id ELSE e.to_id
                  END AS next_id,
                  w.depth + 1
                FROM ontology.entity_relation e
                JOIN walk w ON e.to_id = w.node_id OR e.from_id = w.node_id
                WHERE e.relation = :relation
                  AND e.tenant_id = :tenant
                  AND w.depth < :depth
                  AND (
                    (jsonb_extract_path_text(e.edge_json, 'relationType') = 'hypernymOf'
                      AND e.to_id = w.node_id)
                    OR (jsonb_extract_path_text(e.edge_json, 'relationType') = 'hyponymOf'
                      AND e.from_id = w.node_id)
                  )
            """
        else:
            step = """
                SELECT
                  CASE
                    WHEN jsonb_extract_path_text(e.edge_json, 'relationType') = 'hypernymOf'
                    THEN e.to_id ELSE e.from_id
                  END AS next_id,
                  w.depth + 1
                FROM ontology.entity_relation e
                JOIN walk w ON e.to_id = w.node_id OR e.from_id = w.node_id
                WHERE e.relation = :relation
                  AND e.tenant_id = :tenant
                  AND w.depth < :depth
                  AND (
                    (jsonb_extract_path_text(e.edge_json, 'relationType') = 'hypernymOf'
                      AND e.from_id = w.node_id)
                    OR (jsonb_extract_path_text(e.edge_json, 'relationType') = 'hyponymOf'
                      AND e.to_id = w.node_id)
                  )
            """
        sql = text(
            f"""
            WITH RECURSIVE walk(node_id, depth) AS (
                SELECT id, 0
                FROM ontology.glossary_term_entity
                WHERE id = ANY(CAST(:seed_ids AS varchar[]))
                  AND tenant_id = :tenant
                UNION
                {step}
            )
            SELECT node_id, MIN(depth) AS depth FROM walk GROUP BY node_id
            """
        )
        result = await session.execute(
            sql,
            {
                "seed_ids": list(seed_ids),
                "relation": TERM_RELATION_EDGE,
                "tenant": TenantContext.get_tenant_id(),
                "depth": MAX_CLOSURE_DEPTH,
            },
        )
        rows = result.all()
        seed_set = set(seed_ids)
        term_ids = [
            row.node_id
            for row in rows
            if row.node_id not in seed_set and int(row.depth) <= MAX_CLOSURE_DEPTH
        ]
        truncated = any(int(row.depth) >= MAX_CLOSURE_DEPTH for row in rows)
        if not term_ids:
            return truncated
        term_model = GLOSSARY_TERM_SPEC.model
        entity_query = select(term_model).where(
            term_model.id.in_(term_ids), term_model.deleted.is_(False)
        )
        for entity in (await session.execute(entity_query)).scalars().all():
            output.setdefault(
                entity.fully_qualified_name,
                {"termFqn": entity.fully_qualified_name, "via": "relation-chain"},
            )
        return truncated

    # ------------------------------------------------------------------
    # lineage-impact-closure（委托 lineage_service，design §0 裁定 5）
    # ------------------------------------------------------------------
    async def lineage_closure(
        self,
        session: AsyncSession,
        collection: str,
        ref: str,
        direction: str = "both",
        depth: int = 3,
    ) -> dict:
        from ontology.services.lineage.lineage_service import lineage_service

        result = await lineage_service.get_lineage(
            session, collection=collection, ref=ref, direction=direction, depth=depth
        )
        nodes = [
            {
                "entityType": node["entityType"],
                "fqn": node["fullyQualifiedName"],
                "depth": node["level"],
            }
            for node in result["nodes"]
        ]
        return {
            "entityFqn": nodes[0]["fqn"] if nodes else ref,
            "direction": direction,
            "nodes": nodes,
            "edgeCount": len(result["edges"]),
            "truncated": result["truncated"],
            "maxDepth": result["maxDepth"],
        }

    # ------------------------------------------------------------------
    # apply 分派
    # ------------------------------------------------------------------
    async def apply(self, session: AsyncSession, code: str, payload: dict) -> dict:
        rule = RULES.get(code)
        if rule is None:
            raise RuleNotFoundError(f"规则未注册: {code}（可用: {sorted(RULES)}）")
        payload = payload or {}
        try:
            if code == "tag-subtree-expansion":
                normalized = {"tagFqn": _require_str(payload, "tagFqn", rule_code=code)}
                result = await self.expand_tag_subtree(session, normalized["tagFqn"])
            elif code == "tag-inheritance":
                normalized = {
                    "entityType": _require_str(payload, "entityType", rule_code=code),
                    "fqn": _require_str(payload, "fqn", rule_code=code),
                }
                result = await self.effective_tags(
                    session, normalized["entityType"], normalized["fqn"]
                )
            elif code == "term-hierarchy-closure":
                direction = str(payload.get("direction") or "both")
                normalized = {
                    "termFqn": _require_str(payload, "termFqn", rule_code=code),
                    "direction": direction,
                }
                result = await self.term_closure(
                    session, normalized["termFqn"], direction
                )
            else:  # lineage-impact-closure
                normalized = {
                    "collection": _require_str(payload, "collection", rule_code=code),
                    "ref": _require_str(payload, "ref", rule_code=code),
                    "direction": str(payload.get("direction") or "both"),
                    "depth": int(payload.get("depth") or 3),
                }
                result = await self.lineage_closure(
                    session,
                    normalized["collection"],
                    normalized["ref"],
                    normalized["direction"],
                    normalized["depth"],
                )
        except InvalidFqnError as error:
            raise EntityValidationError(str(error)) from error
        except EntitySpecNotFoundError:
            raise EntityValidationError(f"规则 {code} 输入的实体类型未注册") from None
        return {"rule": code, "input": normalized, "result": result}


rule_inference_service = RuleInferenceService()
