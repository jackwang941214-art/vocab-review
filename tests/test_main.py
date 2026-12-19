"""測試程式進入點：只有啟動 GUI 時才載入 tkinter。"""

import importlib
import sys
from types import SimpleNamespace

import pytest


def test_cli_works_without_tkinter(monkeypatch) -> None:
    # 設為 None 後，任何 import tkinter 都會丟出 ImportError
    monkeypatch.setitem(sys.modules, "tkinter", None)
    monkeypatch.delitem(sys.modules, "src.gui.app", raising=False)
    monkeypatch.delitem(sys.modules, "main", raising=False)
    main = importlib.import_module("main")

    received = []
    monkeypatch.setattr(main, "run_cli", lambda argv: received.append(argv) or 0)
    monkeypatch.setattr(sys, "argv", ["main.py", "--cli", "note", "list"])
    with pytest.raises(SystemExit) as exc_info:
        main.main()

    assert exc_info.value.code == 0
    assert received == [["note", "list"]]
    assert "src.gui.app" not in sys.modules


def test_default_starts_gui(monkeypatch) -> None:
    started = []
    monkeypatch.setitem(sys.modules, "src.gui.app", SimpleNamespace(run_gui=lambda: started.append(True)))
    monkeypatch.delitem(sys.modules, "main", raising=False)
    main = importlib.import_module("main")

    monkeypatch.setattr(sys, "argv", ["main.py"])
    main.main()
    assert started == [True]
