"""内置本体包结构自洽单元测试（C14 任务 3.1；trunk 六包全量迁移参数化——
hr-open 2026-11-01 对齐平台 hr 模块重写后并入同一纪律，2026-11-04 六域
中文重排后为唯一带 typed 关系/挂表/打标声明键的包）

parent 引用存在 / relationType ⊆ 种子 5 类 / 无环 / 关系对端存在 /
relations 无自环 / 名称唯一。
"""

import pytest

from ontology.glossary_pack_registry import (
    BUILTIN_PACKS,
    EPCIS_PACK,
    FHIR_PACK,
    FIBO_PACK,
    GS1_PACK,
    HR_OPEN_PACK,
    ISA95_PACK,
    pack_summary,
)
from ontology.models.glossary import SYSTEM_RELATION_TYPE_CODES


def _names(pack: dict) -> set[str]:
    return {term["name"] for term in pack["terms"]}


# trunk 迁移六包（hr-open 2026-11-04 六域中文重排后 typed 关系/挂表/打标键单列例外，
# 其余五包保持形态忠实 OM trunk starter——broader 层级边走 parent、无 typed 关系）：
TRUNK_PACKS = [HR_OPEN_PACK, FIBO_PACK, FHIR_PACK, GS1_PACK, EPCIS_PACK, ISA95_PACK]

# (pack, 期望术语数, 期望层级边数[parent 非空计数]，FQN 层级抽查样本)
TRUNK_PACK_EXPECTATIONS = [
    (HR_OPEN_PACK, 24, 23, "hr-open.HR.Workforce.Employee"),
    (FIBO_PACK, 8, 6, "fibo.FinancialConcept.FinancialInstrument"),
    (FHIR_PACK, 12, 9, "fhir.Resource.DomainResource"),
    (GS1_PACK, 8, 4, "gs1.Organization.Brand"),
    (EPCIS_PACK, 10, 8, "epcis.Event.ObjectEvent"),
    (ISA95_PACK, 9, 7, "isa-95.Enterprise.Site.Area.WorkCenter.WorkUnit"),
]


@pytest.mark.unit
@pytest.mark.parametrize("pack", TRUNK_PACKS, ids=lambda p: p["name"])
class TestTrunkMigratedPackConsistency:
    def test_pack_registered(self, pack):
        assert pack["name"] in BUILTIN_PACKS
        assert BUILTIN_PACKS[pack["name"]] is pack

    def test_pack_scale_within_starter_band(self, pack):
        """starter 子集纪律：8 ≤ 术语数 ≤ 20（指南 §4.1）；hr-open 平台对齐包
        2026-11-04 六域重排后 23 术语，单独上限 30"""
        if pack is HR_OPEN_PACK:
            assert 8 <= len(pack["terms"]) <= 30
        else:
            assert 8 <= len(pack["terms"]) <= 20

    def test_term_names_unique(self, pack):
        names = [term["name"] for term in pack["terms"]]
        assert len(names) == len(set(names))

    def test_parents_resolve_within_pack(self, pack):
        names = _names(pack)
        for term in pack["terms"]:
            parent = term.get("parent")
            if parent is not None:
                assert parent in names, f"parent 引用包外术语: {term['name']} -> {parent}"

    def test_no_parent_cycles_or_self_reference(self, pack):
        by_name = {term["name"]: term for term in pack["terms"]}
        for name, term in by_name.items():
            assert term.get("parent") != name, f"parent 自指向: {name}"
            seen: set[str] = set()
            cursor = term.get("parent")
            while cursor is not None:
                assert cursor not in seen, f"parent 链成环: {name}"
                seen.add(cursor)
                cursor = by_name.get(cursor, {}).get("parent")

    def test_parents_declared_before_children(self, pack):
        """创建顺序依赖：父项须先于子项出现（install 单遍创建前提）"""
        seen: set[str] = set()
        for term in pack["terms"]:
            parent = term.get("parent")
            if parent is not None:
                assert parent in seen, f"父项 {parent} 须先于 {term['name']} 声明"
            seen.add(term["name"])

    def test_relation_types_within_seed_set(self, pack):
        for term in pack["terms"]:
            for relation in term.get("relations") or []:
                assert relation["relationType"] in SYSTEM_RELATION_TYPE_CODES, (
                    f"{term['name']} 引用种子外关系类型: {relation['relationType']}"
                )

    def test_relation_targets_resolve_and_not_self(self, pack):
        names = _names(pack)
        for term in pack["terms"]:
            for relation in term.get("relations") or []:
                assert relation["to"] in names, (
                    f"{term['name']} 关系对端不存在: {relation['to']}"
                )
                assert relation["to"] != term["name"], "关系禁止自指向"

    def test_pack_has_hierarchy(self, pack):
        """trunk starter 形态：层级边（broader→parent）非空、无 typed 关系；
        hr-open 2026-11-04 六域重排例外——族内 parent 关系转 relatedTo typed 边"""
        parents = [t for t in pack["terms"] if t.get("parent")]
        relations = [
            r for t in pack["terms"] for r in (t.get("relations") or [])
        ]
        assert parents, "包内须有层级术语"
        if pack is HR_OPEN_PACK:
            assert relations, "hr-open 须保留族内 relatedTo 边"
            assert {r["relationType"] for r in relations} == {"relatedTo"}
        else:
            assert relations == [], "trunk 迁移包无 typed 关系（broader 全走 parent）"

    def test_term_descriptions_present(self, pack):
        """指南 §3：trunk starter 无描述注释，迁移须补写 description"""
        for term in pack["terms"]:
            assert term.get("description"), f"{term['name']} 缺 description"

    def test_summary_shape(self, pack):
        summary = pack_summary(pack)
        assert summary["name"] == pack["name"]
        assert summary["termCount"] == len(pack["terms"])
        assert summary["relationCount"] == (4 if pack is HR_OPEN_PACK else 0)


@pytest.mark.unit
class TestHrOpenPackPlatformContract:
    """hr-open 平台对齐包特有契约（2026-11-04 定稿：根域层级树 + name 英文/displayName 中文）"""

    def test_english_names_with_chinese_display_names(self):
        for term in HR_OPEN_PACK["terms"]:
            assert term["name"] != term["displayName"] or term["name"] == "HR", (
                f"{term['name']} 应为英文 name + 中文 displayName"
            )
            assert term["name"].isascii(), f"{term['name']} name 须为英文"
            assert term["synonyms"] == [], f"{term['name']} synonyms 须为空数组"

    def test_root_and_domain_tree(self):
        """根 HR 单根 + 6 域根挂其下（name 与 provision 子域 name 一致）+ displayName 中文"""
        by_name = {t["name"]: t for t in HR_OPEN_PACK["terms"]}
        root = by_name["HR"]
        assert root["parent"] is None
        assert root["displayName"] == "HR 人力资源域"
        domain_roots = {
            name: term
            for name, term in by_name.items()
            if (term.get("parent")) == "HR"
        }
        assert set(domain_roots) == {
            "Workforce", "Recruiting", "Compensation",
            "Performance", "Attendance", "Approval",
        }
        assert domain_roots["Workforce"]["displayName"] == "员工与组织"
        assert domain_roots["Recruiting"]["displayName"] == "招聘"
        assert domain_roots["Compensation"]["displayName"] == "薪酬"
        assert domain_roots["Performance"]["displayName"] == "绩效"
        assert domain_roots["Attendance"]["displayName"] == "考勤"
        assert domain_roots["Approval"]["displayName"] == "审批"

    def test_classification_key_declared(self):
        assert HR_OPEN_PACK["classification"] == "HR人力资源类"

    def test_table_links_cover_expected_assets(self):
        """概念术语挂载键覆盖 20 张表（3 个术语各挂 2 表， payroll/leave/approval 双表）"""
        linked = {
            table_fqn
            for term in HR_OPEN_PACK["terms"]
            for table_fqn in term.get("tables") or []
        }
        assert len(linked) == 20
        assert all(fqn.startswith("hr-pg.ai_platform.hr.") for fqn in linked)

    def test_family_relatedto_edges(self):
        """族内 relatedTo 边：EmployeeChange↔Employee、JobRequisition↔Position、Interview/Offer↔Candidate"""
        edges = {
            (t["name"], r["to"])
            for t in HR_OPEN_PACK["terms"]
            for r in (t.get("relations") or [])
        }
        assert edges == {
            ("EmployeeChange", "Employee"),
            ("JobRequisition", "Position"),
            ("Interview", "Candidate"),
            ("Offer", "Candidate"),
        }


@pytest.mark.unit
class TestTrunkPackCountsMatchManifest:
    """术语数/层级边数逐包钉死（其余五包为 2026-10-01 trunk manifest 口径；
    hr-open 自 2026-11-01 起为平台 hr 模块对齐口径、2026-11-04 六域中文重排，
    不再对应 trunk manifest）"""

    @pytest.mark.parametrize(
        "pack,term_count,parent_edges,fqn_sample",
        TRUNK_PACK_EXPECTATIONS,
        ids=[p["name"] for p, *_ in TRUNK_PACK_EXPECTATIONS],
    )
    def test_counts_and_fqn_chain(self, pack, term_count, parent_edges, fqn_sample):
        terms = pack["terms"]
        assert len(terms) == term_count
        assert sum(1 for t in terms if t.get("parent")) == parent_edges

        # FQN 层级抽查样本可由 parent 链逐级回溯还原（包名 + 祖先链 + 自身）
        by_name = {t["name"]: t for t in terms}
        leaf_name = fqn_sample.split(".")[-1]
        chain: list[str] = []
        cursor: str | None = leaf_name
        while cursor is not None:
            chain.append(cursor)
            cursor = by_name[cursor].get("parent")
        assert ".".join([pack["name"], *reversed(chain)]) == fqn_sample
