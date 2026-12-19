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


def test_cli_review_asks_again_until_rating_is_valid(tmp_path: Path, monkeypatch, capsys) -> None:
    db_file = tmp_path / "cli_rating.db"
    _make_card(db_file)
    assert run_cli(["card", "add", "--note-id", "1", "--deck-id", "1"], db_path=db_file) == 0

    # 第一張卡片連續輸入無效評分後，仍要能評分並繼續複習第二張
    inputs = iter(["學習", "abc", "", "0", "5", "3", "學習", "4"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    assert run_cli(["review"], db_path=db_file) == 0

    assert capsys.readouterr().out.count("評分無效") == 4
    log_repo = ReviewLogRepository(db_file)
    assert [log["rating"] for log in log_repo.list_logs_by_card(1)] == [3]
    assert [log["rating"] for log in log_repo.list_logs_by_card(2)] == [4]


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["note", "add", "  "], "單字標題不可為空"),
        (["deck", "create", "  "], "卡組名稱不可為空"),
        (["card", "add", "--note-id", "99", "--deck-id", "1"], "找不到筆記 ID=99"),
        (["card", "add", "--note-id", "1", "--deck-id", "99"], "找不到卡組 ID=99"),
        (["card", "add", "--note-id", "1", "--deck-id", "1", "--mode", "losse"], "比對模式必須屬於"),
        (["card", "add", "--note-id", "1", "--deck-id", "1", "--answer-field", "mean"], "卡片欄位必須屬於"),
    ],
)
def test_cli_value_error_prints_message_and_returns_nonzero(tmp_path: Path, capsys, argv, message) -> None:
    db_file = tmp_path / "cli_error.db"
    _make_card(db_file)
    capsys.readouterr()

    assert run_cli(argv, db_path=db_file) != 0
    captured = capsys.readouterr()
    assert captured.err.startswith("錯誤：")
    assert message in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_cli_csv_import_invalid_file_prints_message(tmp_path: Path, capsys) -> None:
    db_file = tmp_path / "cli_csv_error.db"
    no_word = tmp_path / "no_word.csv"
    no_word.write_text("meaning\n學習\n", encoding="utf-8")
    big5 = tmp_path / "big5.csv"
    big5.write_bytes("word,meaning\n學習,用功\n".encode("big5"))

    assert run_cli(["csv", "import", str(no_word)], db_path=db_file) != 0
    assert "CSV 缺少必要欄位" in capsys.readouterr().err
    assert run_cli(["csv", "import", str(big5)], db_path=db_file) != 0
    assert "編碼不是 UTF-8" in capsys.readouterr().err
