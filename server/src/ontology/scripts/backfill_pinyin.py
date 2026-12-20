"""拼音物化存量回填（C7 任务 2.2，design D3）

幂等回填全部实体类型的 payload.pinyin，口径与写路径钩子
（EntityRepository._materialize_pinyin）一致：build_pinyin(name,
payload.displayName)，仅缺失/不一致时整 payload 行级 UPDATE。

不走 repository——不递增版本、不落版本快照、不发变更事件、
不投递嵌入/图谱投影任务。含软删实体（restore 不触发物化）。
不注册租户拦截器：回填面向全租户存量。

交付不自动跑。用法：

    uv run python -m ontology.scripts.backfill_pinyin [--dry-run] [--batch-size 500]
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from sqlalchemy import select

logger = logging.getLogger("ontology.backfill_pinyin")


async def _backfill_spec(
    session,
    spec,
    *,
    dry_run: bool,
    batch_size: int,
) -> tuple[int, int, int]:
    """返回 (扫描行数, 需补齐行数, 实际落库行数)；dry-run 下落库恒为 0"""
    from ontology.common.pinyin_utils import build_pinyin

    model = spec.model
    scanned = 0
    pending = 0
    updated = 0
    last_id = ""
    while True:
        query = select(model).order_by(model.id).limit(batch_size)
        if "entity_type" in model.__table__.columns:
            # D8 共享单表：按 entity_type 隔离，与仓储 _type_scoped 同口径
            query = query.where(model.entity_type == spec.entity_type)
        rows = list(
            (await session.execute(query.where(model.id > last_id))).scalars().all()
        )
        if not rows:
            break
        changed = 0
        for row in rows:
            last_id = row.id
            scanned += 1
            payload = row.payload
            if not isinstance(payload, dict):
                continue
            pinyin = build_pinyin(row.name, payload.get("displayName"))
            if pinyin is None or payload.get("pinyin") == pinyin:
                continue
            pending += 1
            if dry_run:
                continue
            row.payload = {**payload, "pinyin": pinyin}
            changed += 1
            updated += 1
        if changed:
            await session.commit()
    return scanned, pending, updated


async def run(*, dry_run: bool, batch_size: int) -> None:
    from framework.entity.registry import ENTITY_REGISTRY

    from framework.database.core.engine_pool import get_engine_pool

    total_scanned = 0
    total_pending = 0
    total_updated = 0
    async with get_engine_pool().session() as session:
        for entity_type in sorted(ENTITY_REGISTRY):
            spec = ENTITY_REGISTRY[entity_type]
            scanned, pending, updated = await _backfill_spec(
                session, spec, dry_run=dry_run, batch_size=batch_size
            )
            total_scanned += scanned
            total_pending += pending
            total_updated += updated
            logger.info(
                "%s%-22s 扫描 %d 条，需补齐 %d 条，落库 %d 条",
                "[dry-run] " if dry_run else "",
                entity_type,
                scanned,
                pending,
                updated,
            )
    logger.info(
        "回填完成%s：共扫描 %d 条，需补齐 %d 条，落库 %d 条",
        "（演练）" if dry_run else "",
        total_scanned,
        total_pending,
        total_updated,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="ontology 拼音物化存量回填（幂等，交付不自动跑）"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="只统计需补齐数量，不落库"
    )
    parser.add_argument("--batch-size", type=int, default=500, help="分页批量大小")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    from framework.configs import get_settings, init_settings
    from framework.database.core.engine_pool import init_default_engine
    from framework.utils.path import CONFIG_FOLDER

    init_settings(CONFIG_FOLDER)
    init_default_engine(get_settings().sqlalchemy.url)
    asyncio.run(run(dry_run=args.dry_run, batch_size=args.batch_size))


if __name__ == "__main__":
    main()
