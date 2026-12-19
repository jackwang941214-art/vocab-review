"""單字筆記與複習系統 - 程式進入點 (Entry Point)。"""

import sys

from src.cli.app import run_cli


def main() -> None:
    """根據命令列參數啟動 CLI 或 GUI 介面。"""
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        raise SystemExit(run_cli(sys.argv[2:]))

    # 啟動 GUI 時才載入，避免只用 CLI 也必須安裝 tkinter
    from src.gui.app import run_gui

    run_gui()


if __name__ == "__main__":
    main()
