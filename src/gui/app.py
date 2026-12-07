"""單字筆記與複習系統 - Tkinter GUI 桌面介面。"""

from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from src.db.connection import DEFAULT_DB_PATH, init_db
from src.services.csv_service import CsvService
from src.services.deck_card_service import VALID_CARD_FIELDS, CardStatusView, DeckCardService
from src.services.markdown_service import render_note_html, save_and_open_preview
from src.services.note_service import FIXED_ATTR_KEYS, NoteService
from src.services.review_service import DueCardView, ReviewService
from src.services.stats_service import StatsService

MATCH_MODE_LABELS = {
    "loose": "寬鬆比對 (loose)",
    "strict": "嚴格比對 (strict)",
    "self_check": "自我評量 (self_check)",
}


def _format_local_dt(iso_str: str | None) -> str:
    """將 ISO 時間字串轉為易讀的本地時間格式。"""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso_str


class CardCreateDialog(tk.Toplevel):
    """新增複習卡片的表單對話框。"""

    def __init__(
        self,
        parent: tk.Misc,
        notes: list[tuple[int, str]],
        decks: list[str],
        default_note_id: int | None = None,
        default_deck_name: str = "Default",
    ) -> None:
        super().__init__(parent)
        self.title("新增複習卡片")
        self.geometry("420x280")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.result: dict[str, str | int] | None = None
        self._notes = notes

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill=tk.BOTH, expand=True)

        # 選擇筆記
        ttk.Label(frame, text="單字筆記：").grid(row=0, column=0, sticky=tk.W, pady=6)
        note_labels = [f"[{nid}] {word}" for nid, word in notes]
        self.note_var = tk.StringVar()
        self.note_combo = ttk.Combobox(frame, textvariable=self.note_var, values=note_labels, state="readonly", width=30)
        self.note_combo.grid(row=0, column=1, sticky=tk.EW, pady=6)
        if notes:
            idx = 0
            if default_note_id is not None:
                for i, (nid, _) in enumerate(notes):
                    if nid == default_note_id:
                        idx = i
                        break
            self.note_combo.current(idx)

        # 選擇或輸入卡組
        ttk.Label(frame, text="目標卡組：").grid(row=1, column=0, sticky=tk.W, pady=6)
        deck_values = decks if decks else ["Default"]
        self.deck_var = tk.StringVar(value=default_deck_name if default_deck_name in deck_values else deck_values[0])
        self.deck_combo = ttk.Combobox(frame, textvariable=self.deck_var, values=deck_values, width=30)
        self.deck_combo.grid(row=1, column=1, sticky=tk.EW, pady=6)

        # 題目欄位
        fields = sorted(VALID_CARD_FIELDS)
        ttk.Label(frame, text="題目欄位：").grid(row=2, column=0, sticky=tk.W, pady=6)
        self.prompt_var = tk.StringVar(value="word")
        ttk.Combobox(frame, textvariable=self.prompt_var, values=fields, state="readonly", width=30).grid(
            row=2, column=1, sticky=tk.EW, pady=6
        )

        # 答案欄位
        ttk.Label(frame, text="答案欄位：").grid(row=3, column=0, sticky=tk.W, pady=6)
        self.answer_var = tk.StringVar(value="meaning")
        ttk.Combobox(frame, textvariable=self.answer_var, values=fields, state="readonly", width=30).grid(
            row=3, column=1, sticky=tk.EW, pady=6
        )

        # 比對模式
        ttk.Label(frame, text="比對模式：").grid(row=4, column=0, sticky=tk.W, pady=6)
        self.mode_var = tk.StringVar(value="loose")
        ttk.Combobox(
            frame,
            textvariable=self.mode_var,
            values=["loose", "strict", "self_check"],
            state="readonly",
            width=30,
        ).grid(row=4, column=1, sticky=tk.EW, pady=6)

        frame.columnconfigure(1, weight=1)

        btns = ttk.Frame(frame)
        btns.grid(row=5, column=0, columnspan=2, sticky=tk.E, pady=(16, 0))
        ttk.Button(btns, text="取消", command=self.destroy).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btns, text="建立卡片", command=self._on_submit).pack(side=tk.RIGHT)

        self.wait_window(self)

    def _on_submit(self) -> None:
        idx = self.note_combo.current()
        if idx < 0 or idx >= len(self._notes):
            messagebox.showwarning("欄位錯誤", "請選擇一筆單字筆記", parent=self)
            return
        deck_name = self.deck_var.get().strip()
        if not deck_name:
            messagebox.showwarning("欄位錯誤", "請選擇或輸入卡組名稱", parent=self)
            return
        prompt_field = self.prompt_var.get()
        answer_field = self.answer_var.get()
        if prompt_field == answer_field:
            messagebox.showwarning("欄位錯誤", "題目欄位與答案欄位不可相同", parent=self)
            return
        self.result = {
            "note_id": self._notes[idx][0],
            "deck_name": deck_name,
            "prompt_field": prompt_field,
            "answer_field": answer_field,
            "match_mode": self.mode_var.get(),
        }
        self.destroy()


class VocabApp(tk.Tk):
    """主視窗：分頁式設計（筆記、卡組與卡片、複習、統計總覽）。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        super().__init__()
        self.title("單字筆記與複習系統")
        self.geometry("1080x720")

        init_db(db_path)
        self.note_svc = NoteService(db_path)
        self.deck_svc = DeckCardService(db_path)
        self.review_svc = ReviewService(db_path)
        self.csv_svc = CsvService(db_path)
        self.stats_svc = StatsService(db_path)

        # 筆記分頁狀態
        self.current_note_id: int | None = None
        self.note_ids: list[int] = []
        self.attr_vars: dict[str, tk.StringVar] = {k: tk.StringVar() for k in FIXED_ATTR_KEYS}
        self.word_var = tk.StringVar()
        self.search_var = tk.StringVar()

        # 卡組與卡片分頁狀態
        self.selected_deck_filter_id: int | None = None

        # 複習分頁狀態
        self.review_deck_options: list[tuple[str, int | None]] = [("全部卡組", None)]
        self.review_deck_var = tk.StringVar(value="全部卡組")
        self.review_queue: list[DueCardView] = []
        self.review_index: int = 0
        self.review_answer_revealed: bool = False
        self.review_last_is_correct: bool | None = None
        self.review_user_answer: str = ""

        self._build_menu()
        self._build_notebook()
        self._refresh_all()

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="匯入 CSV...", command=self._on_import_csv)
        file_menu.add_command(label="匯出 CSV...", command=self._on_export_csv)
        file_menu.add_separator()
        file_menu.add_command(label="結束", command=self.destroy)
        menubar.add_cascade(label="檔案", menu=file_menu)
        self.config(menu=menubar)

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.tab_notes = ttk.Frame(self.notebook)
        self.tab_decks = ttk.Frame(self.notebook)
        self.tab_review = ttk.Frame(self.notebook)
        self.tab_stats = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_notes, text="  筆記  ")
        self.notebook.add(self.tab_decks, text="  卡組與卡片  ")
        self.notebook.add(self.tab_review, text="  複習  ")
        self.notebook.add(self.tab_stats, text="  統計總覽  ")

        self._build_notes_tab()
        self._build_decks_tab()
        self._build_review_tab()
        self._build_stats_tab()

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    # ------------------------------------------------------------------
    # Tab 1: 筆記
    # ------------------------------------------------------------------
    def _build_notes_tab(self) -> None:
        paned = ttk.PanedWindow(self.tab_notes, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        # 左側清單
        left = ttk.Frame(paned, width=260)
        search_frame = ttk.Frame(left)
        search_frame.pack(fill=tk.X, pady=(0, 6))
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        search_entry.bind("<Return>", lambda _e: self._refresh_notes())
        ttk.Button(search_frame, text="搜尋", command=self._refresh_notes).pack(side=tk.LEFT, padx=(4, 0))

        self.listbox = tk.Listbox(left)
        self.listbox.pack(fill=tk.BOTH, expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._on_select_note)

        btn_left = ttk.Frame(left)
        btn_left.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(btn_left, text="新增筆記", command=self._on_new_note).pack(side=tk.LEFT, expand=True, fill=tk.X)
        ttk.Button(btn_left, text="刪除筆記", command=self._on_delete_note).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0)
        )
        paned.add(left, weight=1)

        # 右側編輯器 + 此筆記的卡片
        right = ttk.Frame(paned)
        ttk.Label(right, text="單字標題").pack(anchor=tk.W)
        ttk.Entry(right, textvariable=self.word_var).pack(fill=tk.X, pady=(0, 6))

        for key, label in (("meaning", "意思"), ("reading", "讀音"), ("source", "出處"), ("example", "例句")):
            row = ttk.Frame(right)
            row.pack(fill=tk.X, pady=2)
            ttk.Label(row, text=label, width=8).pack(side=tk.LEFT)
            ttk.Entry(row, textvariable=self.attr_vars[key]).pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Label(right, text="Markdown 筆記本文").pack(anchor=tk.W, pady=(8, 2))
        self.body_text = tk.Text(right, height=10, wrap=tk.WORD)
        self.body_text.pack(fill=tk.BOTH, expand=True)

        actions = ttk.Frame(right)
        actions.pack(fill=tk.X, pady=(6, 8))
        ttk.Button(actions, text="儲存筆記", command=self._on_save_note).pack(side=tk.LEFT)
        ttk.Button(actions, text="瀏覽器預覽 Markdown", command=self._on_preview_markdown).pack(side=tk.LEFT, padx=6)
        ttk.Button(actions, text="新增卡片...", command=self._on_create_card_from_note).pack(side=tk.LEFT)

        # 此筆記的卡片區塊
        card_box = ttk.LabelFrame(right, text="此筆記的卡片", padding=6)
        card_box.pack(fill=tk.BOTH, expand=False)

        cols = ("id", "deck", "fields", "status", "reviews", "due")
        self.note_cards_tree = ttk.Treeview(card_box, columns=cols, show="headings", height=4)
        self.note_cards_tree.heading("id", text="ID")
        self.note_cards_tree.heading("deck", text="卡組")
        self.note_cards_tree.heading("fields", text="題目 → 答案")
        self.note_cards_tree.heading("status", text="狀態")
        self.note_cards_tree.heading("reviews", text="次數")
        self.note_cards_tree.heading("due", text="下次到期")
        self.note_cards_tree.column("id", width=40, anchor=tk.CENTER)
        self.note_cards_tree.column("deck", width=110)
        self.note_cards_tree.column("fields", width=140)
        self.note_cards_tree.column("status", width=70, anchor=tk.CENTER)
        self.note_cards_tree.column("reviews", width=50, anchor=tk.CENTER)
        self.note_cards_tree.column("due", width=130, anchor=tk.CENTER)
        self.note_cards_tree.pack(fill=tk.X, expand=True)

        note_card_btns = ttk.Frame(card_box)
        note_card_btns.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(note_card_btns, text="立即複習此卡", command=lambda: self._start_manual_review_from_tree(self.note_cards_tree)).pack(
            side=tk.LEFT
        )
        ttk.Button(note_card_btns, text="卡片詳細資訊", command=lambda: self._show_card_detail(self.note_cards_tree)).pack(
            side=tk.LEFT, padx=(6, 0)
        )
        ttk.Button(note_card_btns, text="刪除選取卡片", command=lambda: self._delete_selected_card(self.note_cards_tree)).pack(
            side=tk.LEFT, padx=(6, 0)
        )

        paned.add(right, weight=3)

    # ------------------------------------------------------------------
    # Tab 2: 卡組與卡片
    # ------------------------------------------------------------------
    def _build_decks_tab(self) -> None:
        paned = ttk.PanedWindow(self.tab_decks, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        # 左側卡組清單
        left = ttk.LabelFrame(paned, text="卡組清單", padding=6)
        deck_cols = ("id", "name", "total", "due")
        self.deck_tree = ttk.Treeview(left, columns=deck_cols, show="headings")
        self.deck_tree.heading("id", text="ID")
        self.deck_tree.heading("name", text="卡組名稱")
        self.deck_tree.heading("total", text="卡片數")
        self.deck_tree.heading("due", text="到期數")
        self.deck_tree.column("id", width=40, anchor=tk.CENTER)
        self.deck_tree.column("name", width=140)
        self.deck_tree.column("total", width=60, anchor=tk.CENTER)
        self.deck_tree.column("due", width=60, anchor=tk.CENTER)
        self.deck_tree.pack(fill=tk.BOTH, expand=True)
        self.deck_tree.bind("<<TreeviewSelect>>", self._on_select_deck_in_tab)

        deck_btns = ttk.Frame(left)
        deck_btns.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(deck_btns, text="新增卡組...", command=self._on_create_deck).pack(side=tk.LEFT, expand=True, fill=tk.X)
        ttk.Button(deck_btns, text="重新命名", command=self._on_rename_deck).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=4
        )
        ttk.Button(deck_btns, text="刪除卡組", command=self._on_delete_deck).pack(side=tk.LEFT, expand=True, fill=tk.X)
        ttk.Button(left, text="顯示全部卡片", command=self._on_show_all_cards).pack(fill=tk.X, pady=(4, 0))
        paned.add(left, weight=1)

        # 右側卡片清單
        right = ttk.LabelFrame(paned, text="卡片列表", padding=6)
        self.cards_filter_label = ttk.Label(right, text="目前顯示：全部卡組")
        self.cards_filter_label.pack(anchor=tk.W, pady=(0, 4))

        card_cols = ("id", "word", "deck", "fields", "mode", "status", "reviews", "due")
        self.all_cards_tree = ttk.Treeview(right, columns=card_cols, show="headings")
        self.all_cards_tree.heading("id", text="ID")
        self.all_cards_tree.heading("word", text="單字")
        self.all_cards_tree.heading("deck", text="卡組")
        self.all_cards_tree.heading("fields", text="題目 → 答案")
        self.all_cards_tree.heading("mode", text="模式")
        self.all_cards_tree.heading("status", text="狀態")
        self.all_cards_tree.heading("reviews", text="次數")
        self.all_cards_tree.heading("due", text="下次到期")
        self.all_cards_tree.column("id", width=40, anchor=tk.CENTER)
        self.all_cards_tree.column("word", width=110)
        self.all_cards_tree.column("deck", width=100)
        self.all_cards_tree.column("fields", width=120)
        self.all_cards_tree.column("mode", width=75, anchor=tk.CENTER)
        self.all_cards_tree.column("status", width=65, anchor=tk.CENTER)
        self.all_cards_tree.column("reviews", width=50, anchor=tk.CENTER)
        self.all_cards_tree.column("due", width=130, anchor=tk.CENTER)
        self.all_cards_tree.pack(fill=tk.BOTH, expand=True)

        card_btns = ttk.Frame(right)
        card_btns.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(card_btns, text="新增卡片...", command=self._on_create_card_from_deck_tab).pack(side=tk.LEFT)
        ttk.Button(card_btns, text="立即複習此卡", command=lambda: self._start_manual_review_from_tree(self.all_cards_tree)).pack(
            side=tk.LEFT, padx=(6, 0)
        )
        ttk.Button(card_btns, text="詳細資訊", command=lambda: self._show_card_detail(self.all_cards_tree)).pack(
            side=tk.LEFT, padx=(6, 0)
        )
        ttk.Button(card_btns, text="重置排程", command=self._on_reset_card_schedule).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(card_btns, text="刪除卡片", command=lambda: self._delete_selected_card(self.all_cards_tree)).pack(
            side=tk.RIGHT
        )
        paned.add(right, weight=3)

    # ------------------------------------------------------------------
    # Tab 3: 複習
    # ------------------------------------------------------------------
    def _build_review_tab(self) -> None:
        container = ttk.Frame(self.tab_review, padding=14)
        container.pack(fill=tk.BOTH, expand=True)

        # 頂部控制列
        top_bar = ttk.Frame(container)
        top_bar.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(top_bar, text="選擇卡組：").pack(side=tk.LEFT)
        self.review_deck_combo = ttk.Combobox(
            top_bar, textvariable=self.review_deck_var, state="readonly", width=26
        )
        self.review_deck_combo.pack(side=tk.LEFT, padx=(4, 8))
        ttk.Button(top_bar, text="載入到期卡片", command=lambda: self._load_review_queue(include_not_due=False)).pack(side=tk.LEFT)
        ttk.Button(top_bar, text="提前複習全部（含未到期）", command=lambda: self._load_review_queue(include_not_due=True)).pack(
            side=tk.LEFT, padx=(6, 0)
        )
        self.review_remaining_label = ttk.Label(top_bar, text="剩餘複習卡片：0 張", font=("Microsoft JhengHei", 10, "bold"))
        self.review_remaining_label.pack(side=tk.RIGHT)

        # 卡片作答區
        card_panel = ttk.LabelFrame(container, text="複習卡片", padding=18)
        card_panel.pack(fill=tk.BOTH, expand=True)

        self.review_meta_label = ttk.Label(card_panel, text="請點擊「載入到期卡片」開始複習", foreground="#555")
        self.review_meta_label.pack(anchor=tk.W)

        self.review_prompt_label = ttk.Label(
            card_panel, text="—", font=("Microsoft JhengHei", 22, "bold"), wraplength=880, justify=tk.CENTER
        )
        self.review_prompt_label.pack(pady=(24, 18))

        answer_row = ttk.Frame(card_panel)
        answer_row.pack(fill=tk.X, padx=60, pady=(0, 12))
        ttk.Label(answer_row, text="你的答案：").pack(side=tk.LEFT)
        self.review_answer_var = tk.StringVar()
        self.review_answer_entry = ttk.Entry(answer_row, textvariable=self.review_answer_var, font=("Microsoft JhengHei", 12))
        self.review_answer_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 8))
        self.review_answer_entry.bind("<Return>", lambda _e: self._on_reveal_answer())
        self.review_reveal_btn = ttk.Button(answer_row, text="顯示答案", command=self._on_reveal_answer)
        self.review_reveal_btn.pack(side=tk.LEFT)

        self.review_result_label = ttk.Label(card_panel, text="", font=("Microsoft JhengHei", 11, "bold"))
        self.review_result_label.pack(pady=(6, 4))

        self.review_expected_label = ttk.Label(
            card_panel, text="", font=("Microsoft JhengHei", 13), wraplength=840, justify=tk.CENTER
        )
        self.review_expected_label.pack(pady=(4, 6))

        self.review_context_label = ttk.Label(
            card_panel, text="", foreground="#444", wraplength=840, justify=tk.CENTER
        )
        self.review_context_label.pack(pady=(0, 16))

        # 評分按鈕區
        rating_bar = ttk.Frame(card_panel)
        rating_bar.pack(pady=(8, 0))
        self.rating_buttons: list[ttk.Button] = []
        for val, text in ((1, "1 忘記 (Again)"), (2, "2 困難 (Hard)"), (3, "3 記得 (Good)"), (4, "4 簡單 (Easy)")):
            btn = ttk.Button(rating_bar, text=text, width=16, command=lambda r=val: self._on_submit_rating(r))
            btn.pack(side=tk.LEFT, padx=6)
            btn.state(["disabled"])
            self.rating_buttons.append(btn)

    # ------------------------------------------------------------------
    # Tab 4: 統計總覽
    # ------------------------------------------------------------------
    def _build_stats_tab(self) -> None:
        container = ttk.Frame(self.tab_stats, padding=14)
        container.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(container)
        header.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(header, text="學習統計總覽", font=("Microsoft JhengHei", 13, "bold")).pack(side=tk.LEFT)
        ttk.Button(header, text="重新整理", command=self._refresh_stats).pack(side=tk.RIGHT)

        # 總數指標
        summary_frame = ttk.LabelFrame(container, text="整體概況", padding=12)
        summary_frame.pack(fill=tk.X, pady=(0, 10))
        self.stat_summary_vars: dict[str, tk.StringVar] = {}
        metrics = [
            ("total_notes", "筆記總數"),
            ("total_decks", "卡組總數"),
            ("total_cards", "卡片總數"),
            ("due_today", "目前到期數"),
            ("reviewed_today", "今日已複習"),
        ]
        for idx, (key, title) in enumerate(metrics):
            box = ttk.Frame(summary_frame, padding=6)
            box.grid(row=0, column=idx, sticky=tk.EW, padx=6)
            summary_frame.columnconfigure(idx, weight=1)
            ttk.Label(box, text=title, foreground="#555").pack()
            var = tk.StringVar(value="0")
            self.stat_summary_vars[key] = var
            ttk.Label(box, textvariable=var, font=("Microsoft JhengHei", 16, "bold")).pack()

        # 卡片狀態分布
        status_frame = ttk.LabelFrame(container, text="卡片熟練度分布", padding=12)
        status_frame.pack(fill=tk.X, pady=(0, 10))
        self.stat_status_vars: dict[str, tk.StringVar] = {}
        for idx, label in enumerate(("新卡", "學習中", "複習中", "重學中")):
            box = ttk.Frame(status_frame, padding=6)
            box.grid(row=0, column=idx, sticky=tk.EW, padx=6)
            status_frame.columnconfigure(idx, weight=1)
            ttk.Label(box, text=label, foreground="#555").pack()
            var = tk.StringVar(value="0")
            self.stat_status_vars[label] = var
            ttk.Label(box, textvariable=var, font=("Microsoft JhengHei", 14, "bold")).pack()

        # 近 7 天複習紀錄
        history_frame = ttk.LabelFrame(container, text="近 7 天複習表現", padding=8)
        history_frame.pack(fill=tk.BOTH, expand=True)
        cols = ("date", "total", "correct", "accuracy")
        self.stats_history_tree = ttk.Treeview(history_frame, columns=cols, show="headings")
        self.stats_history_tree.heading("date", text="日期")
        self.stats_history_tree.heading("total", text="複習次數")
        self.stats_history_tree.heading("correct", text="答對次數")
        self.stats_history_tree.heading("accuracy", text="正確率")
        self.stats_history_tree.column("date", width=160, anchor=tk.CENTER)
        self.stats_history_tree.column("total", width=120, anchor=tk.CENTER)
        self.stats_history_tree.column("correct", width=120, anchor=tk.CENTER)
        self.stats_history_tree.column("accuracy", width=120, anchor=tk.CENTER)
        self.stats_history_tree.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------
    # 資料重新整理與事件處理
    # ------------------------------------------------------------------
    def _refresh_all(self) -> None:
        self._refresh_notes()
        self._refresh_note_cards()
        self._refresh_decks_and_cards()
        self._refresh_review_deck_options()
        self._refresh_stats()

    def _on_tab_changed(self, _event: tk.Event) -> None:
        tab = self.notebook.select()
        if tab == str(self.tab_notes):
            self._refresh_note_cards()
        elif tab == str(self.tab_decks):
            self._refresh_decks_and_cards()
        elif tab == str(self.tab_review):
            self._refresh_review_deck_options()
        elif tab == str(self.tab_stats):
            self._refresh_stats()

    def _refresh_notes(self) -> None:
        self.listbox.delete(0, tk.END)
        notes = self.note_svc.search_notes(self.search_var.get())
        self.note_ids = [n.id for n in notes]
        for n in notes:
            meaning = n.attributes.get("meaning", "")
            self.listbox.insert(tk.END, f"{n.word}  ({meaning})" if meaning else n.word)

    def _refresh_note_cards(self) -> None:
        for item in self.note_cards_tree.get_children():
            self.note_cards_tree.delete(item)
        if self.current_note_id is None:
            return
        views = self.deck_svc.list_card_views(note_id=self.current_note_id)
        for v in views:
            self.note_cards_tree.insert(
                "",
                tk.END,
                iid=str(v.card_id),
                values=(
                    v.card_id,
                    v.deck_name,
                    f"{v.prompt_field} → {v.answer_field}",
                    v.status_label,
                    v.review_count,
                    _format_local_dt(v.due_at),
                ),
            )

    def _refresh_decks_and_cards(self) -> None:
        for item in self.deck_tree.get_children():
            self.deck_tree.delete(item)
        summaries = self.deck_svc.list_deck_summaries()
        valid_ids = {s.id for s in summaries}
        if self.selected_deck_filter_id not in valid_ids:
            self.selected_deck_filter_id = None

        for s in summaries:
            self.deck_tree.insert("", tk.END, iid=str(s.id), values=(s.id, s.name, s.total_cards, s.due_cards))

        if self.selected_deck_filter_id is not None:
            deck_name = next((s.name for s in summaries if s.id == self.selected_deck_filter_id), "")
            self.cards_filter_label.config(text=f"目前顯示：{deck_name}")
        else:
            self.cards_filter_label.config(text="目前顯示：全部卡組")

        for item in self.all_cards_tree.get_children():
            self.all_cards_tree.delete(item)
        views = self.deck_svc.list_card_views(deck_id=self.selected_deck_filter_id)
        for v in views:
            self.all_cards_tree.insert(
                "",
                tk.END,
                iid=str(v.card_id),
                values=(
                    v.card_id,
                    v.word,
                    v.deck_name,
                    f"{v.prompt_field} → {v.answer_field}",
                    v.match_mode,
                    v.status_label,
                    v.review_count,
                    _format_local_dt(v.due_at),
                ),
            )

    def _refresh_review_deck_options(self) -> None:
        summaries = self.deck_svc.list_deck_summaries()
        total_due = sum(s.due_cards for s in summaries)
        options: list[tuple[str, int | None]] = [(f"全部卡組（到期 {total_due}）", None)]
        for s in summaries:
            options.append((f"{s.name}（到期 {s.due_cards}）", s.id))
        self.review_deck_options = options
        labels = [opt[0] for opt in options]
        self.review_deck_combo["values"] = labels
        if self.review_deck_var.get() not in labels:
            self.review_deck_combo.current(0)

    def _refresh_stats(self) -> None:
        stats = self.stats_svc.get_stats()
        self.stat_summary_vars["total_notes"].set(str(stats.total_notes))
        self.stat_summary_vars["total_decks"].set(str(stats.total_decks))
        self.stat_summary_vars["total_cards"].set(str(stats.total_cards))
        self.stat_summary_vars["due_today"].set(str(stats.due_today))
        self.stat_summary_vars["reviewed_today"].set(str(stats.reviewed_today))

        for label, var in self.stat_status_vars.items():
            var.set(str(stats.status_counts.get(label, 0)))

        for item in self.stats_history_tree.get_children():
            self.stats_history_tree.delete(item)
        for day in stats.recent_7_days:
            acc_str = f"{day.accuracy * 100:.0f}%" if day.accuracy is not None else "—"
            self.stats_history_tree.insert(
                "",
                tk.END,
                values=(day.date_str, day.total_reviews, day.correct_count, acc_str),
            )

    # ------------------------------------------------------------------
    # 筆記操作
    # ------------------------------------------------------------------
    def _on_select_note(self, _event: tk.Event) -> None:
        sel = self.listbox.curselection()
        if not sel:
            return
        note = self.note_svc.get_note(self.note_ids[sel[0]])
        if not note:
            return
        self.current_note_id = note.id
        self.word_var.set(note.word)
        for key in FIXED_ATTR_KEYS:
            self.attr_vars[key].set(note.attributes.get(key, ""))
        self.body_text.delete("1.0", tk.END)
        self.body_text.insert("1.0", note.markdown_body)
        self._refresh_note_cards()

    def _on_new_note(self) -> None:
        self.current_note_id = None
        self.word_var.set("")
        for var in self.attr_vars.values():
            var.set("")
        self.body_text.delete("1.0", tk.END)
        self._refresh_note_cards()

    def _on_save_note(self) -> None:
        word = self.word_var.get().strip()
        if not word:
            messagebox.showwarning("欄位錯誤", "單字標題不可為空")
            return
        attrs = {k: v.get().strip() for k, v in self.attr_vars.items()}
        body = self.body_text.get("1.0", tk.END).strip()
        if self.current_note_id is None:
            self.current_note_id = self.note_svc.create_note(word, body, attrs)
        else:
            self.note_svc.update_note(self.current_note_id, word, body, attrs)
        self._refresh_all()
        messagebox.showinfo("成功", "筆記已儲存")

    def _on_delete_note(self) -> None:
        if self.current_note_id is None:
            return
        if messagebox.askyesno("確認刪除", "確定要刪除此筆記與其所有衍生卡片嗎？"):
            self.note_svc.delete_note(self.current_note_id)
            self._on_new_note()
            self._refresh_all()

    def _on_preview_markdown(self) -> None:
        attrs = {k: v.get().strip() for k, v in self.attr_vars.items()}
        html_doc = render_note_html(
            word=self.word_var.get().strip() or "未命名單字",
            attributes=attrs,
            markdown_body=self.body_text.get("1.0", tk.END).strip(),
        )
        save_and_open_preview(html_doc, open_browser=True)

    # ------------------------------------------------------------------
    # 卡組與卡片操作
    # ------------------------------------------------------------------
    def _open_create_card_dialog(self, default_note_id: int | None = None, default_deck_name: str = "Default") -> None:
        notes = [(n.id, n.word) for n in self.note_svc.search_notes("")]
        if not notes:
            messagebox.showwarning("提示", "目前沒有任何單字筆記，請先建立筆記")
            return
        decks = [d["name"] for d in self.deck_svc.list_decks()]
        dlg = CardCreateDialog(
            self,
            notes=notes,
            decks=decks,
            default_note_id=default_note_id,
            default_deck_name=default_deck_name,
        )
        if dlg.result:
            deck_id = self.deck_svc.get_or_create_deck(str(dlg.result["deck_name"]))
            self.deck_svc.create_card(
                note_id=int(dlg.result["note_id"]),
                deck_id=deck_id,
                prompt_field=str(dlg.result["prompt_field"]),
                answer_field=str(dlg.result["answer_field"]),
                match_mode=str(dlg.result["match_mode"]),
            )
            self._refresh_all()
            messagebox.showinfo("成功", "已建立複習卡片")

    def _on_create_card_from_note(self) -> None:
        if self.current_note_id is None:
            messagebox.showwarning("提示", "請先儲存或選擇一筆單字筆記")
            return
        self._open_create_card_dialog(default_note_id=self.current_note_id)

    def _on_create_card_from_deck_tab(self) -> None:
        default_deck = "Default"
        if self.selected_deck_filter_id is not None:
            for d in self.deck_svc.list_decks():
                if d["id"] == self.selected_deck_filter_id:
                    default_deck = d["name"]
                    break
        self._open_create_card_dialog(default_note_id=self.current_note_id, default_deck_name=default_deck)

    def _on_create_deck(self) -> None:
        name = simpledialog.askstring("新增卡組", "請輸入卡組名稱：")
        if name and name.strip():
            try:
                self.deck_svc.create_deck(name.strip())
                self._refresh_all()
            except Exception as exc:
                messagebox.showerror("建立失敗", f"無法建立卡組：{exc}")

    def _on_select_deck_in_tab(self, _event: tk.Event) -> None:
        sel = self.deck_tree.selection()
        if not sel:
            return
        self.selected_deck_filter_id = int(sel[0])
        self._refresh_decks_and_cards()

    def _on_show_all_cards(self) -> None:
        self.selected_deck_filter_id = None
        for item in self.deck_tree.selection():
            self.deck_tree.selection_remove(item)
        self._refresh_decks_and_cards()

    def _on_rename_deck(self) -> None:
        sel = self.deck_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "請先在左側選擇一個卡組")
            return
        deck_id = int(sel[0])
        old_name = str(self.deck_tree.item(sel[0], "values")[1])
        new_name = simpledialog.askstring("重新命名卡組", "請輸入新的卡組名稱：", initialvalue=old_name)
        if new_name and new_name.strip():
            try:
                self.deck_svc.rename_deck(deck_id, new_name.strip())
                self._refresh_all()
            except Exception as exc:
                messagebox.showerror("重新命名失敗", f"無法重新命名：{exc}")

    def _on_delete_deck(self) -> None:
        sel = self.deck_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "請先在左側選擇一個卡組")
            return
        deck_id = int(sel[0])
        deck_name = str(self.deck_tree.item(sel[0], "values")[1])
        if messagebox.askyesno("確認刪除", f"確定要刪除卡組「{deck_name}」及其中的所有卡片嗎？"):
            self.deck_svc.delete_deck(deck_id)
            if self.selected_deck_filter_id == deck_id:
                self.selected_deck_filter_id = None
            self._refresh_all()

    def _get_selected_card_id(self, tree: ttk.Treeview) -> int | None:
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("提示", "請先選擇一張卡片")
            return None
        return int(sel[0])

    def _show_card_detail(self, tree: ttk.Treeview) -> None:
        card_id = self._get_selected_card_id(tree)
        if card_id is None:
            return
        view = self.deck_svc.get_card_view(card_id)
        if not view:
            return
        stab = f"{view.stability:.2f} 天" if view.stability is not None else "無（尚未複習）"
        diff = f"{view.difficulty:.2f}" if view.difficulty is not None else "無（尚未複習）"
        msg = (
            f"卡片 ID：{view.card_id}\n"
            f"單字：{view.word}\n"
            f"卡組：{view.deck_name}\n"
            f"題目 → 答案：{view.prompt_field} → {view.answer_field}\n"
            f"比對模式：{MATCH_MODE_LABELS.get(view.match_mode, view.match_mode)}\n\n"
            f"熟練度狀態：{view.status_label}\n"
            f"已複習次數：{view.review_count} 次\n"
            f"下次到期時間：{_format_local_dt(view.due_at)}\n"
            f"上次複習時間：{_format_local_dt(view.last_review)}\n"
            f"FSRS 穩定度 (Stability)：{stab}\n"
            f"FSRS 難度 (Difficulty)：{diff}"
        )
        messagebox.showinfo("卡片詳細資訊", msg)

    def _on_reset_card_schedule(self) -> None:
        card_id = self._get_selected_card_id(self.all_cards_tree)
        if card_id is None:
            return
        if messagebox.askyesno("重置排程", "確定要將此卡片重置為「新卡」並立即到期嗎？"):
            self.deck_svc.reset_card_schedule(card_id)
            self._refresh_all()

    def _delete_selected_card(self, tree: ttk.Treeview) -> None:
        card_id = self._get_selected_card_id(tree)
        if card_id is None:
            return
        if messagebox.askyesno("確認刪除", f"確定要刪除卡片 ID={card_id} 嗎？"):
            self.deck_svc.delete_card(card_id)
            self._refresh_all()

    # ------------------------------------------------------------------
    # 複習流程 (內建分頁)
    # ------------------------------------------------------------------
    def _load_review_queue(self, include_not_due: bool = False) -> None:
        idx = self.review_deck_combo.current()
        deck_id = self.review_deck_options[idx][1] if 0 <= idx < len(self.review_deck_options) else None
        if include_not_due:
            self.review_queue = self.review_svc.get_all_cards_for_review(deck_id=deck_id)
        else:
            self.review_queue = self.review_svc.get_due_cards(deck_id=deck_id)
        self.review_index = 0
        self._show_current_review_card()

    def _start_manual_review_from_tree(self, tree: ttk.Treeview) -> None:
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("提示", "請先選擇要複習的卡片")
            return
        selected_views: list[DueCardView] = []
        for item in sel:
            view = self.review_svc.get_card_for_review(int(item))
            if view:
                selected_views.append(view)
        if not selected_views:
            return
        self.review_queue = selected_views
        self.review_index = 0
        self.notebook.select(self.tab_review)
        self._show_current_review_card()

    def _show_current_review_card(self) -> None:
        remaining = max(0, len(self.review_queue) - self.review_index)
        self.review_remaining_label.config(text=f"剩餘複習卡片：{remaining} 張")
        self.review_answer_revealed = False
        self.review_last_is_correct = None
        self.review_user_answer = ""
        self.review_answer_var.set("")
        self.review_result_label.config(text="")
        self.review_expected_label.config(text="")
        self.review_context_label.config(text="")

        for btn in self.rating_buttons:
            btn.state(["disabled"])

        if remaining == 0:
            self.review_meta_label.config(text="目前沒有待複習的卡片！")
            self.review_prompt_label.config(text="複習完成 🎉")
            self.review_reveal_btn.state(["disabled"])
            return

        card = self.review_queue[self.review_index]
        is_due_now = card.due_at <= datetime.now(timezone.utc).isoformat()
        due_tag = "已到期" if is_due_now else f"未到期・提前複習（原到期：{_format_local_dt(card.due_at)}）"
        self.review_meta_label.config(
            text=f"題目欄位：{card.prompt_field}  →  目標欄位：{card.answer_field}  ｜  比對模式：{card.match_mode}  ｜  {due_tag}"
        )
        self.review_prompt_label.config(text=card.prompt_text or card.word)
        self.review_reveal_btn.state(["!disabled"])
        self.review_answer_entry.focus_set()

    def _on_reveal_answer(self) -> None:
        if self.review_index >= len(self.review_queue) or self.review_answer_revealed:
            return
        card = self.review_queue[self.review_index]
        user_ans = self.review_answer_var.get()
        self.review_user_answer = user_ans
        self.review_answer_revealed = True

        if card.match_mode != "self_check":
            res = self.review_svc.check_answer(card.card_id, user_ans)
            self.review_last_is_correct = res.is_correct
            if res.is_correct:
                self.review_result_label.config(text="比對結果：符合 ✓", foreground="#1E7E34")
            else:
                self.review_result_label.config(text="比對結果：不符合 ✗（建議選 1 忘記）", foreground="#C82333")
        else:
            self.review_last_is_correct = None
            self.review_result_label.config(text="自我評量模式：請依記憶程度評分", foreground="#1E3A34")

        self.review_expected_label.config(text=f"參考答案：{card.expected_answer or '（未填寫）'}")

        note = self.note_svc.get_note(card.note_id)
        if note:
            parts = [f"出處：{note.attributes['source']}" if note.attributes.get("source") else "", f"例句：{note.attributes['example']}" if note.attributes.get("example") else ""]
            ctx = " ｜ ".join(p for p in parts if p)
            self.review_context_label.config(text=ctx)

        for btn in self.rating_buttons:
            btn.state(["!disabled"])

    def _on_submit_rating(self, rating_value: int) -> None:
        if self.review_index >= len(self.review_queue) or not self.review_answer_revealed:
            return
        card = self.review_queue[self.review_index]
        self.review_svc.submit_review(
            card_id=card.card_id,
            rating_value=rating_value,
            user_answer=self.review_user_answer,
            is_correct=self.review_last_is_correct,
        )
        self.review_index += 1
        self._show_current_review_card()
        self._refresh_decks_and_cards()
        self._refresh_review_deck_options()
        self._refresh_note_cards()
        self._refresh_stats()

    # ------------------------------------------------------------------
    # CSV 匯入 / 匯出
    # ------------------------------------------------------------------
    def _on_import_csv(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if path:
            rep = self.csv_svc.import_notes(path)
            self._refresh_all()
            messagebox.showinfo(
                "匯入結果",
                f"新增筆記 {rep.created_notes}、卡片 {rep.created_cards}、重複略過 {rep.skipped_duplicates}",
            )

    def _on_export_csv(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if path:
            cnt = self.csv_svc.export_notes(path)
            messagebox.showinfo("匯出完成", f"已匯出 {cnt} 筆筆記")


def run_gui(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    app = VocabApp(db_path=db_path)
    app.mainloop()
