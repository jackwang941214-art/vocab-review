"""SQLite 資料存取層 (Repositories)。"""

from pathlib import Path
from typing import Any

from src.db.connection import DEFAULT_DB_PATH, get_connection


class _BaseRepository:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)


class NoteRepository(_BaseRepository):
    """管理 notes 與 note_attributes 資料表。"""

    def create_note(self, word: str, markdown_body: str, now_iso: str) -> int:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO notes (word, markdown_body, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (word, markdown_body, now_iso, now_iso),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_note_by_id(self, note_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
            return dict(row) if row else None

    def find_notes(self, keyword: str = "") -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            if keyword:
                pattern = f"%{keyword}%"
                rows = conn.execute(
                    """
                    SELECT DISTINCT n.* FROM notes n
                    LEFT JOIN note_attributes a ON n.id = a.note_id
                    WHERE n.word LIKE ? OR n.markdown_body LIKE ? OR a.attr_value LIKE ?
                    ORDER BY n.updated_at DESC, n.id DESC
                    """,
                    (pattern, pattern, pattern),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM notes ORDER BY updated_at DESC, id DESC"
                ).fetchall()
            return [dict(r) for r in rows]

    def update_note(self, note_id: int, word: str, markdown_body: str, now_iso: str) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                UPDATE notes
                SET word = ?, markdown_body = ?, updated_at = ?
                WHERE id = ?
                """,
                (word, markdown_body, now_iso, note_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def delete_note(self, note_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            conn.commit()
            return cur.rowcount > 0

    def upsert_attribute(self, note_id: int, attr_key: str, attr_value: str) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO note_attributes (note_id, attr_key, attr_value)
                VALUES (?, ?, ?)
                ON CONFLICT(note_id, attr_key) DO UPDATE SET attr_value = excluded.attr_value
                """,
                (note_id, attr_key, attr_value),
            )
            conn.commit()

    def get_attributes(self, note_id: int) -> dict[str, str]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT attr_key, attr_value FROM note_attributes WHERE note_id = ?",
                (note_id,),
            ).fetchall()
            return {row["attr_key"]: row["attr_value"] for row in rows}


class DeckRepository(_BaseRepository):
    """管理 decks 資料表。"""

    def create_deck(self, name: str, description: str, now_iso: str) -> int:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO decks (name, description, created_at) VALUES (?, ?, ?)",
                (name, description, now_iso),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_deck_by_id(self, deck_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM decks WHERE id = ?", (deck_id,)).fetchone()
            return dict(row) if row else None

    def get_deck_by_name(self, name: str) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM decks WHERE name = ?", (name,)).fetchone()
            return dict(row) if row else None

    def list_decks(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM decks ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def rename_deck(self, deck_id: int, new_name: str) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                "UPDATE decks SET name = ? WHERE id = ?",
                (new_name, deck_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def delete_deck(self, deck_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM decks WHERE id = ?", (deck_id,))
            conn.commit()
            return cur.rowcount > 0


class CardRepository(_BaseRepository):
    """管理 cards 資料表。"""

    def create_card(
        self,
        note_id: int,
        deck_id: int,
        prompt_field: str,
        answer_field: str,
        match_mode: str,
        fsrs_state_json: str,
        due_at: str,
        created_at: str,
    ) -> int:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO cards (
                    note_id, deck_id, prompt_field, answer_field,
                    match_mode, fsrs_state_json, due_at, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    note_id,
                    deck_id,
                    prompt_field,
                    answer_field,
                    match_mode,
                    fsrs_state_json,
                    due_at,
                    created_at,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_card_by_id(self, card_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
            return dict(row) if row else None

    def list_cards_by_note(self, note_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM cards WHERE note_id = ? ORDER BY id ASC", (note_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def list_cards_by_deck(self, deck_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM cards WHERE deck_id = ? ORDER BY due_at ASC, id ASC",
                (deck_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_all_cards(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM cards ORDER BY due_at ASC, id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def list_due_cards(self, now_iso: str, deck_id: int | None = None) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            if deck_id is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM cards
                    WHERE due_at <= ? AND deck_id = ?
                    ORDER BY due_at ASC, id ASC
                    """,
                    (now_iso, deck_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM cards
                    WHERE due_at <= ?
                    ORDER BY due_at ASC, id ASC
                    """,
                    (now_iso,),
                ).fetchall()
            return [dict(r) for r in rows]

    def update_card_schedule(self, card_id: int, fsrs_state_json: str, due_at: str) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                "UPDATE cards SET fsrs_state_json = ?, due_at = ? WHERE id = ?",
                (fsrs_state_json, due_at, card_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def delete_card(self, card_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM cards WHERE id = ?", (card_id,))
            conn.commit()
            return cur.rowcount > 0


class ReviewLogRepository(_BaseRepository):
    """管理 review_logs 資料表。"""

    def add_log(
        self,
        card_id: int,
        rating: int,
        user_answer: str,
        is_correct: bool | None,
        fsrs_log_json: str,
        reviewed_at: str,
    ) -> int:
        correct_int = None if is_correct is None else (1 if is_correct else 0)
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO review_logs (
                    card_id, rating, user_answer, is_correct, fsrs_log_json, reviewed_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (card_id, rating, user_answer, correct_int, fsrs_log_json, reviewed_at),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_logs_by_card(self, card_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM review_logs WHERE card_id = ? ORDER BY reviewed_at DESC, id DESC",
                (card_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_all_logs(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM review_logs ORDER BY reviewed_at DESC, id DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def count_logs_by_card_map(self) -> dict[int, int]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT card_id, COUNT(*) AS cnt FROM review_logs GROUP BY card_id"
            ).fetchall()
            return {int(r["card_id"]): int(r["cnt"]) for r in rows}
