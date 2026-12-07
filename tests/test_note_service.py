"""測試筆記與結構化屬性管理服務。"""

from pathlib import Path

from src.db.connection import init_db
from src.services.note_service import NoteService


def test_create_search_and_update_note_preserves_id(tmp_path: Path) -> None:
    db_file = tmp_path / "notes.db"
    init_db(db_file)
    svc = NoteService(db_file)

    note_id = svc.create_note(
        word="勉強",
        markdown_body="## 例句\n毎日日本語を勉強します。",
        attributes={"meaning": "學習", "reading": "べんきょう", "source": "第3課"},
    )

    found = svc.search_notes("べんきょう")
    assert len(found) == 1
    assert found[0].id == note_id
    assert found[0].attributes["meaning"] == "學習"

    svc.update_note(
        note_id=note_id,
        word="勉強する",
        markdown_body="動詞用法",
        attributes={"meaning": "學習、用功", "reading": "べんきょうする"},
    )
    updated = svc.get_note(note_id)
    assert updated is not None
    assert updated.id == note_id
    assert updated.word == "勉強する"
    assert updated.attributes["meaning"] == "學習、用功"
