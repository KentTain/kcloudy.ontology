"""拼音物化与查询变体单元测试（C7 任务 2.1/2.5，design D3）"""

import pytest

from ontology.common.pinyin_utils import (
    build_pinyin,
    pinyin_query_variants,
    segment_pinyin,
)


@pytest.mark.unit
class TestBuildPinyin:
    def test_chinese_name_full_and_abbr(self):
        result = build_pinyin("销售用户表", "sales user table")
        assert result["full"] == "xiao shou yong hu biao sales user table"
        assert result["abbr"] == "x s y h b s u t"

    def test_latin_word_kept_whole(self):
        result = build_pinyin("columnValuesToBeNotNull")
        # 拉丁词整体视为一个音节（jieba 原生按词索引）
        assert result["full"] == "columnvaluestobenotnull"
        assert result["abbr"] == "c"

    def test_empty_input_returns_none(self):
        assert build_pinyin() is None
        assert build_pinyin(None, "  ") is None

    def test_internal_failure_returns_none(self, monkeypatch):
        import framework.entity.pinyin_utils as pinyin_utils

        monkeypatch.setattr(
            pinyin_utils, "_split_tokens", lambda text: (_ for _ in ()).throw(RuntimeError)
        )
        assert build_pinyin("销售") is None


@pytest.mark.unit
class TestSegmentPinyin:
    def test_greedy_longest_left(self):
        assert segment_pinyin("yonghu") == ["yong", "hu"]
        assert segment_pinyin("xiaoshou") == ["xiao", "shou"]

    def test_non_pinyin_latin_returns_none(self):
        assert segment_pinyin("user") is None  # ser 非合法音节
        assert segment_pinyin("cv2") is None  # 非纯字母

    def test_uppercase_normalized(self):
        assert segment_pinyin("YongHu") == ["yong", "hu"]


@pytest.mark.unit
class TestPinyinQueryVariants:
    def test_chinese_query_full_and_abbr(self):
        assert pinyin_query_variants("用户") == ["yong hu", "y h"]

    def test_chinese_single_char_keeps_abbr_variant(self):
        assert pinyin_query_variants("好") == ["hao", "h"]  # 单字符缩写仍可命中 abbr 串

    def test_latin_segmentable(self):
        assert pinyin_query_variants("yonghu") == ["yong hu"]

    def test_latin_fallback_single_chars(self):
        assert pinyin_query_variants("yhz") == ["y h z"]
        assert pinyin_query_variants("sy") == ["s y"]

    def test_mixed_and_overlong_degrade_to_empty(self):
        assert pinyin_query_variants("") == []
        assert pinyin_query_variants("x" * 30) == []
        assert pinyin_query_variants("yonghu2") == []  # 切分失败且非纯字母
