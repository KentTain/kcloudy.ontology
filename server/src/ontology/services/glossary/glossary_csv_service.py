"""glossary CSV 服务（D5 泛化后薄壳：逻辑收敛至 csv_service，签名保持兼容）"""

from sqlalchemy.ext.asyncio import AsyncSession

from ontology.services.entity.csv_service import (  # noqa: F401  再导出兼容既有引用
    CsvImportError,
    entity_csv_service,
)


class GlossaryCsvService:
    """术语表 CSV 导出/导入薄壳，委托通用 EntityCsvService 的 tree 分支"""

    async def export_glossary(self, session: AsyncSession, glossary_fqn: str) -> str:
        from ontology.entities import GLOSSARY_SPEC

        return await entity_csv_service.export(session, GLOSSARY_SPEC, glossary_fqn)

    async def import_glossary(
        self,
        session: AsyncSession,
        glossary_fqn: str,
        csv_text: str,
        dry_run: bool = False,
    ) -> dict:
        from ontology.entities import GLOSSARY_SPEC

        return await entity_csv_service.import_csv(
            session, GLOSSARY_SPEC, glossary_fqn, csv_text, dry_run=dry_run
        )


glossary_csv_service = GlossaryCsvService()
