"""筆記與結構化屬性管理服務。"""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from src.db.connection import DEFAULT_DB_PATH
from src.db.repositories import NoteRepository

FIXED_ATTR_KEYS = ("meaning", "reading", "source", "example")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class NoteDetail:
    """包含結構化屬性的完整單字筆記資料結構。"""

    id: int
    word: str
    markdown_body: str
    attributes: dict[str, str]
    created_at: str
    updated_at: str


class NoteService:
    """提供 CLI 與 GUI 共用的筆記 CRUD 與搜尋功能。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.repo = NoteRepository(db_path)

    def create_note(
        self,
        word: str,
        markdown_body: str = "",
        attributes: dict[str, str] | None = None,
    ) -> int:
        clean_word = word.strip()
        if not clean_word:
            raise ValueError("單字標題不可為空")
        now_iso = _utc_now_iso()
        note_id = self.repo.create_note(clean_word, markdown_body, now_iso)
        for key, value in (attributes or {}).items():
            self.repo.upsert_attribute(note_id, key.strip(), value.strip())
        return note_id

    def get_note(self, note_id: int) -> NoteDetail | None:
        row = self.repo.get_note_by_id(note_id)
        if not row:
            return None
        attrs = self.repo.get_attributes(note_id)
        return NoteDetail(
            id=row["id"],
            word=row["word"],
            markdown_body=row["markdown_body"],
            attributes=attrs,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def search_notes(self, keyword: str = "") -> list[NoteDetail]:
        rows = self.repo.find_notes(keyword.strip())
        return [
            NoteDetail(
                id=r["id"],
                word=r["word"],
                markdown_body=r["markdown_body"],
                attributes=self.repo.get_attributes(r["id"]),
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def update_note(
        self,
        note_id: int,
        word: str,
        markdown_body: str,
        attributes: dict[str, str] | None = None,
    ) -> bool:
        clean_word = word.strip()
        if not clean_word:
            raise ValueError("單字標題不可為空")
        ok = self.repo.update_note(note_id, clean_word, markdown_body, _utc_now_iso())
        if not ok:
            return False
        if attributes is not None:
            for key, value in attributes.items():
                self.repo.upsert_attribute(note_id, key.strip(), value.strip())
        return True

    def delete_note(self, note_id: int) -> bool:
        return self.repo.delete_note(note_id)
