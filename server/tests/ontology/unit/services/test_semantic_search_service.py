"""语义检索三引擎单元测试（C7 任务 3.3）

mock 会话驱动 service 逻辑分支：semantic 空词 400/提供方 503/type 过滤
收敛/跨 spec 去重排序；similar 类型与实体 404/无向量 vectorReady 信号/
排除自身；recommendations 用户 404/无历史回退热门/共现加权翻转排序/
排除已浏览。spec 集收缩为两个真实 spec 以便 execute 计数断言。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

import ontology.services.search.search_service as search_module
import ontology.services.search.semantic_search_service as semantic_module
from metadata_ingestion.entities import SERVICE_SPECS
from ontology.services.search.semantic_search_service import semantic_search_service

_NOW = SimpleNamespace()


def _mappings_result(rows):
    result = MagicMock()
    result.mappings.return_value.all.return_value = rows
    return result


def _scalars_result(first=None, all_=None):
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    return result


def _search_row(id_, distance, payload=None, entity_type="databaseService"):
    return {
        "id": id_,
        "name": f"n-{id_}",
        "fqn": f"fqn-{id_}",
        "payload": payload if payload is not None else {},
        "entity_type": entity_type,
        "distance": distance,
    }


def _install_specs(monkeypatch):
    """spec 集收缩为两个真实 spec：execute 计数可控"""
    monkeypatch.setattr(
        semantic_module,
        "_SEARCHABLE_SPECS",
        {
            "databaseService": SERVICE_SPECS["databaseService"],
            "storageService": SERVICE_SPECS["storageService"],
        },
    )


@pytest.fixture()
def stub_provider(monkeypatch):
    def _install(vectors=None, error=None):
        provider = MagicMock()
        if error is not None:
            provider.embed = AsyncMock(side_effect=error)
        else:
            provider.embed = AsyncMock(return_value=vectors)
        monkeypatch.setattr(search_module, "get_embedding_provider", lambda: provider)
        return provider

    return _install


@pytest.mark.unit
class TestSemanticEngine:
    async def test_empty_q_rejected(self):
        session = AsyncMock()
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.semantic_search(session, "   ")
        assert exc.value.status_code == 400

    async def test_provider_error_maps_503(self, stub_provider):
        stub_provider(error=RuntimeError("boom"))
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.semantic_search(AsyncMock(), "q")
        assert exc.value.status_code == 503

    async def test_unknown_entity_type_404(self):
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.semantic_search(
                AsyncMock(), "q", "noSuchType"
            )
        assert exc.value.status_code == 404

    async def test_type_filter_converges_to_single_query(self, stub_provider):
        stub_provider(vectors=[[0.1] * 4])
        session = AsyncMock()
        session.execute = AsyncMock(return_value=_mappings_result([]))
        await semantic_search_service.semantic_search(
            session, "q", "databaseService"
        )
        assert session.execute.await_count == 1

    async def test_cross_spec_dedup_and_score_order(self, stub_provider, monkeypatch):
        _install_specs(monkeypatch)
        stub_provider(vectors=[[0.1] * 4])
        session = AsyncMock()
        # 每 spec 一次 execute；databaseService 返回重复 id 两行 + 高分行
        session.execute = AsyncMock(
            side_effect=[
                _mappings_result(
                    [
                        _search_row("dup", 0.5),
                        _search_row("dup", 0.2),
                        _search_row("a", 0.1),
                    ]
                ),
                _mappings_result([_search_row("b", 0.3, entity_type="storageService")]),
            ]
        )
        out = await semantic_search_service.semantic_search(session, "q", limit=10)
        ids = [item["id"] for item in out["data"]]
        # score = 1 - distance 降序：a(0.9) > dup(0.8，保留最近距离 0.2) > b(0.7)
        assert ids == ["a", "dup", "b"]
        assert out["total"] == 3
        # OM 游标分页：offset=0 无 before；3 条数据 limit 10 无 after
        assert "before" not in out["paging"]
        assert "after" not in out["paging"]


@pytest.mark.unit
class TestSimilarEngine:
    async def test_unknown_type_404(self):
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.similar_entities(
                AsyncMock(), "noSuchType", "e1"
            )
        assert exc.value.status_code == 404

    async def test_missing_entity_404(self):
        session = AsyncMock()
        session.execute = AsyncMock(return_value=_scalars_result(first=None))
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.similar_entities(
                session, "databaseService", "missing"
            )
        assert exc.value.status_code == 404

    async def test_missing_vector_signal(self, monkeypatch):
        _install_specs(monkeypatch)
        session = AsyncMock()
        entity = SimpleNamespace(id="e1", payload={})
        session.execute = AsyncMock(
            side_effect=[_scalars_result(first=entity), _scalars_result(first=None)]
        )
        out = await semantic_search_service.similar_entities(
            session, "databaseService", "e1"
        )
        assert out == {"data": [], "total": 0, "vectorReady": False}

    async def test_neighborhood_excludes_self(self, stub_provider, monkeypatch):
        _install_specs(monkeypatch)
        captured = {}

        def _fake_query(spec, embedding, *, exclude_ids=None):
            captured["exclude_ids"] = exclude_ids
            return MagicMock(name="query")

        monkeypatch.setattr(semantic_module, "_neighborhood_query", _fake_query)
        session = AsyncMock()
        entity = SimpleNamespace(id="e1", payload={})
        embedding_row = SimpleNamespace(embedding=[0.2] * 4)
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(first=entity),
                _scalars_result(first=embedding_row),
                _mappings_result([_search_row("other", 0.2)]),
            ]
        )
        out = await semantic_search_service.similar_entities(
            session, "databaseService", "e1"
        )
        assert captured["exclude_ids"] == {"e1"}
        assert [item["id"] for item in out["data"]] == ["other"]
        assert out["vectorReady"] is True


@pytest.mark.unit
class TestRecommendationEngine:
    def _session(self, *results):
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=list(results))
        return session

    async def test_missing_user_404(self):
        session = self._session(_scalars_result(first=None))
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.recommendations(session, "u-missing")
        assert exc.value.status_code == 404

    async def test_no_history_no_report_empty(self, monkeypatch):
        from datetime import datetime, timezone

        _install_specs(monkeypatch)
        user = SimpleNamespace(id="u1")
        session = self._session(
            _scalars_result(first=user),
            _scalars_result(all_=[]),
            _scalars_result(first=None),
        )
        out = await semantic_search_service.recommendations(session, "u1")
        assert out == {"data": [], "total": 0}

    async def test_hot_fallback_from_report_data(self, monkeypatch):
        from datetime import datetime, timezone

        _install_specs(monkeypatch)
        user = SimpleNamespace(id="u1")
        report_row = SimpleNamespace(
            data={
                "items": [
                    {"entityType": "databaseService", "entityFqn": "svc-b", "viewCount": 5}
                ]
            }
        )
        hot_row = SimpleNamespace(
            id="e-b",
            name="svc-b",
            fully_qualified_name="svc-b",
            payload={"displayName": "B"},
        )
        session = self._session(
            _scalars_result(first=user),
            _scalars_result(all_=[]),
            _scalars_result(first=report_row),
            _scalars_result(all_=[hot_row]),
        )
        out = await semantic_search_service.recommendations(session, "u1")
        assert out["total"] == 1
        assert out["data"][0]["id"] == "e-b"
        assert out["data"][0]["fullyQualifiedName"] == "svc-b"

    async def test_history_neighborhood_with_cooccur_weighting(
        self, monkeypatch
    ):
        from datetime import datetime, timezone

        _install_specs(monkeypatch)
        user = SimpleNamespace(id="u1")
        event = SimpleNamespace(
            entity_type="databaseService",
            entity_fqn="svc-a",
            event_ts=datetime.now(timezone.utc),
        )
        browsed = SimpleNamespace(
            id="e-a",
            payload={
                "tags": [{"tagFQN": "Pii"}],
                "domain": {"fullyQualifiedName": "sales"},
            },
        )
        # cand-tag 原始相似度更低但共现加权后反超 cand-plain
        cand_tag = _search_row(
            "cand-tag",
            0.15,
            payload={
                "tags": [{"tagFQN": "Pii"}],
                "domain": {"fullyQualifiedName": "sales"},
            },
        )
        cand_plain = _search_row("cand-plain", 0.1, payload={})
        session = self._session(
            _scalars_result(first=user),
            _scalars_result(all_=[event]),
            _scalars_result(all_=[browsed]),
            _scalars_result(all_=["e-a"]),
            _mappings_result([cand_tag, cand_plain]),
        )
        out = await semantic_search_service.recommendations(session, "u1")
        ids = [item["id"] for item in out["data"]]
        # 加权排序：tag+domain 命中 (0.85+0.2) 反超纯相似 (0.9)
        assert ids == ["cand-tag", "cand-plain"]
        assert out["total"] == 2
        # 排除已浏览在 SQL 层（NOT IN），mock execute 观察不到——断言编译语句
        from sqlalchemy.dialects import postgresql

        neighborhood_sql = session.execute.await_args_list[4].args[0]
        compiled = str(neighborhood_sql.compile(dialect=postgresql.dialect()))
        assert "NOT IN" in compiled.upper()

    async def test_history_without_vectors_falls_back_hot(self, monkeypatch):
        from datetime import datetime, timezone

        _install_specs(monkeypatch)
        user = SimpleNamespace(id="u1")
        event = SimpleNamespace(
            entity_type="databaseService",
            entity_fqn="svc-a",
            event_ts=datetime.now(timezone.utc),
        )
        browsed = SimpleNamespace(id="e-a", payload={})
        session = self._session(
            _scalars_result(first=user),
            _scalars_result(all_=[event]),
            _scalars_result(all_=[browsed]),
            _scalars_result(all_=[]),  # seed ids 空：无向量
            _scalars_result(first=None),  # 热门聚合也无：空
        )
        out = await semantic_search_service.recommendations(session, "u1")
        assert out == {"data": [], "total": 0}


@pytest.mark.unit
class TestTermSuggestionsEngine:
    """C14 D1 资产术语建议：排序/排除已绑/双侧向量降级/404"""

    def _entity(self, payload=None):
        return SimpleNamespace(id="e1", payload=payload if payload is not None else {})

    def _term_row(self, id_, distance, payload=None):
        return _search_row(id_, distance, payload=payload, entity_type="glossaryTerm")

    async def test_unknown_type_404(self):
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.term_suggestions(
                AsyncMock(), "noSuchType", "e1"
            )
        assert exc.value.status_code == 404

    async def test_missing_entity_404(self):
        """实体不存在/跨租户不可见同形：get_by_id None → 404"""
        session = AsyncMock()
        session.execute = AsyncMock(return_value=_scalars_result(first=None))
        with pytest.raises(HTTPException) as exc:
            await semantic_search_service.term_suggestions(
                session, "databaseService", "e1"
            )
        assert exc.value.status_code == 404

    async def test_entity_vector_missing_degrades(self):
        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[_scalars_result(first=self._entity()), _scalars_result(first=None)]
        )
        out = await semantic_search_service.term_suggestions(
            session, "databaseService", "e1"
        )
        assert out == {"data": [], "total": 0, "vectorReady": False}
        assert session.execute.await_count == 2

    async def test_boost_flips_order_and_excludes_bound(self, monkeypatch):
        """共现加分可反超更近邻；已绑术语 FQN 经 exclude_fqns 下推 SQL 排除"""
        captured = {}

        def _fake_query(spec, seed_ids, *, exclude_ids, seed_entity_type=None, exclude_fqns=None):
            captured.update(
                spec=spec,
                seed_ids=seed_ids,
                exclude_ids=exclude_ids,
                seed_entity_type=seed_entity_type,
                exclude_fqns=exclude_fqns,
            )
            return MagicMock(name="query")

        monkeypatch.setattr(semantic_search_service, "_multi_seed_query", _fake_query)
        entity = self._entity(
            {
                "tags": [
                    {"tagFQN": "gls.Bound"},
                    {"tagFQN": "PII.Sensitive"},
                ],
                "domain": {"fullyQualifiedName": "Sales"},
            }
        )
        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(first=entity),
                _scalars_result(first=SimpleNamespace(embedding=[0.1] * 4)),
                _mappings_result(
                    [
                        self._term_row("t-near", 0.2),  # 纯语义 0.8
                        self._term_row(  # 0.65 + 0.1×2 = 0.85 反超
                            "t-boost",
                            0.35,
                            payload={
                                "tags": [{"tagFQN": "PII.Sensitive"}],
                                "domain": {"fullyQualifiedName": "Sales"},
                            },
                        ),
                    ]
                ),
            ]
        )
        out = await semantic_search_service.term_suggestions(
            session, "databaseService", "e1"
        )
        assert out["vectorReady"] is True
        assert [item["id"] for item in out["data"]] == ["t-boost", "t-near"]
        assert out["data"][0]["score"] == pytest.approx(0.85)
        assert out["data"][0]["reasons"] == ["语义相似", "共享标签 ×1", "同域"]
        assert out["data"][1]["reasons"] == ["语义相似"]
        # seed 即实体自身、候选域 glossaryTerm、已绑 FQN 全量下推
        from ontology.entities import GLOSSARY_TERM_SPEC

        assert captured["spec"] is GLOSSARY_TERM_SPEC
        assert captured["seed_ids"] == ["e1"]
        assert captured["seed_entity_type"] == "databaseService"
        assert captured["exclude_fqns"] == {"gls.Bound", "PII.Sensitive"}

    async def test_limit_applies(self, monkeypatch):
        monkeypatch.setattr(
            semantic_search_service,
            "_multi_seed_query",
            lambda *args, **kwargs: MagicMock(name="query"),
        )
        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(first=self._entity()),
                _scalars_result(first=SimpleNamespace(embedding=[0.1] * 4)),
                _mappings_result(
                    [
                        self._term_row(f"t{i}", 0.1 * (i + 1))
                        for i in range(3)
                    ]
                ),
            ]
        )
        out = await semantic_search_service.term_suggestions(
            session, "databaseService", "e1", limit=2
        )
        assert [item["id"] for item in out["data"]] == ["t0", "t1"]
        assert out["total"] == 3

    async def test_term_side_vectors_missing_degrades(self, monkeypatch):
        """零候选且术语域无任何向量 → vectorReady=false"""
        monkeypatch.setattr(
            semantic_search_service,
            "_multi_seed_query",
            lambda *args, **kwargs: MagicMock(name="query"),
        )
        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(first=self._entity()),
                _scalars_result(first=SimpleNamespace(embedding=[0.1] * 4)),
                _mappings_result([]),
                _scalars_result(first=None),  # EXISTS 探测：术语域无向量
            ]
        )
        out = await semantic_search_service.term_suggestions(
            session, "databaseService", "e1"
        )
        assert out == {"data": [], "total": 0, "vectorReady": False}

    async def test_zero_candidates_with_term_vectors_ready(self, monkeypatch):
        """零候选但术语域有向量 → vectorReady=true 空列表"""
        monkeypatch.setattr(
            semantic_search_service,
            "_multi_seed_query",
            lambda *args, **kwargs: MagicMock(name="query"),
        )
        session = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(first=self._entity()),
                _scalars_result(first=SimpleNamespace(embedding=[0.1] * 4)),
                _mappings_result([]),
                _scalars_result(first="some-term-id"),
            ]
        )
        out = await semantic_search_service.term_suggestions(
            session, "databaseService", "e1"
        )
        assert out == {"data": [], "total": 0, "vectorReady": True}
