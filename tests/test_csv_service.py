"""測試 CSV 批次匯入與匯出服務。"""

from pathlib import Path

from src.db.connection import init_db
from src.services.csv_service import CsvService
from src.services.note_service import NoteService


def test_csv_import_handles_duplicates_and_exports_utf8(tmp_path: Path) -> None:
    db_file = tmp_path / "csv.db"
    init_db(db_file)
    csv_svc = CsvService(db_file)
    note_svc = NoteService(db_file)

    in_csv = tmp_path / "import.csv"
    in_csv.write_text(
        "word,meaning,reading,source,example,markdown_body,deck\n"
        "勉強,學習,べんきょう,第3課,毎日勉強します,筆記內容,日文課\n"
        "勉強,重複詞,べんきょう,第3課,,,日文課\n"
        ",缺單字,test,,,,日文課\n",
        encoding="utf-8",
    )

    report = csv_svc.import_notes(in_csv)
    assert report.created_notes == 1
    assert report.created_cards == 1
    assert report.skipped_duplicates == 1
    assert len(report.errors) == 1
    assert len(note_svc.search_notes("")) == 1

    out_csv = tmp_path / "export.csv"
    count = csv_svc.export_notes(out_csv)
    assert count == 1
    assert "勉強" in out_csv.read_text(encoding="utf-8-sig")
