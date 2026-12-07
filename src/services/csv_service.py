"""CSV 批次匯入與匯出服務。"""

import csv
from dataclasses import dataclass
from pathlib import Path

from src.db.connection import DEFAULT_DB_PATH
from src.services.deck_card_service import DeckCardService
from src.services.note_service import NoteService

CSV_COLUMNS = ("word", "meaning", "reading", "source", "example", "markdown_body", "deck")


@dataclass(frozen=True)
class ImportReport:
    """CSV 匯入結果摘要。"""

    created_notes: int
    created_cards: int
    skipped_duplicates: int
    errors: list[str]


class CsvService:
    """處理單字筆記與卡組的 CSV 匯入與匯出。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.note_svc = NoteService(db_path)
        self.deck_svc = DeckCardService(db_path)

    def export_notes(self, csv_path: str | Path) -> int:
        notes = self.note_svc.search_notes("")
        decks_by_id = {d["id"]: d["name"] for d in self.deck_svc.list_decks()}
        target = Path(csv_path)
        target.parent.mkdir(parents=True, exist_ok=True)

        with target.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(CSV_COLUMNS))
            writer.writeheader()
            for note in notes:
                cards = self.deck_svc.list_cards_by_note(note.id)
                deck_name = decks_by_id.get(cards[0]["deck_id"], "") if cards else ""
                writer.writerow(
                    {
                        "word": note.word,
                        "meaning": note.attributes.get("meaning", ""),
                        "reading": note.attributes.get("reading", ""),
                        "source": note.attributes.get("source", ""),
                        "example": note.attributes.get("example", ""),
                        "markdown_body": note.markdown_body,
                        "deck": deck_name,
                    }
                )
        return len(notes)

    def import_notes(
        self,
        csv_path: str | Path,
        default_deck: str = "Default",
        create_default_card: bool = True,
    ) -> ImportReport:
        source_file = Path(csv_path)
        existing_words = {n.word for n in self.note_svc.search_notes("")}
        created_notes = 0
        created_cards = 0
        skipped_duplicates = 0
        errors: list[str] = []

        with source_file.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames or "word" not in reader.fieldnames:
                raise ValueError("CSV 缺少必要欄位: word")

            for idx, row in enumerate(reader, start=2):
                word = (row.get("word") or "").strip()
                if not word:
                    errors.append(f"第 {idx} 列：word 欄位為空，已略過")
                    continue
                if word in existing_words:
                    skipped_duplicates += 1
                    continue

                attrs = {
                    key: (row.get(key) or "").strip()
                    for key in ("meaning", "reading", "source", "example")
                }
                note_id = self.note_svc.create_note(
                    word=word,
                    markdown_body=(row.get("markdown_body") or "").strip(),
                    attributes=attrs,
                )
                existing_words.add(word)
                created_notes += 1

                if create_default_card:
                    deck_name = (row.get("deck") or "").strip() or default_deck
                    deck_id = self.deck_svc.get_or_create_deck(deck_name)
                    self.deck_svc.create_card(
                        note_id=note_id,
                        deck_id=deck_id,
                        prompt_field="word",
                        answer_field="meaning",
                        match_mode="loose",
                    )
                    created_cards += 1

        return ImportReport(
            created_notes=created_notes,
            created_cards=created_cards,
            skipped_duplicates=skipped_duplicates,
            errors=errors,
        )
