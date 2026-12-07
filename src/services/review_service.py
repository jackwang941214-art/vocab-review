"""到期卡片挑選、作答比對與 Py-FSRS 排程服務。"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from fsrs import Card, Rating, Scheduler

from src.db.connection import DEFAULT_DB_PATH
from src.db.repositories import CardRepository, NoteRepository, ReviewLogRepository
from src.services.answer_matcher import MatchResult, compare_answer

RATING_MAP: dict[int, Rating] = {
    1: Rating.Again,
    2: Rating.Hard,
    3: Rating.Good,
    4: Rating.Easy,
}


@dataclass(frozen=True)
class DueCardView:
    """複習畫面所需的卡片檢視資料。"""

    card_id: int
    note_id: int
    deck_id: int
    word: str
    prompt_field: str
    prompt_text: str
    answer_field: str
    expected_answer: str
    match_mode: str
    due_at: str


class ReviewService:
    """整合 Py-FSRS 與資料庫的複習流程服務。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.card_repo = CardRepository(db_path)
        self.note_repo = NoteRepository(db_path)
        self.log_repo = ReviewLogRepository(db_path)
        self.scheduler = Scheduler()

    def _resolve_field(self, note: dict, attrs: dict[str, str], field: str) -> str:
        if field == "word":
            return str(note["word"])
        return attrs.get(field, "")

    def _build_card_view(self, row: dict) -> DueCardView | None:
        note = self.note_repo.get_note_by_id(row["note_id"])
        if not note:
            return None
        attrs = self.note_repo.get_attributes(row["note_id"])
        return DueCardView(
            card_id=row["id"],
            note_id=row["note_id"],
            deck_id=row["deck_id"],
            word=note["word"],
            prompt_field=row["prompt_field"],
            prompt_text=self._resolve_field(note, attrs, row["prompt_field"]),
            answer_field=row["answer_field"],
            expected_answer=self._resolve_field(note, attrs, row["answer_field"]),
            match_mode=row["match_mode"],
            due_at=row["due_at"],
        )

    def get_due_cards(
        self,
        deck_id: int | None = None,
        now: datetime | None = None,
    ) -> list[DueCardView]:
        current = now or datetime.now(timezone.utc)
        rows = self.card_repo.list_due_cards(current.isoformat(), deck_id=deck_id)
        views: list[DueCardView] = []
        for row in rows:
            view = self._build_card_view(row)
            if view:
                views.append(view)
        return views

    def get_all_cards_for_review(
        self,
        deck_id: int | None = None,
    ) -> list[DueCardView]:
        """取得所有卡片（含未到期）以供手動提前複習。"""
        rows = (
            self.card_repo.list_cards_by_deck(deck_id)
            if deck_id is not None
            else self.card_repo.list_all_cards()
        )
        views: list[DueCardView] = []
        for row in rows:
            view = self._build_card_view(row)
            if view:
                views.append(view)
        return views

    def get_card_for_review(self, card_id: int) -> DueCardView | None:
        """依卡片 ID 取得單張卡片檢視資料以供手動複習。"""
        row = self.card_repo.get_card_by_id(card_id)
        if not row:
            return None
        return self._build_card_view(row)

    def check_answer(self, card_id: int, user_answer: str) -> MatchResult:
        card_row = self.card_repo.get_card_by_id(card_id)
        if not card_row:
            raise ValueError(f"找不到卡片 ID={card_id}")
        note = self.note_repo.get_note_by_id(card_row["note_id"])
        if not note:
            raise ValueError(f"找不到對應筆記 ID={card_row['note_id']}")
        attrs = self.note_repo.get_attributes(card_row["note_id"])
        expected = self._resolve_field(note, attrs, card_row["answer_field"])
        mode = "loose" if card_row["match_mode"] == "self_check" else card_row["match_mode"]
        return compare_answer(user_answer, expected, mode=mode)

    def submit_review(
        self,
        card_id: int,
        rating_value: int,
        user_answer: str = "",
        is_correct: bool | None = None,
        now: datetime | None = None,
    ) -> str:
        if rating_value not in RATING_MAP:
            raise ValueError("評分必須為 1(忘記)、2(困難)、3(記得) 或 4(簡單)")
        card_row = self.card_repo.get_card_by_id(card_id)
        if not card_row:
            raise ValueError(f"找不到卡片 ID={card_id}")

        review_dt = now or datetime.now(timezone.utc)
        fsrs_card = Card.from_dict(json.loads(card_row["fsrs_state_json"]))
        updated_card, review_log = self.scheduler.review_card(
            card=fsrs_card,
            rating=RATING_MAP[rating_value],
            review_datetime=review_dt,
        )

        new_due_iso = updated_card.due.isoformat()
        self.card_repo.update_card_schedule(
            card_id=card_id,
            fsrs_state_json=json.dumps(updated_card.to_dict()),
            due_at=new_due_iso,
        )
        self.log_repo.add_log(
            card_id=card_id,
            rating=rating_value,
            user_answer=user_answer,
            is_correct=is_correct,
            fsrs_log_json=json.dumps(review_log.to_dict()),
            reviewed_at=review_dt.isoformat(),
        )
        return new_due_iso
