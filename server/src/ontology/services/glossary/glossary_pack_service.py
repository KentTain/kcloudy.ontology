"""本体包服务（C14 · OM 对等补齐，design D3）

- install：内置包安装为租户新术语表（单事务建 glossary + 全部术语
  （含层级/同义词）+ 全部关系；目标 glossary 同名（含软删）409 零写入；
  包内 relationType 未注册 400 逐条报告）。包声明 classification 键时
  安装后对 glossary+全部术语打分类标；术语声明 tables 键时安装后把
  术语引用写入表资产 payload.terms（与既有挂载并存，同术语跳过）——
  目标分类/表资产由 hr provision 先行注册，缺失即报错整体回滚；
- upload：包 JSON 上传导入（dryRun 全量校验不落库返回行级错误；
  正式导入单事务原子生效；terms ≤ 2000）；
- 包不持久化（内置常量注册表 + 一次性上传通道，无重装/卸载追踪）。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityConflictError, EntityNotFoundError, EntityValidationError
from ontology.entities import GLOSSARY_SPEC
from ontology.glossary_pack_registry import BUILTIN_PACKS, pack_summary
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.glossary.glossary_service import glossary_term_service
from ontology.services.glossary.term_relation_service import term_relation_service
from ontology.services.glossary.term_relation_type_service import term_relation_type_service

# 上传包规模上限（大事务超时防护，design 风险表）
MAX_PACK_TERMS = 2000


class GlossaryPackService:
    """本体包：内置包浏览/安装 + JSON 上传导入"""

    def __init__(self) -> None:
        self.glossary_repository = EntityRepository(GLOSSARY_SPEC)

    # ------------------------------------------------------------------
    # 内置包
    # ------------------------------------------------------------------

    def list_packs(self) -> list[dict]:
        return [pack_summary(pack) for pack in BUILTIN_PACKS.values()]

    async def install(
        self,
        session: AsyncSession,
        pack_name: str,
        *,
        target_glossary: str | None = None,
    ) -> dict:
        """安装内置包：单事务建 glossary + terms + relations

        Raises:
            EntityNotFoundError: 包不存在（404）；包声明 tables 键但目标表资产缺失
            EntityValidationError: 包内 relationType 未注册等结构错误（400 逐条）
            EntityConflictError: 目标 glossary 同名已存在（409，零写入）
        """
        pack = BUILTIN_PACKS.get(pack_name)
        if pack is None:
            raise EntityNotFoundError(f"内置本体包不存在: {pack_name}")
        return await self._import_pack(
            session, pack, target_glossary=target_glossary or pack["name"]
        )

    # ------------------------------------------------------------------
    # 上传导入
    # ------------------------------------------------------------------

    async def upload(self, session: AsyncSession, pack: dict, *, dry_run: bool) -> dict:
        """包 JSON 上传：dryRun 全量校验不落库；正式导入原子生效

        Raises:
            EntityValidationError: 包结构非法/规模超限/校验失败（400 行级明细）
            EntityConflictError: 目标 glossary 同名已存在（409，零写入）
        """
        _ensure_pack_shape(pack)
        registered = await term_relation_type_service.registered_codes(session)
        errors = self.validate_pack(pack, registered)
        if errors:
            raise EntityValidationError(
                f"包校验失败（{len(errors)} 项）: " + "; ".join(
                    f"{item['term'] or item['field']}: {item['message']}" for item in errors
                )
            )
        if dry_run:
            terms = pack.get("terms") or []
            return {
                "dryRun": True,
                "valid": True,
                "errors": [],
                "termCount": len(terms),
                "relationCount": sum(
                    len(term.get("relations") or []) for term in terms
                ),
            }
        return await self._import_pack(session, pack, target_glossary=pack["name"])

    # ------------------------------------------------------------------
    # 校验与导入内核
    # ------------------------------------------------------------------

    def validate_pack(self, pack: dict, registered_codes: set[str]) -> list[dict]:
        """包结构全量校验（行级错误；不触碰数据库）

        覆盖：术语名缺失/重复、parent 引用不存在、parent 链成环、
        relations 对端缺失/自指向/relationType 未注册。
        """
        errors: list[dict] = []
        terms = pack.get("terms") or []
        names = [term.get("name") for term in terms if term.get("name")]
        name_set = set(names)

        seen: set[str] = set()
        for index, term in enumerate(terms):
            label = term.get("name") or f"terms[{index}]"
            if not term.get("name"):
                errors.append({"term": None, "field": "name", "message": "术语 name 缺失"})
                continue
            if term["name"] in seen:
                errors.append(
                    {"term": term["name"], "field": "name", "message": "术语名重复"}
                )
            seen.add(term["name"])
            parent = term.get("parent")
            if parent is not None and parent not in name_set:
                errors.append(
                    {
                        "term": term["name"],
                        "field": "parent",
                        "message": f"父术语不存在: {parent}",
                    }
                )
            for relation in term.get("relations") or []:
                relation_type = (relation or {}).get("relationType")
                target = (relation or {}).get("to")
                if relation_type not in registered_codes:
                    errors.append(
                        {
                            "term": term["name"],
                            "field": "relations.relationType",
                            "message": f"关系类型未注册: {relation_type}",
                        }
                    )
                if target == term["name"]:
                    errors.append(
                        {
                            "term": term["name"],
                            "field": "relations.to",
                            "message": "关系禁止自指向",
                        }
                    )
                elif target not in name_set:
                    errors.append(
                        {
                            "term": term["name"],
                            "field": "relations.to",
                            "message": f"关系对端术语不存在: {target}",
                        }
                    )

        # parent 链成环（引用存在但祖先链回环）
        by_name = {term["name"]: term for term in terms if term.get("name")}
        for name in by_name:
            walked: set[str] = set()
            cursor = name
            while cursor is not None:
                if cursor in walked:
                    errors.append(
                        {"term": name, "field": "parent", "message": "parent 链成环"}
                    )
                    break
                walked.add(cursor)
                cursor = (by_name.get(cursor) or {}).get("parent")
        return errors

    async def _import_pack(self, session: AsyncSession, pack: dict, *, target_glossary: str) -> dict:
        """安装内核：校验 → 目标表冲突检查 → 单事务创建三件套"""
        registered = await term_relation_type_service.registered_codes(session)
        errors = self.validate_pack(pack, registered)
        if errors:
            raise EntityValidationError(
                "包校验失败: "
                + "; ".join(
                    f"{item['term'] or item['field']}: {item['message']}" for item in errors
                )
            )

        existing = await self.glossary_repository.get_by_fqn(
            session, target_glossary, include_deleted=True
        )
        if existing is not None:
            raise EntityConflictError(
                f"目标术语表已存在: {target_glossary}"
                + ("（软删同名，可先 restore 或换名安装）" if existing.deleted else "")
            )

        await self.glossary_repository.create(
            session,
            name=target_glossary,
            payload={
                "displayName": pack.get("displayName"),
                "description": pack.get("description"),
            },
        )

        # 术语按声明序创建（父项先于子项由校验 + 内置包排列保证；
        # 上传包经拓扑排序消除顺序依赖）
        ordered = self._topo_order_terms(pack.get("terms") or [])
        id_by_name: dict[str, str] = {}
        fqn_by_name: dict[str, str] = {}  # 父项先创建，深层 parent 引用按已落 FQN 拼派
        for term in ordered:
            body = {
                "name": term["name"],
                "glossary": target_glossary,
                "displayName": term.get("displayName"),
                "description": term.get("description"),
                "synonyms": term.get("synonyms") or [],
                "status": "Draft",
            }
            parent = term.get("parent")
            if parent:
                body["parent"] = {"fullyQualifiedName": fqn_by_name[parent]}
            try:
                entity = await glossary_term_service.create_term(session, body)
            except Exception as error:  # noqa: BLE001 行级错误明细随异常抛出整体回滚
                raise EntityValidationError(
                    f"术语创建失败 {term['name']}: {error}"
                ) from error
            id_by_name[term["name"]] = entity.id
            fqn_by_name[term["name"]] = entity.fully_qualified_name

        relations_created = 0
        for term in pack.get("terms") or []:
            for relation in term.get("relations") or []:
                try:
                    await term_relation_service.add_relation(
                        session,
                        id_by_name[term["name"]],
                        id_by_name[relation["to"]],
                        relation["relationType"],
                    )
                except Exception as error:  # noqa: BLE001 同上
                    raise EntityValidationError(
                        f"关系创建失败 {term['name']} -{relation['relationType']}-> "
                        f"{relation['to']}: {error}"
                    ) from error
                relations_created += 1

        await self._apply_classification(session, pack, target_glossary, fqn_by_name, ordered)
        await self._apply_table_links(session, pack, id_by_name, fqn_by_name)

        return {
            "glossary": target_glossary,
            "termsCreated": len(pack.get("terms") or []),
            "relationsCreated": relations_created,
        }

    async def _apply_classification(
        self,
        session: AsyncSession,
        pack: dict,
        target_glossary: str,
        fqn_by_name: dict[str, str],
        ordered: list[dict],
    ) -> None:
        """包声明 classification 键时对 glossary+全部术语打分类标（同事务失败回滚）"""
        classification = pack.get("classification")
        if not classification:
            return
        from ontology.services.classification.tag_application_service import (
            tag_application_service,
        )

        await tag_application_service.apply_tag(
            session, "glossaries", target_glossary, classification
        )
        for term in ordered:
            await tag_application_service.apply_tag(
                session, "glossaryTerms", fqn_by_name[term["name"]], classification
            )

    async def _apply_table_links(
        self,
        session: AsyncSession,
        pack: dict,
        id_by_name: dict[str, str],
        fqn_by_name: dict[str, str],
    ) -> None:
        """术语声明 tables 键时把术语引用写入表资产 payload.terms（与既有挂载并存）"""
        table_terms: dict[str, list[dict]] = {}
        for term in pack.get("terms") or []:
            for table_fqn in term.get("tables") or []:
                table_terms.setdefault(table_fqn, []).append(term)
        if not table_terms:
            return

        from ontology.registry import get_spec_by_collection

        table_repository = EntityRepository(get_spec_by_collection("tables"))
        found_tables = {
            entity.fully_qualified_name: entity
            for entity in await table_repository.get_by_fqns(session, list(table_terms))
        }
        missing = [fqn for fqn in table_terms if fqn not in found_tables]
        if missing:
            raise EntityNotFoundError(
                f"挂载目标表资产不存在: {missing}（请先完成 hr 资产注册 provision_hr_assets）"
            )
        for table_fqn, terms in table_terms.items():
            table_entity = found_tables[table_fqn]
            payload = dict(table_entity.payload or {})
            # terms 重建为新 list：直接 append 共享 list 会同步变异 ORM 内存
            # payload，赋值时新旧值 == 相等 → payload 列不标记 dirty → 主表
            # UPDATE 漏写（版本行却已记录，主表/版本表静默不一致）
            existing_refs = [dict(ref) for ref in payload.get("terms") or []]
            existing_ids = {ref.get("id") for ref in existing_refs}
            for term in terms:
                if id_by_name[term["name"]] in existing_ids:
                    continue
                existing_refs.append(
                    {
                        "id": id_by_name[term["name"]],
                        "type": "glossaryTerm",
                        "fullyQualifiedName": fqn_by_name[term["name"]],
                        "displayName": term.get("displayName") or term["name"],
                    }
                )
            payload["terms"] = existing_refs
            await table_repository.update_entity(session, table_entity.id, payload=payload)

    def _topo_order_terms(self, terms: list[dict]) -> list[dict]:
        """按 parent 依赖拓扑排序（消除上传包的声明顺序依赖；环已在
        validate_pack 拒绝，此处仅排序）"""
        by_name = {term["name"]: term for term in terms}
        ordered: list[dict] = []
        visited: set[str] = set()

        def visit(term: dict) -> None:
            if term["name"] in visited:
                return
            visited.add(term["name"])
            parent = term.get("parent")
            if parent and parent in by_name:
                visit(by_name[parent])
            ordered.append(term)

        for term in terms:
            visit(term)
        return ordered


def _ensure_pack_shape(pack: dict) -> None:
    """包 JSON 顶层结构校验（进入导入流程前的 400 快速失败）"""
    if not isinstance(pack, dict):
        raise EntityValidationError("包必须为 JSON 对象")
    for key in ("name", "displayName", "description"):
        if not pack.get(key):
            raise EntityValidationError(f"包缺少必填字段: {key}")
    terms = pack.get("terms")
    if not isinstance(terms, list) or not terms:
        raise EntityValidationError("包缺少 terms 数组")
    if len(terms) > MAX_PACK_TERMS:
        raise EntityValidationError(f"包术语数超限: {len(terms)} > {MAX_PACK_TERMS}")


glossary_pack_service = GlossaryPackService()
