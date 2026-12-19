"""測試 CLI 指令與互動式複習流程。"""

from pathlib import Path

import pytest

from src.cli.app import run_cli
from src.db.repositories import ReviewLogRepository
from src.services.stats_service import StatsService


def _make_card(db_file: Path, mode: str = "loose") -> None:
    assert run_cli(["note", "add", "勉強", "--meaning", "學習"], db_path=db_file) == 0
    assert run_cli(["deck", "create", "日文"], db_path=db_file) == 0
    assert run_cli(["card", "add", "--note-id", "1", "--deck-id", "1", "--mode", mode], db_path=db_file) == 0


def test_cli_note_deck_card_and_review_flow(tmp_path: Path, monkeypatch, capsys) -> None:
    db_file = tmp_path / "cli.db"

    assert run_cli(["note", "add", "勉強", "--meaning", "學習", "--reading", "べんきょう"], db_path=db_file) == 0
    assert run_cli(["deck", "create", "日文"], db_path=db_file) == 0
    assert run_cli(["card", "add", "--note-id", "1", "--deck-id", "1", "--answer-field", "reading", "--mode", "strict"], db_path=db_file) == 0

    inputs = iter(["べんきょう", "3"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    assert run_cli(["review", "--deck-id", "1"], db_path=db_file) == 0

    out = capsys.readouterr().out
    assert "符合 ✓" in out


def test_cli_manual_review_non_due_card_with_card_id_and_all(tmp_path: Path, monkeypatch, capsys) -> None:
    db_file = tmp_path / "cli_early.db"

    assert run_cli(["note", "add", "勉強", "--meaning", "學習"], db_path=db_file) == 0
    assert run_cli(["deck", "create", "日文"], db_path=db_file) == 0
    assert run_cli(["card", "add", "--note-id", "1", "--deck-id", "1"], db_path=db_file) == 0

    # 先正常複習一次（選 4 簡單，推遲到期時間）
    inputs1 = iter(["學習", "4"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs1))
    assert run_cli(["review", "--deck-id", "1"], db_path=db_file) == 0

    # 再次直接 review 應該沒有到期卡片
    assert run_cli(["review", "--deck-id", "1"], db_path=db_file) == 0
    assert "目前沒有到期的卡片" in capsys.readouterr().out

    # 使用 --card-id 手動複習未到期卡片
    inputs2 = iter(["學習", "3"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs2))
    assert run_cli(["review", "--card-id", "1"], db_path=db_file) == 0
    assert "符合 ✓" in capsys.readouterr().out

    # 使用 --all 提前複習全部卡片
    inputs3 = iter(["學習", "3"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs3))
    assert run_cli(["review", "--deck-id", "1", "--all"], db_path=db_file) == 0
    assert "符合 ✓" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("mode", "answer", "expected"),
    [("loose", "學習", 1), ("loose", "錯誤答案", 0), ("strict", "學習", 1), ("self_check", "學習", None)],
)
def test_cli_review_records_is_correct(tmp_path: Path, monkeypatch, mode, answer, expected) -> None:
    db_file = tmp_path / "cli_correct.db"
    _make_card(db_file, mode)

    inputs = iter([answer, "3"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    assert run_cli(["review"], db_path=db_file) == 0

    logs = ReviewLogRepository(db_file).list_logs_by_card(1)
    assert [log["is_correct"] for log in logs] == [expected]
    assert StatsService(db_file).get_stats().recent_7_days[-1].correct_count == (expected or 0)
