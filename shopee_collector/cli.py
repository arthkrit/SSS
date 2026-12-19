"""Command-line entry point."""

import argparse
import traceback

from .config import MOBILE_TARGETS, StopCollection
from .browser import prepare_chrome_profile
from .collector import CollectionResult, run_collection
from .recovery import recovery_menu
from .telegram_notify import send_collection_result, setup_telegram

def run_cli():
    parser = argparse.ArgumentParser(description="Shopee Mobile and Tablet Bestsellers — Manual Start")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--menu", action="store_true", help="Open the category queue and recovery menu")
    modes.add_argument("--prepare-profile", action="store_true", help="Open the dedicated Chrome profile for sign-in")
    modes.add_argument("--setup-telegram", action="store_true", help="Pair a private Telegram chat on this Windows account")
    modes.add_argument("--setup-telegram-clipboard", action="store_true", help="Pair using a Bot Token copied to the Windows clipboard")
    modes.add_argument(
        "--category-id", choices=[entry[0] for entry in MOBILE_TARGETS],
        help="Run one category; default is the main มือถือและแท็บเล็ต category only",
    )
    args = parser.parse_args()
    if args.setup_telegram or args.setup_telegram_clipboard:
        return setup_telegram(use_clipboard=args.setup_telegram_clipboard)
    if args.prepare_profile:
        return prepare_chrome_profile()
    if args.menu:
        recovery_menu()
        return 0

    try:
        result = run_collection(requested_category_id=args.category_id)
    except StopCollection as error:
        print(f"หยุดก่อนเลือกหมวด: {error}", flush=True)
        result = CollectionResult(False, False, 0, str(error))
    except KeyboardInterrupt:
        print("\nยกเลิกการเก็บข้อมูล")
        return 130
    except Exception:
        traceback.print_exc()
        result = CollectionResult(False, False, 0, "เริ่มงานไม่สำเร็จ")
    if result is None:
        return 0
    send_collection_result(result)
    return result.exit_code
