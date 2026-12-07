"""測試 Markdown 筆記 HTML 預覽生成。"""

from pathlib import Path

from src.services.markdown_service import render_note_html, save_and_open_preview


def test_render_note_html_contains_word_attributes_and_markdown(tmp_path: Path) -> None:
    html = render_note_html(
        word="勉強",
        attributes={"meaning": "學習", "reading": "べんきょう"},
        markdown_body="## 例句\n- 毎日日本語を**勉強**します。",
    )
    assert "勉強" in html
    assert "學習" in html
    assert "<strong>勉強</strong>" in html

    out_file = tmp_path / "preview.html"
    saved = save_and_open_preview(html, output_path=out_file, open_browser=False)
    assert saved.exists()
    assert "べんきょう" in saved.read_text(encoding="utf-8")
