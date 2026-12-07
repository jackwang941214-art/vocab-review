# 單字筆記與複習系統 — 系統規格書 (Specification)

> **文件版本**：v1.1（含四分頁 GUI 改版、FSRS 狀態統計與手動/提前複習機制）  
> **更新日期**：2026-12-07

---

## 1. 系統目標與架構設計

本系統旨在實現「**一份筆記，衍生多張複習卡片**」的單字學習工具，結合 Markdown 長篇筆記、結構化單字屬性與 Py-FSRS 間隔重複排程演算法，並以 **SQLite** 作為單一本地資料來源，同時提供 **CLI** 與 **Tkinter GUI** 兩種操作介面。

### 1.1 三層式架構

```text
┌────────────────────────────────────────────────────────┐
│ 介面層 (UI Layer)                                       │
│ ├── main.py         進入點（--cli 進 CLI，預設進 GUI）   │
│ ├── src/cli/app.py  argparse 命令列與互動複習介面        │
│ └── src/gui/app.py  Tkinter 四分頁桌面介面               │
├────────────────────────────────────────────────────────┤
│ 共用服務層 (Service Layer) — src/services/              │
│ ├── note_service.py       筆記與結構化屬性管理           │
│ ├── deck_card_service.py  卡組管理、卡片衍生與狀態解析   │
│ ├── review_service.py     到期/提前複習挑選與 FSRS 排程  │
│ ├── answer_matcher.py     答案正規化與嚴格/寬鬆比對       │
│ ├── markdown_service.py   Markdown 轉 HTML 與瀏覽器預覽  │
│ ├── csv_service.py        CSV 批次匯入與匯出備份         │
│ └── stats_service.py      學習統計總覽與近 7 天紀錄彙整  │
├────────────────────────────────────────────────────────┤
│ 資料與演算法層 (Data & Algorithm Layer)                 │
│ ├── src/db/connection.py   SQLite 連線、外鍵啟用與建表    │
│ ├── src/db/repositories.py 資料表 CRUD 封裝              │
│ └── fsrs==4.1.1 / markdown==3.7 / sqlite3 (內建)        │
└────────────────────────────────────────────────────────┘
```

- **架構約束**：UI 層（`src/cli/`、`src/gui/`）不得直接操作 `sqlite3` 或撰寫 SQL，所有資料與業務邏輯統一呼叫 `src/services/`。
- **ID 關聯原則**：所有卡片外鍵皆關聯至 `notes.id`，修改單字標題、屬性或 Markdown 筆記內容不會遺失卡片的 FSRS 學習進度與複習紀錄。

---

## 2. 執行環境與技術依賴

- **Python 版本**：3.10+（開發驗證環境為 Python 3.11.7）
- **第三方套件**（[requirements.txt](file:///C:/Projects/homework/期末專題/requirements.txt)）：
  - `fsrs==4.1.1`（Py-FSRS 演算法核心）
  - `markdown==3.7`（Markdown 轉 HTML）
- **測試框架**：`pytest`（驗證環境為 `pytest 9.2.0`）
- **預設資料庫路徑**：`data/vocab.db`（列入 `.gitignore`，不納入 Git 版控）

---

## 3. 資料庫 Schema 規格 ([connection.py](file:///C:/Projects/homework/期末專題/src/db/connection.py))

每次建立連線皆自動啟用 `PRAGMA foreign_keys = ON;` 與 `sqlite3.Row`。

| 資料表 | 欄位規格 | 說明 |
| :--- | :--- | :--- |
| **`notes`** | `id` (PK), `word` (TEXT NOT NULL), `markdown_body` (TEXT), `created_at`, `updated_at` | 單字筆記本體 |
| **`note_attributes`** | `id` (PK), `note_id` (FK → `notes.id` CASCADE), `attr_key`, `attr_value`, `UNIQUE(note_id, attr_key)` | 結構化屬性（鍵值對） |
| **`decks`** | `id` (PK), `name` (TEXT UNIQUE NOT NULL), `description`, `created_at` | 卡組 |
| **`cards`** | `id` (PK), `note_id` (FK CASCADE), `deck_id` (FK CASCADE), `prompt_field`, `answer_field`, `match_mode`, `fsrs_state_json`, `due_at`, `created_at` | 複習卡片與 FSRS 狀態 |
| **`review_logs`** | `id` (PK), `card_id` (FK CASCADE), `rating` (1~4), `user_answer`, `is_correct` (0/1/NULL), `fsrs_log_json`, `reviewed_at` | 每次作答複習紀錄 |

**索引**：`idx_cards_due_at`、`idx_cards_deck_id`、`idx_note_attributes_note_id`。

---

## 4. 共用服務層規格 (`src/services/`)

### 4.1 筆記管理 (`note_service.py`)
- **MVP 固定屬性鍵值 (`FIXED_ATTR_KEYS`)**：`meaning`（意思）、`reading`（讀音）、`source`（出處）、`example`（例句）。
- **核心操作**：`create_note`、`get_note`（回傳 `NoteDetail`）、`search_notes`（模糊比對 `word`、`markdown_body` 與 `attr_value`）、`update_note`（保留原 `note_id`）、`delete_note`。

### 4.2 答案比對 (`answer_matcher.py`)
- **支援模式 (`VALID_MATCH_MODES`)**：
  - `loose`（寬鬆）：NFKC 全半形正規化 → 連續空白折疊與去除前後空白 → `casefold()` 不分大小寫。
  - `strict`（嚴格）：NFC 正規化並僅去除前後空白，保留大小寫與字元差異。
  - `self_check`（自評）：由使用者自行比對參考答案並評分；呼叫 `check_answer` 時以 `loose` 輔助提示。

### 4.3 卡組與卡片管理 (`deck_card_service.py`)
- **有效測驗欄位 (`VALID_CARD_FIELDS`)**：`word`, `meaning`, `reading`, `source`, `example`。
- **卡組操作**：`create_deck`、`get_or_create_deck`、`list_decks`、`rename_deck`、`delete_deck`、`list_deck_summaries`（回傳含 `total_cards` 與 `due_cards` 之 `DeckSummary`）。
- **卡片操作**：
  - `create_card`：初始化 FSRS `Card()` 並寫入 `fsrs_state_json` 與 `due_at`。
  - `list_card_views` / `get_card_view`：回傳 `CardStatusView`，將 FSRS 狀態解析為中文熟練度等級，並附帶複習次數、到期狀態、`stability`（穩定度）、`difficulty`（難度）與 `last_review`。
    - **熟練度等級定義**：`last_review` 為空 → **新卡**；`State.Learning` → **學習中**；`State.Review` → **複習中**；`State.Relearning` → **重學中**。
  - `reset_card_schedule`：將指定卡片重設為全新 `Card()` 狀態並立即到期。
  - `delete_card`。

### 4.4 複習與 Py-FSRS 排程 (`review_service.py`)
- **卡片挑選模式**：
  - `get_due_cards(deck_id, now)`：僅挑選 `due_at <= now` 的到期卡片。
  - `get_all_cards_for_review(deck_id)`：挑選所有卡片（包含尚未到期的卡片），供手動提前複習。
  - `get_card_for_review(card_id)`：依卡片 ID 取得單張卡片，供從清單指定立即複習。
- **作答與評分**：
  - `check_answer(card_id, user_answer)`：依卡片 `match_mode` 比對答案。
  - `submit_review(card_id, rating_value, user_answer, is_correct, now)`：接受評分 `1`（Again / 忘記）、`2`（Hard / 困難）、`3`（Good / 記得）、`4`（Easy / 簡單），透過 `fsrs.Scheduler.review_card()` 計算新狀態與下次 `due_at`（支援對未到期卡片進行提前複習），更新 `cards` 並寫入 `review_logs`。

### 4.5 Markdown 預覽與 CSV 匯入匯出 (`markdown_service.py`, `csv_service.py`)
- **Markdown 預覽**：`render_note_html` 支援 `tables` 與 `fenced_code` 擴充並進行 HTML 跳脫；`save_and_open_preview` 輸出 UTF-8 HTML 並可呼叫系統預設瀏覽器開啟。
- **CSV 匯入匯出**：固定欄位 `word,meaning,reading,source,example,markdown_body,deck`，採用 `utf-8-sig` 編碼；匯入時檢查 `word` 非空與重複單字略過，並回傳 `ImportReport`。

### 4.6 學習統計總覽 (`stats_service.py`)
- `StatsService.get_stats(now)` 回傳 `SystemStats`：
  - 整體概況：`total_notes`、`total_decks`、`total_cards`、`due_today`（目前到期數）、`reviewed_today`（今日本地日期複習次數）。
  - 熟練度分布：`status_counts`（`新卡`、`學習中`、`複習中`、`重學中` 各張數）。
  - 近 7 天複習表現：`recent_7_days`（`DailyReviewStat` 列表，含每日日期、複習次數、答對次數與正確率）。

---

## 5. 介面層規格

### 5.1 CLI 命令列介面 ([src/cli/app.py](file:///C:/Projects/homework/期末專題/src/cli/app.py))
透過 `python main.py --cli <command>` 呼叫：
- `note add <word> [--meaning] [--reading] [--source] [--example] [--body]`
- `note list [--keyword]`
- `deck create <name> [--desc]` / `deck list`
- `card add --note-id <id> --deck-id <id> [--prompt-field] [--answer-field] [--mode]`
- `review [--deck-id <id>] [--all] [--card-id <id>]`（`--all` 提前複習含未到期卡片；`--card-id` 手動指定單張卡片）
- `csv import <path>` / `csv export <path>`

### 5.2 Tkinter GUI 桌面介面 ([src/gui/app.py](file:///C:/Projects/homework/期末專題/src/gui/app.py))
透過 `python main.py` 啟動，上方選單提供 `檔案 → 匯入 CSV... / 匯出 CSV... / 結束`，主畫面採四分頁設計（切換分頁自動同步資料）：
1. **筆記**：左側為搜尋列與筆記清單（支援新增/刪除）；右側上方為單字標題、四項結構化屬性與 Markdown 編輯區（支援儲存、瀏覽器預覽、`新增卡片...` 表單對話框 `CardCreateDialog`）；右側下方為「**此筆記的卡片**」列表，可直接檢視狀態並執行 `立即複習此卡`、`卡片詳細資訊` 或 `刪除選取卡片`。
2. **卡組與卡片**：左側為卡組清單（顯示 ID、名稱、卡片數、到期數，支援新增、重新命名、刪除與顯示全部卡片）；右側為卡片列表（顯示單字、卡組、題目→答案、模式、狀態、次數、下次到期），支援 `新增卡片...`、`立即複習此卡`（支援單選或多選未到期卡片）、`詳細資訊`（含 FSRS 穩定度與難度）、`重置排程` 與 `刪除卡片`。
3. **複習**：分頁內建複習流程，包含卡組下拉選單（附各卡組到期數）、`載入到期卡片` 與 `提前複習全部（含未到期）` 按鈕、剩餘複習張數、已到期／未到期狀態標示、答案輸入框（支援 Enter 送出）、`顯示答案`、比對結果與出處/例句提示，以及 `1~4` FSRS 評分按鈕。
4. **統計總覽**：顯示整體概況指標、四種熟練度分布與近 7 天複習次數／正確率表格。

---

## 6. 測試涵蓋範圍 (`tests/`)

目前共 **16 項自動化測試**（透過 `.\.venv\bin\python.exe -m pytest tests/ -v` 執行）：
- [test_db.py](file:///C:/Projects/homework/期末專題/tests/test_db.py)：資料表建立、外鍵約束、Repositories CRUD 與擴充查詢。
- [test_answer_matcher.py](file:///C:/Projects/homework/期末專題/tests/test_answer_matcher.py)：寬鬆與嚴格比對正規化邏輯。
- [test_note_service.py](file:///C:/Projects/homework/期末專題/tests/test_note_service.py)：筆記建立、搜尋與更新保留 `note_id`。
- [test_deck_card_service.py](file:///C:/Projects/homework/期末專題/tests/test_deck_card_service.py)：一筆記多卡片衍生、卡組摘要、卡片狀態檢視、重置排程與卡組更名。
- [test_review_service.py](file:///C:/Projects/homework/期末專題/tests/test_review_service.py)：到期卡片複習排程更新與紀錄寫入、未到期卡片手動/提前複習。
- [test_markdown_service.py](file:///C:/Projects/homework/期末專題/tests/test_markdown_service.py)：Markdown 轉 HTML 與預覽檔儲存。
- [test_csv_service.py](file:///C:/Projects/homework/期末專題/tests/test_csv_service.py)：CSV 匯入重複檢查與 UTF-8 匯出。
- [test_stats_service.py](file:///C:/Projects/homework/期末專題/tests/test_stats_service.py)：系統總覽統計與近 7 天複習表現計算。
- [test_cli.py](file:///C:/Projects/homework/期末專題/tests/test_cli.py)：CLI 筆記/卡組/卡片流程、一般複習與 `--card-id` / `--all` 手動提前複習。
