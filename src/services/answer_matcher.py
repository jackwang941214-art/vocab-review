"""答案正規化與嚴格/寬鬆比對服務。"""

import re
import unicodedata
from dataclasses import dataclass

VALID_MATCH_MODES = {"strict", "loose", "self_check"}


@dataclass(frozen=True)
class MatchResult:
    """答案比對結果。"""

    is_correct: bool
    normalized_user: str
    normalized_expected: str


def normalize_text(text: str, *, mode: str = "loose") -> str:
    """依比對模式正規化文字（strict 僅去除前後空白；loose 額外做 NFKC 全半形與小寫轉換）。"""
    if mode == "strict":
        return unicodedata.normalize("NFC", text.strip())
    nfkc = unicodedata.normalize("NFKC", text)
    collapsed = re.sub(r"\s+", " ", nfkc).strip()
    return collapsed.casefold()


def compare_answer(user_answer: str, expected_answer: str, mode: str = "loose") -> MatchResult:
    """比對使用者輸入與預期答案。"""
    if mode not in VALID_MATCH_MODES:
        raise ValueError(f"不支援的比對模式: {mode}")
    norm_user = normalize_text(user_answer, mode=mode)
    norm_expected = normalize_text(expected_answer, mode=mode)
    return MatchResult(
        is_correct=(norm_user == norm_expected),
        normalized_user=norm_user,
        normalized_expected=norm_expected,
    )
