"""測試到期卡片挑選與 Py-FSRS 排程更新服務。"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.db.connection import init_db
from src.services.deck_card_service import DeckCardService
from src.services.note_service import NoteService
from src.services.review_service import ReviewService


def test_review_flow_updates_fsrs_due_date_and_writes_log(tmp_path: Path) -> None:
    db_file = tmp_path / "review.db"
    init_db(db_file)
    note_svc = NoteService(db_file)
    deck_svc = DeckCardService(db_file)
    review_svc = ReviewService(db_file)

    note_id = note_svc.create_note(
        word="勉強",
        markdown_body="例句",
        attributes={"meaning": "學習", "reading": "べんきょう"},
    )
    deck_id = deck_svc.create_deck("日文")
    card_id = deck_svc.create_card(note_id, deck_id, prompt_field="word", answer_field="reading", match_mode="strict")

    now = datetime.now(timezone.utc) + timedelta(minutes=1)
    due = review_svc.get_due_cards(deck_id=deck_id, now=now)
    assert len(due) == 1
    assert due[0].prompt_text == "勉強"
    assert due[0].expected_answer == "べんきょう"

    match_res = review_svc.check_answer(card_id, "べんきょう")
    assert match_res.is_correct is True

    next_due_iso = review_svc.submit_review(
        card_id=card_id,
        rating_value=4,  # Easy
        user_answer="べんきょう",
        is_correct=match_res.is_correct,
        now=now,
    )
    assert datetime.fromisoformat(next_due_iso) > now
    assert len(review_svc.log_repo.list_logs_by_card(card_id)) == 1


def test_manual_review_includes_non_due_cards(tmp_path: Path) -> None:
    db_file = tmp_path / "early_review.db"
    init_db(db_file)
    note_svc = NoteService(db_file)
    deck_svc = DeckCardService(db_file)
    review_svc = ReviewService(db_file)

    note_id = note_svc.create_note("図書館", attributes={"meaning": "圖書館", "reading": "としょかん"})
    deck_id = deck_svc.create_deck("日文")
    card_id = deck_svc.create_card(note_id, deck_id, prompt_field="word", answer_field="meaning", match_mode="loose")

    t0 = datetime.now(timezone.utc) + timedelta(minutes=1)
    # 先複習一次讓卡片變成「未到期」
    review_svc.submit_review(card_id, rating_value=4, user_answer="圖書館", is_correct=True, now=t0)
    assert review_svc.get_due_cards(deck_id=deck_id, now=t0) == []

    # 手動取得全部卡片（含未到期）與單張卡片
    all_cards = review_svc.get_all_cards_for_review(deck_id=deck_id)
    assert len(all_cards) == 1
    assert all_cards[0].card_id == card_id

    single = review_svc.get_card_for_review(card_id)
    assert single is not None
    assert single.card_id == card_id

    # 提前複習仍可正常送出評分與寫入紀錄
    review_svc.submit_review(card_id, rating_value=3, user_answer="圖書館", is_correct=True, now=t0 + timedelta(minutes=5))
    assert len(review_svc.log_repo.list_logs_by_card(card_id)) == 2
