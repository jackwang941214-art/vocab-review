"""測試卡組管理與一筆記多卡片衍生服務。"""

from pathlib import Path

from src.db.connection import init_db
from src.services.deck_card_service import DeckCardService
from src.services.note_service import NoteService


def test_one_note_generates_multiple_cards_and_keeps_progress_on_note_rename(tmp_path: Path) -> None:
    db_file = tmp_path / "cards.db"
    init_db(db_file)
    note_svc = NoteService(db_file)
    deck_svc = DeckCardService(db_file)

    note_id = note_svc.create_note(
        word="勉強",
        markdown_body="例句",
        attributes={"meaning": "學習", "reading": "べんきょう"},
    )
    deck_id = deck_svc.create_deck("日文課", "第 3 課")

    card_a = deck_svc.create_card(note_id, deck_id, prompt_field="word", answer_field="meaning", match_mode="self_check")
    card_b = deck_svc.create_card(note_id, deck_id, prompt_field="word", answer_field="reading", match_mode="strict")

    assert card_a != card_b
    assert len(deck_svc.list_cards_by_note(note_id)) == 2

    note_svc.update_note(note_id, word="勉強（名・サ変）", markdown_body="更新後的筆記", attributes={"meaning": "學習", "reading": "べんきょう"})
    cards_after = deck_svc.list_cards_by_deck(deck_id)
    assert len(cards_after) == 2


def test_deck_summaries_card_views_rename_and_reset(tmp_path: Path) -> None:
    from datetime import datetime, timedelta, timezone
    from src.services.review_service import ReviewService

    db_file = tmp_path / "views.db"
    init_db(db_file)
    note_svc = NoteService(db_file)
    deck_svc = DeckCardService(db_file)
    review_svc = ReviewService(db_file)

    note_id = note_svc.create_note("apple", attributes={"meaning": "蘋果"})
    deck_id = deck_svc.create_deck("英文")
    card_id = deck_svc.create_card(note_id, deck_id, "word", "meaning", "loose")

    now = datetime.now(timezone.utc) + timedelta(minutes=1)
    summaries = deck_svc.list_deck_summaries(now=now)
    assert len(summaries) == 1
    assert summaries[0].total_cards == 1
    assert summaries[0].due_cards == 1

    views = deck_svc.list_card_views(deck_id=deck_id, now=now)
    assert len(views) == 1
    assert views[0].status_label == "新卡"
    assert views[0].review_count == 0
    assert views[0].is_due is True

    # 複習一次 (Easy -> 複習中/學習中，且不再立即到期)
    review_svc.submit_review(card_id, rating_value=4, user_answer="蘋果", is_correct=True, now=now)
    after_view = deck_svc.get_card_view(card_id, now=now)
    assert after_view is not None
    assert after_view.status_label in ("學習中", "複習中")
    assert after_view.review_count == 1
    assert after_view.is_due is False
    assert after_view.stability is not None
    assert after_view.difficulty is not None

    # 重置排程應回到新卡且立即到期
    assert deck_svc.reset_card_schedule(card_id) is True
    reset_view = deck_svc.get_card_view(card_id, now=datetime.now(timezone.utc) + timedelta(seconds=5))
    assert reset_view is not None
    assert reset_view.status_label == "新卡"
    assert reset_view.stability is None
    assert reset_view.is_due is True

    # 重新命名卡組
    assert deck_svc.rename_deck(deck_id, "TOEFL 核心") is True
    renamed = deck_svc.list_decks()[0]
    assert renamed["name"] == "TOEFL 核心"
