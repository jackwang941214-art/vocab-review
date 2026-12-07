"""測試答案正規化與嚴格/寬鬆比對邏輯。"""

from src.services.answer_matcher import compare_answer, normalize_text


def test_loose_match_handles_spaces_fullwidth_and_case() -> None:
    assert normalize_text("  Ａｐｐｌｅ  ", mode="loose") == "apple"
    res = compare_answer("  Ａｐｐｌｅ　", "apple", mode="loose")
    assert res.is_correct is True


def test_strict_match_preserves_case_and_fullwidth_differences() -> None:
    res_case = compare_answer("Apple", "apple", mode="strict")
    assert res_case.is_correct is False

    res_exact = compare_answer(" べんきょう ", "べんきょう", mode="strict")
    assert res_exact.is_correct is True
