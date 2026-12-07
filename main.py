"""單字筆記與複習系統 - 程式進入點 (Entry Point)。"""

import sys

from src.cli.app import run_cli
from src.gui.app import run_gui


def main() -> None:
    """根據命令列參數啟動 CLI 或 GUI 介面。"""
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        raise SystemExit(run_cli(sys.argv[2:]))
    run_gui()


if __name__ == "__main__":
    main()
