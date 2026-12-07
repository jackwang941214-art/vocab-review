"""Markdown 筆記轉 HTML 與瀏覽器預覽服務。"""

import html
import tempfile
import webbrowser
from pathlib import Path

import markdown


def render_note_html(
    word: str,
    attributes: dict[str, str],
    markdown_body: str,
) -> str:
    """將單字標題、結構化屬性與 Markdown 本文轉為完整 HTML 文件。"""
    body_html = markdown.markdown(markdown_body or "", extensions=["tables", "fenced_code"])
    attr_rows = "".join(
        f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}</td></tr>"
        for k, v in attributes.items()
        if v
    )
    attr_table = f"<table>{attr_rows}</table>" if attr_rows else ""

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<title>{html.escape(word)} - 單字筆記預覽</title>
<style>
  body {{ font-family: "Microsoft JhengHei", sans-serif; max-width: 760px; margin: 40px auto; padding: 0 20px; line-height: 1.7; color: #222; }}
  h1 {{ color: #1E3A34; border-bottom: 2px solid #3F8F7A; padding-bottom: 8px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 16px 0; }}
  th, td {{ border: 1px solid #d5e0dc; padding: 8px 12px; text-align: left; }}
  th {{ background: #eef3f0; width: 140px; color: #1E3A34; }}
  pre {{ background: #f5f7f6; padding: 12px; border-radius: 6px; overflow-x: auto; }}
</style>
</head>
<body>
  <h1>{html.escape(word)}</h1>
  {attr_table}
  <div class="markdown-body">{body_html}</div>
</body>
</html>
"""


def save_and_open_preview(
    html_content: str,
    output_path: Path | None = None,
    open_browser: bool = True,
) -> Path:
    """儲存預覽 HTML 並視需要以系統預設瀏覽器開啟。"""
    if output_path is None:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".html", prefix="vocab_preview_")
        target = Path(tmp.name)
        tmp.close()
    else:
        target = Path(output_path)
    target.write_text(html_content, encoding="utf-8")
    if open_browser:
        webbrowser.open(target.resolve().as_uri())
    return target
