"""測試學習統計總覽服務。"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.db.connection import init_db
from src.services.deck_card_service import DeckCardService
from src.services.note_service import NoteService
from src.services.review_service import ReviewService
from src.services.stats_service import StatsService


def test_stats_service_aggregates_counts_statuses_and_7_day_history(tmp_path: Path) -> None:
    db_file = tmp_path / "stats.db"
    init_db(db_file)
    note_svc = NoteService(db_file)
    deck_svc = DeckCardService(db_file)
    review_svc = ReviewService(db_file)
    stats_svc = StatsService(db_file)

    n1 = note_svc.create_note("勉強", attributes={"meaning": "學習"})
    n2 = note_svc.create_note("図書館", attributes={"meaning": "圖書館"})
    d1 = deck_svc.create_deck("日文")
    c1 = deck_svc.create_card(n1, d1, "word", "meaning", "loose")
    c2 = deck_svc.create_card(n2, d1, "word", "meaning", "loose")

    now = datetime.now(timezone.utc) + timedelta(minutes=1)
    review_svc.submit_review(c1, rating_value=4, user_answer="學習", is_correct=True, now=now)

    stats = stats_svc.get_stats(now=now)
    assert stats.total_notes == 2
    assert stats.total_decks == 1
    assert stats.total_cards == 2
    assert stats.due_today == 1  # c2 尚未複習仍到期
    assert stats.reviewed_today == 1
    assert stats.status_counts["新卡"] == 1
    assert sum(stats.status_counts.values()) == 2
    assert len(stats.recent_7_days) == 7
    assert stats.recent_7_days[-1].total_reviews == 1
    assert stats.recent_7_days[-1].correct_count == 1
    assert stats.recent_7_days[-1].accuracy == 1.0
