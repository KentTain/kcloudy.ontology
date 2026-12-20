"""实体社交服务单元测试（一期任务 6.2）

vote 幂等（同向重复投票不重复计票）、方向翻转迁移票、unVoted 删边清票、
followers 幂等加边（不 bump 版本）。mock 会话，真库行为由集成测试盯防。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.models.entity_relation import EntityRelationEdge
from framework.entity.repository import EntityRepository
from ontology.services.entity.entity_social_service import entity_social_service


def _result(first=None, all_=None) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    return result


def _edge(relation: str, direction: dict | None = None) -> EntityRelationEdge:
    return EntityRelationEdge(
        from_id="u1",
        to_id="e1",
        from_entity="user",
        to_entity="topic",
        relation=relation,
        edge_json=direction or {},
        tenant_id="tenant-1",
    )


def _entity() -> MagicMock:
    entity = MagicMock()
    entity.id = "e1"
    entity.payload = {}
    return entity


def _repository() -> MagicMock:
    repo = MagicMock(spec=EntityRepository)
    repo.spec = MagicMock(entity_type="topic")

    async def _apply(session, entity_id, payload):
        entity = _entity()
        entity.payload = payload
        return entity

    repo.require_by_id = AsyncMock(return_value=_entity())
    repo.update_entity = AsyncMock(side_effect=_apply)
    return repo


def _session(side_effects: list[MagicMock]) -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    session.execute = AsyncMock(side_effect=side_effects)
    return session


@pytest.fixture(autouse=True)
def _tenant_context():
    TenantContext.set_tenant_id("tenant-1")
    yield
    TenantContext.clear()


@pytest.mark.unit
@pytest.mark.asyncio
class TestVoteIdempotency:
    async def test_repeat_same_direction_not_double_counted(self):
        """同用户同向重复投票：边只建一次，upVotes 恒为 1"""
        repo = _repository()

        # 第一次投票：无边 → 建边 → 聚合 1 票
        edge = _edge("voteOf", {"direction": "up"})
        session1 = _session([_result(first=None), _result(all_=[edge])])
        entity1 = await entity_social_service.vote(session1, repo, "e1", "u1", "up")
        assert entity1.payload["votes"]["upVotes"] == 1
        assert session1.add.call_count == 1

        # 第二次同向投票：边已存在 → 不再加边，计数仍为 1
        session2 = _session([_result(first=edge), _result(all_=[edge])])
        entity2 = await entity_social_service.vote(session2, repo, "e1", "u1", "up")
        assert entity2.payload["votes"]["upVotes"] == 1
        assert entity2.payload["votes"]["voters"] == [{"id": "u1", "type": "user", "direction": "up"}]
        session2.add.assert_not_called()

    async def test_direction_flip_moves_vote(self):
        """up → down：更新既有边的方向，票从 up 迁移到 down（不产生第二张票）"""
        repo = _repository()
        edge = _edge("voteOf", {"direction": "up"})
        session = _session([_result(first=edge), _result(all_=[edge])])
        entity = await entity_social_service.vote(session, repo, "e1", "u1", "down")
        assert edge.edge_json == {"direction": "down"}
        assert entity.payload["votes"]["upVotes"] == 0
        assert entity.payload["votes"]["downVotes"] == 1
        session.add.assert_not_called()

    async def test_unvoted_removes_edge_and_count(self):
        """unVoted：删除投票边，冗余计数同步归零"""
        repo = _repository()
        session = _session([_result(), _result(all_=[])])
        entity = await entity_social_service.vote(session, repo, "e1", "u1", "unVoted")
        assert entity.payload["votes"] == {
            "upVotes": 0,
            "downVotes": 0,
            "voters": [],
        }

    async def test_invalid_direction_rejected(self):
        repo = _repository()
        session = _session([])
        from ontology.common.exceptions import OntologyError

        with pytest.raises(OntologyError):
            await entity_social_service.vote(session, repo, "e1", "u1", "sideways")


@pytest.mark.unit
@pytest.mark.asyncio
class TestFollowerIdempotency:
    async def test_add_follower_creates_edge_once(self):
        repo = _repository()
        # 无边 → 建边
        session1 = _session([_result(first=None)])
        await entity_social_service.add_follower(session1, repo, "e1", "u1")
        assert session1.add.call_count == 1
        added = session1.add.call_args.args[0]
        assert added.relation == "followerOf"
        assert added.from_id == "u1"
        assert added.to_id == "e1"
        assert added.to_entity == "topic"

        # 已关注 → 不重复建边
        session2 = _session([_result(first=_edge("followerOf"))])
        await entity_social_service.add_follower(session2, repo, "e1", "u1")
        session2.add.assert_not_called()

    async def test_remove_follower_deletes_edge(self):
        """取消关注：删 followerOf 边（不 bump 版本、不改 payload）"""
        repo = _repository()
        session = _session([MagicMock()])
        await entity_social_service.remove_follower(session, repo, "e1", "u1")
        repo.require_by_id.assert_awaited_once()
        executed = session.execute.await_args.args[0]
        compiled = executed.compile()
        assert compiled.params == {
            "relation_1": "followerOf",
            "from_id_1": "u1",
            "to_id_1": "e1",
        }
        assert session.add.call_count == 0

    async def test_remove_follower_idempotent_when_edge_missing(self):
        """边不存在（幂等）：delete 语句天然零行，不报错不建边"""
        repo = _repository()
        session = _session([MagicMock()])
        await entity_social_service.remove_follower(session, repo, "e1", "u1")
        session.add.assert_not_called()

    async def test_follower_ids_reads_edges(self):
        repo = _repository()
        session = _session([_result(all_=["u1", "u2"])])
        ids = await entity_social_service.follower_ids(session, "e1")
        assert ids == ["u1", "u2"]
