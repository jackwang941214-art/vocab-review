"""學習統計總覽服務。"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from src.db.connection import DEFAULT_DB_PATH
from src.db.repositories import (
    CardRepository,
    DeckRepository,
    NoteRepository,
    ReviewLogRepository,
)
from src.services.deck_card_service import _parse_fsrs_status

STATUS_KEYS = ("新卡", "學習中", "複習中", "重學中")


@dataclass(frozen=True)
class DailyReviewStat:
    """單日複習統計。"""

    date_str: str
    total_reviews: int
    correct_count: int
    accuracy: float | None


@dataclass(frozen=True)
class SystemStats:
    """系統整體學習統計摘要。"""

    total_notes: int
    total_decks: int
    total_cards: int
    due_today: int
    reviewed_today: int
    status_counts: dict[str, int]
    recent_7_days: list[DailyReviewStat]


class StatsService:
    """彙整筆記、卡組、卡片狀態分布與近 7 天複習表現。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.note_repo = NoteRepository(db_path)
        self.deck_repo = DeckRepository(db_path)
        self.card_repo = CardRepository(db_path)
        self.log_repo = ReviewLogRepository(db_path)

    def get_stats(self, now: datetime | None = None) -> SystemStats:
        current = now or datetime.now(timezone.utc)
        now_iso = current.isoformat()
        local_tz = current.astimezone().tzinfo
        today_date = current.astimezone(local_tz).date()

        notes = self.note_repo.find_notes("")
        decks = self.deck_repo.list_decks()
        cards = self.card_repo.list_all_cards()
        logs = self.log_repo.list_all_logs()

        status_counts: dict[str, int] = {k: 0 for k in STATUS_KEYS}
        due_today = 0
        for card in cards:
            if str(card["due_at"]) <= now_iso:
                due_today += 1
            status_label, _, _, _ = _parse_fsrs_status(card["fsrs_state_json"])
            status_counts[status_label] = status_counts.get(status_label, 0) + 1

        # 依本地日期分組統計近 7 天複習紀錄
        day_totals: dict[date, int] = {}
        day_graded: dict[date, int] = {}
        day_correct: dict[date, int] = {}

        for log in logs:
            try:
                dt = datetime.fromisoformat(str(log["reviewed_at"]))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                d = dt.astimezone(local_tz).date()
            except ValueError:
                continue
            day_totals[d] = day_totals.get(d, 0) + 1
            if log["is_correct"] is not None:
                day_graded[d] = day_graded.get(d, 0) + 1
                if int(log["is_correct"]) == 1:
                    day_correct[d] = day_correct.get(d, 0) + 1

        recent_7_days: list[DailyReviewStat] = []
        for offset in range(6, -1, -1):
            d = today_date - timedelta(days=offset)
            total = day_totals.get(d, 0)
            graded = day_graded.get(d, 0)
            correct = day_correct.get(d, 0)
            accuracy = (correct / graded) if graded > 0 else None
            recent_7_days.append(
                DailyReviewStat(
                    date_str=d.isoformat(),
                    total_reviews=total,
                    correct_count=correct,
                    accuracy=accuracy,
                )
            )

        return SystemStats(
            total_notes=len(notes),
            total_decks=len(decks),
            total_cards=len(cards),
            due_today=due_today,
            reviewed_today=day_totals.get(today_date, 0),
            status_counts=status_counts,
            recent_7_days=recent_7_days,
        )
