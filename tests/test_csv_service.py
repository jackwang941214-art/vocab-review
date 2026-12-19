"""測試 CSV 批次匯入與匯出服務。"""

import csv
from pathlib import Path

from src.db.connection import init_db
from src.services.csv_service import CSV_COLUMNS, CsvService
from src.services.markdown_service import render_note_html
from src.services.note_service import NoteService

SEED_CSV = Path(__file__).resolve().parents[1] / "data" / "seed_data.csv"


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


def test_seed_data_markdown_body_uses_real_newlines(tmp_path: Path) -> None:
    with SEED_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["word"] for r in rows] == ["勉強", "図書館", "ubiquitous"]
    for row in rows:
        assert tuple(row) == CSV_COLUMNS
        assert "\\n" not in row["markdown_body"]
        assert len(row["markdown_body"].splitlines()) == 2
        assert row["deck"] in {"日文基礎", "英文核心"}

    db_file = tmp_path / "seed.db"
    init_db(db_file)
    assert CsvService(db_file).import_notes(SEED_CSV).created_notes == 3
    note = NoteService(db_file).search_notes("ubiquitous")[0]
    assert "<h2>詞源</h2>" in render_note_html(note.word, note.attributes, note.markdown_body)


def test_csv_import_keeps_literal_backslash_n(tmp_path: Path) -> None:
    db_file = tmp_path / "backslash.db"
    init_db(db_file)
    in_csv = tmp_path / "backslash.csv"
    in_csv.write_text("word,markdown_body\nnewline,換行寫成 \\n 兩個字元\n", encoding="utf-8")

    CsvService(db_file).import_notes(in_csv)
    assert NoteService(db_file).search_notes("newline")[0].markdown_body == "換行寫成 \\n 兩個字元"
