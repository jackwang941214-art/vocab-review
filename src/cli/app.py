"""單字筆記與複習系統 - 命令列介面 (CLI)。"""

import argparse
import sys
from pathlib import Path

from src.db.connection import DEFAULT_DB_PATH, init_db
from src.services.csv_service import CsvService
from src.services.deck_card_service import DeckCardService
from src.services.note_service import NoteService
from src.services.review_service import RATING_MAP, ReviewService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vocab --cli", description="單字筆記與複習系統 CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    # note
    note_p = sub.add_parser("note", help="管理單字筆記")
    note_sub = note_p.add_subparsers(dest="action", required=True)

    note_add = note_sub.add_parser("add", help="新增單字筆記")
    note_add.add_argument("word")
    note_add.add_argument("--meaning", default="")
    note_add.add_argument("--reading", default="")
    note_add.add_argument("--source", default="")
    note_add.add_argument("--example", default="")
    note_add.add_argument("--body", default="")

    note_list = note_sub.add_parser("list", help="搜尋或列出筆記")
    note_list.add_argument("--keyword", default="")

    # deck
    deck_p = sub.add_parser("deck", help="管理卡組")
    deck_sub = deck_p.add_subparsers(dest="action", required=True)
    deck_create = deck_sub.add_parser("create", help="建立卡組")
    deck_create.add_argument("name")
    deck_create.add_argument("--desc", default="")
    deck_sub.add_parser("list", help="列出所有卡組")

    # card
    card_p = sub.add_parser("card", help="管理複習卡片")
    card_sub = card_p.add_subparsers(dest="action", required=True)
    card_add = card_sub.add_parser("add", help="從筆記建立卡片")
    card_add.add_argument("--note-id", type=int, required=True)
    card_add.add_argument("--deck-id", type=int, required=True)
    card_add.add_argument("--prompt-field", default="word")
    card_add.add_argument("--answer-field", default="meaning")
    card_add.add_argument("--mode", default="loose")

    # review
    rev_p = sub.add_parser("review", help="開始複習到期卡片（支援 --all 或 --card-id 提前複習未到期卡片）")
    rev_p.add_argument("--deck-id", type=int, default=None)
    rev_p.add_argument("--all", action="store_true", help="包含未到期卡片，提前複習全部卡片")
    rev_p.add_argument("--card-id", type=int, default=None, help="手動指定單張卡片 ID 進行複習")

    # csv
    csv_p = sub.add_parser("csv", help="CSV 匯入與匯出")
    csv_sub = csv_p.add_subparsers(dest="action", required=True)
    csv_imp = csv_sub.add_parser("import", help="匯入 CSV")
    csv_imp.add_argument("path")
    csv_exp = csv_sub.add_parser("export", help="匯出 CSV")
    csv_exp.add_argument("path")

    return parser


def _ask_rating() -> int:
    """重複詢問 FSRS 評分，直到輸入 1–4。"""
    while True:
        raw = input("FSRS 評分 (1 忘記 / 2 困難 / 3 記得 / 4 簡單)：")
        try:
            rating = int(raw)
        except ValueError:
            rating = None
        if rating in RATING_MAP:
            return rating
        print("評分無效，請輸入 1 到 4 的數字。")


def run_cli(argv: list[str] | None = None, db_path: str | Path = DEFAULT_DB_PATH) -> int:
    init_db(db_path)
    args = build_parser().parse_args(argv)
    try:
        return _run_command(args, db_path)
    except UnicodeDecodeError:
        print("錯誤：檔案編碼不是 UTF-8，無法讀取", file=sys.stderr)
    except ValueError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
    return 1


def _run_command(args: argparse.Namespace, db_path: str | Path) -> int:
    note_svc = NoteService(db_path)
    deck_svc = DeckCardService(db_path)
    review_svc = ReviewService(db_path)
    csv_svc = CsvService(db_path)

    if args.command == "note":
        if args.action == "add":
            nid = note_svc.create_note(
                word=args.word,
                markdown_body=args.body,
                attributes={
                    "meaning": args.meaning,
                    "reading": args.reading,
                    "source": args.source,
                    "example": args.example,
                },
            )
            print(f"已新增筆記 ID={nid}：{args.word}")
        elif args.action == "list":
            for n in note_svc.search_notes(args.keyword):
                print(f"[{n.id}] {n.word} - {n.attributes.get('meaning', '')}")

    elif args.command == "deck":
        if args.action == "create":
            did = deck_svc.create_deck(args.name, args.desc)
            print(f"已建立卡組 ID={did}：{args.name}")
        elif args.action == "list":
            for d in deck_svc.list_decks():
                print(f"[{d['id']}] {d['name']} ({d['description']})")

    elif args.command == "card" and args.action == "add":
        cid = deck_svc.create_card(
            note_id=args.note_id,
            deck_id=args.deck_id,
            prompt_field=args.prompt_field,
            answer_field=args.answer_field,
            match_mode=args.mode,
        )
        print(f"已建立卡片 ID={cid}")

    elif args.command == "review":
        if args.card_id is not None:
            card_view = review_svc.get_card_for_review(args.card_id)
            due_cards = [card_view] if card_view else []
        elif args.all:
            due_cards = review_svc.get_all_cards_for_review(deck_id=args.deck_id)
        else:
            due_cards = review_svc.get_due_cards(deck_id=args.deck_id)
        if not due_cards:
            print("目前沒有到期的卡片。" if not (args.all or args.card_id) else "找不到符合條件的卡片。")
            return 0
        for card in due_cards:
            print(f"\n題目 ({card.prompt_field} -> {card.answer_field}): {card.prompt_text}")
            user_ans = input("你的答案（可直接按 Enter 進行自評）：")
            is_correct = None
            if card.match_mode != "self_check":
                res = review_svc.check_answer(card.card_id, user_ans)
                is_correct = res.is_correct
                status = "符合 ✓" if res.is_correct else "不符合 ✗（建議選 1 忘記）"
                print(f"參考答案：{card.expected_answer} | 比對結果：{status}")
            else:
                print(f"參考答案：{card.expected_answer}")
            rating = _ask_rating()
            next_due = review_svc.submit_review(card.card_id, rating, user_answer=user_ans, is_correct=is_correct)
            print(f"已更新排程，下次複習時間：{next_due}")

    elif args.command == "csv":
        if args.action == "import":
            rep = csv_svc.import_notes(args.path)
            print(f"匯入完成：新增筆記 {rep.created_notes}、卡片 {rep.created_cards}、重複略過 {rep.skipped_duplicates}")
        elif args.action == "export":
            cnt = csv_svc.export_notes(args.path)
            print(f"已匯出 {cnt} 筆筆記至 {args.path}")

    return 0
