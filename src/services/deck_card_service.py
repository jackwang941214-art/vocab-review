"""卡組管理與卡片生成服務。"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fsrs import Card, State

from src.db.connection import DEFAULT_DB_PATH
from src.db.repositories import (
    CardRepository,
    DeckRepository,
    NoteRepository,
    ReviewLogRepository,
)
from src.services.answer_matcher import VALID_MATCH_MODES

VALID_CARD_FIELDS = {"word", "meaning", "reading", "source", "example"}

STATE_LABELS = {
    State.Learning.value: "學習中",
    State.Review.value: "複習中",
    State.Relearning.value: "重學中",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_fsrs_status(fsrs_state_json: str) -> tuple[str, float | None, float | None, str | None]:
    """將 FSRS Card JSON 解析為 (中文狀態, stability, difficulty, last_review)。"""
    try:
        data = json.loads(fsrs_state_json)
    except (json.JSONDecodeError, TypeError):
        return ("新卡", None, None, None)

    last_review = data.get("last_review")
    stability = data.get("stability")
    difficulty = data.get("difficulty")
    state_val = data.get("state")

    if not last_review:
        return ("新卡", stability, difficulty, None)
    label = STATE_LABELS.get(state_val, "學習中")
    return (label, stability, difficulty, str(last_review))


@dataclass(frozen=True)
class DeckSummary:
    """卡組摘要資訊（含總卡片數與目前到期數）。"""

    id: int
    name: str
    description: str
    created_at: str
    total_cards: int
    due_cards: int


@dataclass(frozen=True)
class CardStatusView:
    """卡片狀態檢視（含所屬筆記、卡組、熟練度等級與 FSRS 指標）。"""

    card_id: int
    note_id: int
    word: str
    deck_id: int
    deck_name: str
    prompt_field: str
    answer_field: str
    match_mode: str
    status_label: str
    due_at: str
    is_due: bool
    review_count: int
    stability: float | None
    difficulty: float | None
    last_review: str | None


class DeckCardService:
    """管理卡組與從單字筆記衍生的複習卡片。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.deck_repo = DeckRepository(db_path)
        self.card_repo = CardRepository(db_path)
        self.note_repo = NoteRepository(db_path)
        self.log_repo = ReviewLogRepository(db_path)

    def create_deck(self, name: str, description: str = "") -> int:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("卡組名稱不可為空")
        return self.deck_repo.create_deck(clean_name, description.strip(), _utc_now_iso())

    def get_or_create_deck(self, name: str, description: str = "") -> int:
        existing = self.deck_repo.get_deck_by_name(name.strip())
        if existing:
            return int(existing["id"])
        return self.create_deck(name, description)

    def list_decks(self) -> list[dict[str, Any]]:
        return self.deck_repo.list_decks()

    def rename_deck(self, deck_id: int, new_name: str) -> bool:
        clean_name = new_name.strip()
        if not clean_name:
            raise ValueError("卡組名稱不可為空")
        return self.deck_repo.rename_deck(deck_id, clean_name)

    def delete_deck(self, deck_id: int) -> bool:
        return self.deck_repo.delete_deck(deck_id)

    def list_deck_summaries(self, now: datetime | None = None) -> list[DeckSummary]:
        current = now or datetime.now(timezone.utc)
        now_iso = current.isoformat()
        decks = self.deck_repo.list_decks()
        all_cards = self.card_repo.list_all_cards()

        total_map: dict[int, int] = {}
        due_map: dict[int, int] = {}
        for c in all_cards:
            did = int(c["deck_id"])
            total_map[did] = total_map.get(did, 0) + 1
            if c["due_at"] <= now_iso:
                due_map[did] = due_map.get(did, 0) + 1

        return [
            DeckSummary(
                id=int(d["id"]),
                name=str(d["name"]),
                description=str(d["description"]),
                created_at=str(d["created_at"]),
                total_cards=total_map.get(int(d["id"]), 0),
                due_cards=due_map.get(int(d["id"]), 0),
            )
            for d in decks
        ]

    def create_card(
        self,
        note_id: int,
        deck_id: int,
        prompt_field: str = "word",
        answer_field: str = "meaning",
        match_mode: str = "loose",
    ) -> int:
        if prompt_field not in VALID_CARD_FIELDS or answer_field not in VALID_CARD_FIELDS:
            raise ValueError(f"卡片欄位必須屬於 {VALID_CARD_FIELDS}")
        if match_mode not in VALID_MATCH_MODES:
            raise ValueError(f"比對模式必須屬於 {VALID_MATCH_MODES}")
        if not self.note_repo.get_note_by_id(note_id):
            raise ValueError(f"找不到筆記 ID={note_id}")
        if not self.deck_repo.get_deck_by_id(deck_id):
            raise ValueError(f"找不到卡組 ID={deck_id}")

        fsrs_card = Card()
        now_iso = _utc_now_iso()
        due_iso = fsrs_card.due.isoformat()
        return self.card_repo.create_card(
            note_id=note_id,
            deck_id=deck_id,
            prompt_field=prompt_field,
            answer_field=answer_field,
            match_mode=match_mode,
            fsrs_state_json=json.dumps(fsrs_card.to_dict()),
            due_at=due_iso,
            created_at=now_iso,
        )

    def reset_card_schedule(self, card_id: int) -> bool:
        """將卡片的 FSRS 記憶狀態與到期時間重置為新卡。"""
        if not self.card_repo.get_card_by_id(card_id):
            return False
        fresh_card = Card()
        return self.card_repo.update_card_schedule(
            card_id=card_id,
            fsrs_state_json=json.dumps(fresh_card.to_dict()),
            due_at=fresh_card.due.isoformat(),
        )

    def _to_card_status_view(
        self,
        row: dict[str, Any],
        notes_map: dict[int, str],
        decks_map: dict[int, str],
        review_counts: dict[int, int],
        now_iso: str,
    ) -> CardStatusView:
        cid = int(row["id"])
        nid = int(row["note_id"])
        did = int(row["deck_id"])
        status_label, stability, difficulty, last_review = _parse_fsrs_status(row["fsrs_state_json"])
        return CardStatusView(
            card_id=cid,
            note_id=nid,
            word=notes_map.get(nid, f"#{nid}"),
            deck_id=did,
            deck_name=decks_map.get(did, f"#{did}"),
            prompt_field=str(row["prompt_field"]),
            answer_field=str(row["answer_field"]),
            match_mode=str(row["match_mode"]),
            status_label=status_label,
            due_at=str(row["due_at"]),
            is_due=(str(row["due_at"]) <= now_iso),
            review_count=review_counts.get(cid, 0),
            stability=stability,
            difficulty=difficulty,
            last_review=last_review,
        )

    def list_card_views(
        self,
        deck_id: int | None = None,
        note_id: int | None = None,
        now: datetime | None = None,
    ) -> list[CardStatusView]:
        current = now or datetime.now(timezone.utc)
        now_iso = current.isoformat()

        if note_id is not None:
            rows = self.card_repo.list_cards_by_note(note_id)
        elif deck_id is not None:
            rows = self.card_repo.list_cards_by_deck(deck_id)
        else:
            rows = self.card_repo.list_all_cards()

        notes_map = {int(n["id"]): str(n["word"]) for n in self.note_repo.find_notes("")}
        decks_map = {int(d["id"]): str(d["name"]) for d in self.deck_repo.list_decks()}
        review_counts = self.log_repo.count_logs_by_card_map()

        return [
            self._to_card_status_view(row, notes_map, decks_map, review_counts, now_iso)
            for row in rows
        ]

    def get_card_view(self, card_id: int, now: datetime | None = None) -> CardStatusView | None:
        row = self.card_repo.get_card_by_id(card_id)
        if not row:
            return None
        current = now or datetime.now(timezone.utc)
        notes_map = {int(n["id"]): str(n["word"]) for n in self.note_repo.find_notes("")}
        decks_map = {int(d["id"]): str(d["name"]) for d in self.deck_repo.list_decks()}
        review_counts = self.log_repo.count_logs_by_card_map()
        return self._to_card_status_view(row, notes_map, decks_map, review_counts, current.isoformat())

    def list_cards_by_note(self, note_id: int) -> list[dict[str, Any]]:
        return self.card_repo.list_cards_by_note(note_id)

    def list_cards_by_deck(self, deck_id: int) -> list[dict[str, Any]]:
        return self.card_repo.list_cards_by_deck(deck_id)

    def delete_card(self, card_id: int) -> bool:
        return self.card_repo.delete_card(card_id)
