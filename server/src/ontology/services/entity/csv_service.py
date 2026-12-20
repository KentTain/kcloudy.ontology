"""实体 CSV 导入导出通用服务（design.md D5/D1）

- glossary tree 模式：术语表 → glossaryTerm 子树，创建式导入（已存在报错）。
- glossaryTerm tree 模式（C1）：术语子树导出；导入按 FQN 幂等 upsert。
- classification tree 模式（C1）：分类根行 + 标签树导出；导入跳过空
  parent 行，标签按 FQN 幂等 upsert（一级标签走 tag_service 保留
  classification 引用，深层标签仓储直建带 parent 引用）。
- flat 模式（其余 csv capability 实体）：以 root FQN 为根的同类实体
  行集导出（服务族附 serviceType 列并经响应脱敏）；导入以 root 为
  缺省父容器逐行 upsert（存在则更新通用列）。

通用语义：扁平字段白名单、dryRun、验证先行任一行失败全部不落库
（原子），逐行错误报告。
"""

import csv
import io

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError, OntologyError
from ontology.entities import (
    CLASSIFICATION_SPEC,
    GLOSSARY_SPEC,
    GLOSSARY_TERM_SPEC,
    TAG_SPEC,
)
from ontology.models.glossary import GlossaryTermEntity
from ontology.services.classification.classification_service import tag_service
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.glossary.glossary_service import glossary_term_service

GENERIC_CSV_FIELDS = ["name", "parent", "displayName", "description", "owner", "tags"]
GLOSSARY_TREE_CSV_FIELDS = ["name", "parent", "displayName", "description", "status"]
CLASSIFICATION_TREE_CSV_FIELDS = [
    "name",
    "parent",
    "displayName",
    "description",
    "mutuallyExclusive",
]
SERVICE_CSV_FIELDS = [
    "name",
    "parent",
    "displayName",
    "description",
    "serviceType",
    "owner",
    "tags",
]




from framework.entity.capabilities import CsvImportError


class EntityCsvService:
    """按 EntitySpec 驱动的 CSV 导出/导入（spec.capabilities.csv 声明启用）"""

    async def export(self, session: AsyncSession, spec, root_fqn: str) -> str:
        if spec.entity_type == GLOSSARY_SPEC.entity_type:
            return await self._export_glossary_tree(session, root_fqn)
        if spec.entity_type == GLOSSARY_TERM_SPEC.entity_type:
            return await self._export_term_tree(session, root_fqn)
        if spec.entity_type == CLASSIFICATION_SPEC.entity_type:
            return await self._export_classification_tree(session, root_fqn)
        return await self._export_flat(session, spec, root_fqn)

    async def import_csv(
        self,
        session: AsyncSession,
        spec,
        root_fqn: str,
        csv_text: str,
        dry_run: bool = False,
    ) -> dict:
        if spec.entity_type == GLOSSARY_SPEC.entity_type:
            return await self._import_glossary_tree(
                session, root_fqn, csv_text, dry_run=dry_run
            )
        if spec.entity_type == GLOSSARY_TERM_SPEC.entity_type:
            return await self._import_term_tree(
                session, root_fqn, csv_text, dry_run=dry_run
            )
        if spec.entity_type == CLASSIFICATION_SPEC.entity_type:
            return await self._import_classification_tree(
                session, root_fqn, csv_text, dry_run=dry_run
            )
        return await self._import_flat(
            session, spec, root_fqn, csv_text, dry_run=dry_run
        )

    def documentation(self, spec) -> str:
        """CSV 模板表头（与该实体类型导出/导入列一致）"""
        buffer = io.StringIO()
        csv.DictWriter(buffer, fieldnames=self._documentation_fields(spec)).writeheader()
        return buffer.getvalue()

    @staticmethod
    def _documentation_fields(spec) -> list[str]:
        if spec.entity_type in (GLOSSARY_SPEC.entity_type, GLOSSARY_TERM_SPEC.entity_type):
            return GLOSSARY_TREE_CSV_FIELDS
        if spec.entity_type == CLASSIFICATION_SPEC.entity_type:
            return CLASSIFICATION_TREE_CSV_FIELDS
        if spec.entity_type.endswith("Service"):
            return SERVICE_CSV_FIELDS
        return GENERIC_CSV_FIELDS

    # ------------------------------------------------------------------
    # tree 模式（glossary）
    # ------------------------------------------------------------------

    async def _export_glossary_tree(self, session: AsyncSession, glossary_fqn: str) -> str:
        glossary_repository = EntityRepository(GLOSSARY_SPEC)
        glossary = await glossary_repository.get_by_fqn(session, glossary_fqn)
        if glossary is None:
            raise EntityNotFoundError(f"术语表不存在: {glossary_fqn}")
        term_repository = EntityRepository(GLOSSARY_TERM_SPEC)
        terms = sorted(
            await self._iter_glossary_terms(session, glossary_fqn),
            key=lambda term: term.fully_qualified_name,
        )

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=GLOSSARY_TREE_CSV_FIELDS)
        writer.writeheader()
        for term in terms:
            payload = term.payload or {}
            parent_fqn = (payload.get("parent") or {}).get("fullyQualifiedName", glossary_fqn)
            writer.writerow(
                {
                    "name": term.name,
                    "parent": parent_fqn,
                    "displayName": payload.get("displayName", ""),
                    "description": payload.get("description", ""),
                    "status": payload.get("status", "Draft"),
                }
            )
        return buffer.getvalue()

    async def _import_glossary_tree(
        self, session: AsyncSession, glossary_fqn: str, csv_text: str, dry_run: bool
    ) -> dict:
        glossary_repository = EntityRepository(GLOSSARY_SPEC)
        glossary = await glossary_repository.get_by_fqn(session, glossary_fqn)
        if glossary is None:
            raise EntityNotFoundError(f"术语表不存在: {glossary_fqn}")
        term_repository = EntityRepository(GLOSSARY_TERM_SPEC)

        rows = list(csv.DictReader(io.StringIO(csv_text)))
        errors: list[dict] = []
        planned: list[dict] = []
        seen_fqns: set[str] = set()

        for index, row in enumerate(rows, start=2):  # 表头为第 1 行
            name = (row.get("name") or "").strip()
            parent = (row.get("parent") or "").strip()
            if not name:
                errors.append({"row": index, "error": "name 为空"})
                continue
            if "." in name:
                errors.append({"row": index, "error": f"name 禁止包含 '.': {name}"})
                continue

            if parent:
                parent_ok = parent == glossary_fqn or parent in seen_fqns
                if not parent_ok:
                    existing_parent = await term_repository.get_by_fqn(session, parent)
                    parent_ok = existing_parent is not None
                if not parent_ok:
                    errors.append({"row": index, "error": f"父术语不存在: {parent}"})
                    continue
                base = glossary_fqn if parent == glossary_fqn else parent
            else:
                base = glossary_fqn

            fqn = f"{base}.{name}"
            if fqn in seen_fqns:
                errors.append({"row": index, "error": f"文件内重复术语: {fqn}"})
                continue
            if (
                await term_repository.get_by_fqn(session, fqn, include_deleted=True)
                is not None
            ):
                errors.append({"row": index, "error": f"术语已存在: {fqn}"})
                continue

            seen_fqns.add(fqn)
            planned.append(
                {
                    "name": name,
                    "glossary": glossary_fqn,
                    "parent": (
                        {"fullyQualifiedName": parent}
                        if parent and parent != glossary_fqn
                        else None
                    ),
                    "displayName": row.get("displayName") or None,
                    "description": row.get("description") or None,
                    "status": row.get("status") or "Draft",
                }
            )

        if errors:
            raise CsvImportError(errors)
        if dry_run:
            return {"dryRun": True, "created": len(planned), "updated": 0, "errors": []}

        for body in planned:
            await glossary_term_service.create_term(session, body)
        return {"dryRun": False, "created": len(planned), "updated": 0, "errors": []}

    async def _iter_glossary_terms(
        self, session: AsyncSession, glossary_fqn: str
    ) -> list[GlossaryTermEntity]:
        """列出术语表下全部术语（FQN 前缀过滤，父先于子）"""
        query = (
            select(GlossaryTermEntity)
            .where(
                GlossaryTermEntity.deleted.is_(False),
                GlossaryTermEntity.fully_qualified_name.like(f"{glossary_fqn}.%"),
            )
            .order_by(GlossaryTermEntity.fully_qualified_name)
        )
        result = await session.execute(query)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # tree 模式（glossaryTerm 子树，C1）
    # ------------------------------------------------------------------

    async def _export_term_tree(self, session: AsyncSession, root_fqn: str) -> str:
        repository = EntityRepository(GLOSSARY_TERM_SPEC)
        root = await repository.get_by_fqn(session, root_fqn)
        if root is None:
            raise EntityNotFoundError(f"术语不存在: {root_fqn}")
        terms = [root] + sorted(
            await self._iter_glossary_terms(session, root_fqn),
            key=lambda term: term.fully_qualified_name,
        )

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=GLOSSARY_TREE_CSV_FIELDS)
        writer.writeheader()
        for term in terms:
            payload = term.payload or {}
            fqn = term.fully_qualified_name
            if fqn == root_fqn:
                parent_fqn = ""
            else:
                parent_fqn = (payload.get("parent") or {}).get("fullyQualifiedName") or (
                    fqn.rsplit(".", 1)[0] if "." in fqn else ""
                )
            writer.writerow(
                {
                    "name": term.name,
                    "parent": parent_fqn,
                    "displayName": payload.get("displayName", ""),
                    "description": payload.get("description", ""),
                    "status": payload.get("status", "Draft"),
                }
            )
        return buffer.getvalue()

    async def _import_term_tree(
        self, session: AsyncSession, root_fqn: str, csv_text: str, dry_run: bool
    ) -> dict:
        """术语子树导入：按 FQN 幂等 upsert（存在则更新，缺失则创建）"""
        repository = EntityRepository(GLOSSARY_TERM_SPEC)
        root = await repository.get_by_fqn(session, root_fqn)
        if root is None:
            raise EntityNotFoundError(f"术语不存在: {root_fqn}")
        glossary_fqn = root_fqn.split(".")[0]

        rows = list(csv.DictReader(io.StringIO(csv_text)))
        errors: list[dict] = []
        planned_create: list[dict] = []
        planned_update: list[dict] = []
        seen_fqns: set[str] = set()

        for index, row in enumerate(rows, start=2):
            name = (row.get("name") or "").strip()
            parent = (row.get("parent") or "").strip()
            if not name:
                errors.append({"row": index, "error": "name 为空"})
                continue
            if "." in name:
                errors.append({"row": index, "error": f"name 禁止包含 '.': {name}"})
                continue
            # 导出根行回写：跳过，保证导出文件可幂等回灌
            if not parent and name == root.name:
                continue

            if not parent or parent == root_fqn:
                base = root_fqn
            elif parent.startswith(f"{root_fqn}."):
                if (
                    parent not in seen_fqns
                    and await repository.get_by_fqn(session, parent) is None
                ):
                    errors.append({"row": index, "error": f"父术语不存在: {parent}"})
                    continue
                base = parent
            else:
                errors.append({"row": index, "error": f"父术语不在子树内: {parent}"})
                continue

            fqn = f"{base}.{name}"
            if fqn in seen_fqns:
                errors.append({"row": index, "error": f"文件内重复术语: {fqn}"})
                continue
            seen_fqns.add(fqn)

            fields = {
                "displayName": (row.get("displayName") or "").strip(),
                "description": (row.get("description") or "").strip(),
                "status": (row.get("status") or "").strip() or "Draft",
            }
            existing = await repository.get_by_fqn(session, fqn)
            if existing is not None:
                planned_update.append({"entity": existing, "fields": fields})
            else:
                planned_create.append(
                    {
                        "name": name,
                        "glossary": glossary_fqn,
                        "parent": {"fullyQualifiedName": base},
                        "displayName": fields["displayName"] or None,
                        "description": fields["description"] or None,
                        "status": fields["status"],
                    }
                )

        if errors:
            raise CsvImportError(errors)
        if dry_run:
            return {
                "dryRun": True,
                "created": len(planned_create),
                "updated": len(planned_update),
                "errors": [],
            }

        for item in planned_update:
            entity = item["entity"]
            payload = {**(entity.payload or {}), **item["fields"]}
            await repository.update_entity(session, entity.id, payload=payload)
        for body in planned_create:
            await glossary_term_service.create_term(session, body)
        return {
            "dryRun": False,
            "created": len(planned_create),
            "updated": len(planned_update),
            "errors": [],
        }

    # ------------------------------------------------------------------
    # tree 模式（classification → tag 树，C1）
    # ------------------------------------------------------------------

    async def _export_classification_tree(self, session: AsyncSession, root_fqn: str) -> str:
        repository = EntityRepository(CLASSIFICATION_SPEC)
        root = await repository.get_by_fqn(session, root_fqn)
        if root is None:
            raise EntityNotFoundError(f"分类不存在: {root_fqn}")
        tags = sorted(
            await self._iter_descendants(session, TAG_SPEC, root_fqn),
            key=lambda tag: tag.fully_qualified_name,
        )

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=CLASSIFICATION_TREE_CSV_FIELDS)
        writer.writeheader()
        root_payload = root.payload or {}
        writer.writerow(
            {
                "name": root.name,
                "parent": "",
                "displayName": root_payload.get("displayName", ""),
                "description": root_payload.get("description", ""),
                "mutuallyExclusive": bool(root_payload.get("mutuallyExclusive", False)),
            }
        )
        for tag in tags:
            payload = tag.payload or {}
            fqn = tag.fully_qualified_name
            parent_fqn = (payload.get("parent") or {}).get("fullyQualifiedName") or (
                fqn.rsplit(".", 1)[0] if "." in fqn else root_fqn
            )
            writer.writerow(
                {
                    "name": tag.name,
                    "parent": parent_fqn,
                    "displayName": payload.get("displayName", ""),
                    "description": payload.get("description", ""),
                    "mutuallyExclusive": "",
                }
            )
        return buffer.getvalue()

    async def _import_classification_tree(
        self, session: AsyncSession, root_fqn: str, csv_text: str, dry_run: bool
    ) -> dict:
        """分类树导入：跳过根行（parent 为空），标签按 FQN 幂等 upsert"""
        repository = EntityRepository(CLASSIFICATION_SPEC)
        root = await repository.get_by_fqn(session, root_fqn)
        if root is None:
            raise EntityNotFoundError(f"分类不存在: {root_fqn}")
        tag_repository = EntityRepository(TAG_SPEC)

        rows = list(csv.DictReader(io.StringIO(csv_text)))
        errors: list[dict] = []
        planned_create: list[dict] = []
        planned_update: list[dict] = []
        seen_fqns: set[str] = set()

        for index, row in enumerate(rows, start=2):
            name = (row.get("name") or "").strip()
            if not name:
                errors.append({"row": index, "error": "name 为空"})
                continue
            if "." in name:
                errors.append({"row": index, "error": f"name 禁止包含 '.': {name}"})
                continue
            raw_parent = (row.get("parent") or "").strip()
            # 导出根行回写：跳过，保证导出文件可幂等回灌
            if not raw_parent and name == root.name:
                continue
            parent = raw_parent or root_fqn
            if parent != root_fqn and parent not in seen_fqns:
                if await tag_repository.get_by_fqn(session, parent) is None:
                    errors.append({"row": index, "error": f"父标签不存在: {parent}"})
                    continue
            fqn = f"{parent}.{name}"
            if fqn in seen_fqns:
                errors.append({"row": index, "error": f"文件内重复标签: {fqn}"})
                continue
            seen_fqns.add(fqn)

            fields = {
                "displayName": (row.get("displayName") or "").strip(),
                "description": (row.get("description") or "").strip(),
            }
            existing = await tag_repository.get_by_fqn(session, fqn)
            if existing is not None:
                planned_update.append({"entity": existing, "fields": fields})
            else:
                planned_create.append(
                    {"name": name, "parent": parent, "fqn": fqn, "fields": fields}
                )

        if errors:
            raise CsvImportError(errors)
        if dry_run:
            return {
                "dryRun": True,
                "created": len(planned_create),
                "updated": len(planned_update),
                "errors": [],
            }

        for item in planned_update:
            entity = item["entity"]
            payload = {**(entity.payload or {}), **item["fields"]}
            await tag_repository.update_entity(session, entity.id, payload=payload)
        for item in planned_create:
            if item["parent"] == root_fqn:
                # 一级标签走 tag_service，保留 classification 引用
                await tag_service.create_tag(
                    session,
                    {
                        "name": item["name"],
                        "classification": root_fqn,
                        "displayName": item["fields"]["displayName"] or None,
                        "description": item["fields"]["description"] or None,
                    },
                )
            else:
                payload: dict = {"parent": {"fullyQualifiedName": item["parent"]}}
                if item["fields"]["displayName"]:
                    payload["displayName"] = item["fields"]["displayName"]
                if item["fields"]["description"]:
                    payload["description"] = item["fields"]["description"]
                await tag_repository.create(
                    session,
                    name=item["name"],
                    payload=payload,
                    fully_qualified_name=item["fqn"],
                )
        return {
            "dryRun": False,
            "created": len(planned_create),
            "updated": len(planned_update),
            "errors": [],
        }

    # ------------------------------------------------------------------
    # flat 模式（通用实体）
    # ------------------------------------------------------------------

    async def _export_flat(self, session: AsyncSession, spec, root_fqn: str) -> str:
        repository = EntityRepository(spec)
        root = await repository.get_by_fqn(session, root_fqn)
        if root is None:
            raise EntityNotFoundError(f"{spec.entity_type} 不存在: {root_fqn}")
        entities = [root] + await self._iter_descendants(session, spec, root_fqn)
        is_service = spec.entity_type.endswith("Service")

        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer, fieldnames=SERVICE_CSV_FIELDS if is_service else GENERIC_CSV_FIELDS
        )
        writer.writeheader()
        for entity in entities:
            payload = entity.payload or {}
            if spec.csv_mask is not None:
                # 服务族导出前经响应脱敏（连接凭证不明文出现；按 spec 声明驱动）
                payload = spec.csv_mask(dict(payload))
            fqn = entity.fully_qualified_name
            parent = fqn.rsplit(".", 1)[0] if "." in fqn else ""
            owner = (payload.get("owner") or {}).get("id", "")
            tags = ",".join(
                t.get("tagFQN", "") for t in (payload.get("tags") or []) if isinstance(t, dict)
            )
            row = {
                "name": entity.name,
                "parent": parent,
                "displayName": payload.get("displayName", ""),
                "description": payload.get("description", ""),
            }
            if is_service:
                row["serviceType"] = payload.get("serviceType", "")
            row.update({"owner": owner, "tags": tags})
            writer.writerow(row)
        return buffer.getvalue()

    async def _import_flat(
        self,
        session: AsyncSession,
        spec,
        root_fqn: str,
        csv_text: str,
        dry_run: bool,
    ) -> dict:
        repository = EntityRepository(spec)
        root = await repository.get_by_fqn(session, root_fqn)
        if root is None:
            raise EntityNotFoundError(f"{spec.entity_type} 不存在: {root_fqn}")

        rows = list(csv.DictReader(io.StringIO(csv_text)))
        errors: list[dict] = []
        planned_create: list[dict] = []
        planned_update: list[dict] = []
        seen_fqns: set[str] = set()

        for index, row in enumerate(rows, start=2):
            name = (row.get("name") or "").strip()
            if not name:
                errors.append({"row": index, "error": "name 为空"})
                continue
            raw_parent = (row.get("parent") or "").strip()
            if not raw_parent and name == root.name:
                # 根实体自身行：按根 FQN 更新，保证导出文件可幂等回灌
                planned_update.append(
                    {"entity": root, "fields": self._parse_generic_fields(row)}
                )
                continue
            if "." in name:
                errors.append({"row": index, "error": f"name 禁止包含 '.': {name}"})
                continue
            parent = raw_parent or root_fqn
            if parent != root_fqn and parent not in seen_fqns:
                if await repository.get_by_fqn(session, parent) is None:
                    errors.append({"row": index, "error": f"父实体不存在: {parent}"})
                    continue
            fqn = f"{parent}.{name}"
            if fqn in seen_fqns:
                errors.append({"row": index, "error": f"文件内重复 FQN: {fqn}"})
                continue
            seen_fqns.add(fqn)

            fields = self._parse_generic_fields(row)
            existing = await repository.get_by_fqn(session, fqn, include_deleted=True)
            if existing is not None:
                if existing.deleted:
                    errors.append(
                        {"row": index, "error": f"FQN 已被软删实体占用: {fqn}"}
                    )
                    continue
                planned_update.append({"entity": existing, "fields": fields})
            else:
                planned_create.append({"name": name, "fqn": fqn, "fields": fields})

        if errors:
            raise CsvImportError(errors)
        if dry_run:
            return {
                "dryRun": True,
                "created": len(planned_create),
                "updated": len(planned_update),
                "errors": [],
            }

        for item in planned_update:
            entity = item["entity"]
            payload = {**(entity.payload or {}), **self._payload_fields(item["fields"])}
            await repository.update_entity(session, entity.id, payload=payload)
        for item in planned_create:
            await repository.create(
                session,
                name=item["name"],
                payload=self._payload_fields(item["fields"]),
                fully_qualified_name=item["fqn"],
            )
        return {
            "dryRun": False,
            "created": len(planned_create),
            "updated": len(planned_update),
            "errors": [],
        }

    async def _iter_descendants(self, session: AsyncSession, spec, root_fqn: str) -> list:
        model = spec.model
        query = (
            select(model)
            .where(
                model.deleted.is_(False),
                model.fully_qualified_name.like(f"{root_fqn}.%"),
            )
            .order_by(model.fully_qualified_name)
        )
        result = await session.execute(query)
        return list(result.scalars().all())

    @staticmethod
    def _parse_generic_fields(row: dict) -> dict:
        def _clean(key: str) -> str:
            return (row.get(key) or "").strip()

        tags = [t.strip() for t in _clean("tags").split(",") if t.strip()]
        return {
            "displayName": _clean("displayName"),
            "description": _clean("description"),
            "owner": _clean("owner"),
            "tags": tags,
        }

    @staticmethod
    def _payload_fields(fields: dict) -> dict:
        payload: dict = {}
        if fields["displayName"]:
            payload["displayName"] = fields["displayName"]
        if fields["description"]:
            payload["description"] = fields["description"]
        if fields["owner"]:
            payload["owner"] = {"id": fields["owner"], "type": "user"}
        if fields["tags"]:
            payload["tags"] = [{"tagFQN": t} for t in fields["tags"]]
        return payload


entity_csv_service = EntityCsvService()
