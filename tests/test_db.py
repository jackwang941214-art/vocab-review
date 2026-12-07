"""測試 SQLite 資料庫連線與 Schema 初始化。"""

import sqlite3
from pathlib import Path

from src.db.connection import get_connection, init_db


def test_init_db_creates_all_tables(tmp_path: Path) -> None:
    db_file = tmp_path / "test_vocab.db"
    init_db(db_file)

    with get_connection(db_file) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        table_names = {row["name"] for row in rows}

    assert {"notes", "note_attributes", "decks", "cards", "review_logs"}.issubset(table_names)


def test_foreign_keys_are_enabled(tmp_path: Path) -> None:
    db_file = tmp_path / "test_fk.db"
    init_db(db_file)

    with get_connection(db_file) as conn:
        fk_status = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk_status == 1

        try:
            conn.execute(
                "INSERT INTO note_attributes (note_id, attr_key, attr_value) VALUES (?, ?, ?)",
                (999, "meaning", "不存在的筆記"),
            )
            assert False, "應觸發外鍵約束錯誤"
        except sqlite3.IntegrityError:
            pass


from src.db.repositories import CardRepository, DeckRepository, NoteRepository, ReviewLogRepository


def test_note_deck_card_repository_crud(tmp_path: Path) -> None:
    db_file = tmp_path / "repo.db"
    init_db(db_file)

    note_repo = NoteRepository(db_file)
    deck_repo = DeckRepository(db_file)
    card_repo = CardRepository(db_file)
    log_repo = ReviewLogRepository(db_file)

    note_id = note_repo.create_note("勉強", "毎日日本語を勉強します。", "2026-11-16T00:00:00+00:00")
    note_repo.upsert_attribute(note_id, "meaning", "學習、用功")
    note_repo.upsert_attribute(note_id, "reading", "べんきょう")

    note = note_repo.get_note_by_id(note_id)
    assert note is not None
    assert note["word"] == "勉強"
    assert note_repo.get_attributes(note_id) == {
        "meaning": "學習、用功",
        "reading": "べんきょう",
    }

    deck_id = deck_repo.create_deck("日文 N5", "基礎單字", "2026-11-16T00:00:00+00:00")
    card_id = card_repo.create_card(
        note_id=note_id,
        deck_id=deck_id,
        prompt_field="word",
        answer_field="meaning",
        match_mode="loose",
        fsrs_state_json='{"card_id": 1}',
        due_at="2026-11-16T00:00:00+00:00",
        created_at="2026-11-16T00:00:00+00:00",
    )

    due_cards = card_repo.list_due_cards(now_iso="2026-11-16T01:00:00+00:00", deck_id=deck_id)
    assert len(due_cards) == 1
    assert due_cards[0]["id"] == card_id

    log_repo.add_log(
        card_id=card_id,
        rating=3,
        user_answer="學習、用功",
        is_correct=True,
        fsrs_log_json='{"rating": 3}',
        reviewed_at="2026-11-16T00:05:00+00:00",
    )
    logs = log_repo.list_logs_by_card(card_id)
    assert len(logs) == 1
    assert logs[0]["rating"] == 3


def test_repository_extended_queries_and_rename_deck(tmp_path: Path) -> None:
    db_file = tmp_path / "repo_ext.db"
    init_db(db_file)

    note_repo = NoteRepository(db_file)
    deck_repo = DeckRepository(db_file)
    card_repo = CardRepository(db_file)
    log_repo = ReviewLogRepository(db_file)

    deck_id = deck_repo.create_deck("舊卡組", "", "2026-12-07T00:00:00+00:00")
    assert deck_repo.rename_deck(deck_id, "新卡組") is True
    deck = deck_repo.get_deck_by_id(deck_id)
    assert deck is not None and deck["name"] == "新卡組"

    note_id = note_repo.create_note("hello", "", "2026-12-07T00:00:00+00:00")
    card_id = card_repo.create_card(
        note_id=note_id,
        deck_id=deck_id,
        prompt_field="word",
        answer_field="meaning",
        match_mode="loose",
        fsrs_state_json="{}",
        due_at="2026-12-07T00:00:00+00:00",
        created_at="2026-12-07T00:00:00+00:00",
    )
    assert len(card_repo.list_all_cards()) == 1

    log_repo.add_log(card_id, 3, "你好", True, "{}", "2026-12-07T01:00:00+00:00")
    assert len(log_repo.list_all_logs()) == 1
    assert log_repo.count_logs_by_card_map() == {card_id: 1}
