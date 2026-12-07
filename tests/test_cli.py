"""測試 CLI 指令與互動式複習流程。"""

from pathlib import Path

from src.cli.app import run_cli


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
