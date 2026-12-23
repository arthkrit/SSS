"""Telegram pairing (token kept in Windows Credential Manager) and run notifications."""

import json
import os
import re
import subprocess
import warnings

from getpass import GetPassWarning, getpass
from pathlib import Path
from secrets import token_hex
from urllib.request import Request, urlopen

from .config import TELEGRAM_ACCOUNT, TELEGRAM_SERVICE
from .text_utils import now


class TelegramError(Exception):
    pass


def telegram_request(token, method, fields=None):
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise TelegramError("รูปแบบโทเคนไม่ถูกต้อง")
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(fields or {}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            payload = json.load(response)
    except (OSError, ValueError):
        # Exception text can contain the URL, which includes the bot token.
        raise TelegramError("ติดต่อ Telegram Bot API ไม่สำเร็จ") from None
    if not isinstance(payload, dict) or not payload.get("ok"):
        raise TelegramError("Telegram Bot API ปฏิเสธคำขอ")
    return payload["result"]


def windows_credential_store():
    try:
        from keyring.backends.Windows import WinVaultKeyring
        return WinVaultKeyring()
    except ImportError:
        raise TelegramError("ต้องติดตั้ง keyring บน Windows ด้วย Python ตัวเดียวกับที่รันโค้ด") from None


def telegram_token_from_clipboard():
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
        "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise TelegramError("Could not read the Windows clipboard.") from None
    token = result.stdout.strip()
    if result.returncode or not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise TelegramError("Clipboard is not a Bot Token. Copy only the new token from BotFather and retry.")
    return token


def setup_telegram(*, use_clipboard=False):
    try:
        store = windows_credential_store()
        if use_clipboard:
            token = telegram_token_from_clipboard()
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                token = getpass("วาง Bot Token จาก BotFather แล้วกด Enter (โทเคนจะไม่แสดง): ").strip()
        try:
            bot = telegram_request(token, "getMe")
        except TelegramError:
            if use_clipboard:
                raise TelegramError("Telegram rejected the token or could not be reached. Check the new token and your connection.") from None
            raise
        pairing_code = "shopee-" + token_hex(4)
        if use_clipboard:
            print(f"Open the private Telegram chat with @{bot['username']} and press Start.")
            print(f"Send this code to the bot: {pairing_code}")
            input("After sending, press Enter here: ")
        else:
            print(f"เปิดแชตส่วนตัวกับ @{bot['username']} ใน Telegram แล้วกด Start")
            print(f"ส่งข้อความนี้ถึงบอต: {pairing_code}")
            input("ส่งรหัสแล้วให้กด Enter ที่นี่: ")
        updates = telegram_request(token, "getUpdates", {"allowed_updates": ["message"], "timeout": 0})
        chat_ids = set()
        for update in updates:
            message = update.get("message", {})
            chat = message.get("chat", {})
            if (message.get("text") == pairing_code and chat.get("type") == "private"
                    and type(chat.get("id")) is int and chat["id"] > 0):
                chat_ids.add(chat["id"])
        if len(chat_ids) != 1:
            if use_clipboard:
                raise TelegramError("Pairing code not found in a private chat. Copy the Bot Token and run setup again.")
            raise TelegramError("ไม่พบรหัสจับคู่ในแชตส่วนตัว กรุณารัน --setup-telegram ใหม่")
        chat_id = chat_ids.pop()
        telegram_request(token, "sendMessage", {
            "chat_id": chat_id,
            "text": "เชื่อมต่อ Telegram กับงานเก็บ Top 50 สินค้าขายดีของ Shopee แล้ว",
        })
        store.set_password(TELEGRAM_SERVICE, TELEGRAM_ACCOUNT, json.dumps({"token": token, "chat_id": chat_id}))
        print("Telegram setup complete." if use_clipboard else "ตั้งค่า Telegram สำเร็จ")
        return 0
    except (TelegramError, EOFError, GetPassWarning) as error:
        prefix = "Telegram setup failed" if use_clipboard else "ตั้งค่า Telegram ไม่สำเร็จ"
        print(f"{prefix}: {error}")
    except KeyboardInterrupt:
        print("\nยกเลิกการตั้งค่า Telegram")
    except Exception:
        print("ตั้งค่า Telegram ไม่สำเร็จ กรุณาตรวจสอบ Windows Credential Manager และการเชื่อมต่อ")
    return 1


def send_collection_result(result):
    try:
        store = windows_credential_store()
        stored = store.get_password(TELEGRAM_SERVICE, TELEGRAM_ACCOUNT)
        if stored is None:
            print("[Telegram] ยังไม่ได้ตั้งค่าการแจ้งเตือน")
            return
        config = json.loads(stored)
        if type(config["chat_id"]) is not int or config["chat_id"] <= 0:
            raise TelegramError("ข้อมูลแชต Telegram ไม่ถูกต้อง")
        if "CAPTCHA" in result.reason:
            status = "รอบนี้หยุด • Shopee ขอให้ยืนยัน CAPTCHA"
        elif "LOGIN" in result.reason:
            status = "รอบนี้หยุด • Shopee ขอให้เข้าสู่ระบบใหม่"
        elif "Access Blocked" in result.reason:
            status = "รอบนี้หยุด • Shopee จำกัดการเข้าถึง"
        elif not result.category_label:
            status = "รอบนี้เริ่มเก็บหมวดถัดไปไม่ได้"
        elif not result.files_saved:
            status = "รอบนี้มีปัญหาขณะบันทึกไฟล์"
        elif result.finished:
            status = "เก็บข้อมูลเสร็จ" if result.top_count else "รอบนี้ไม่พบรายการ Top 50"
        else:
            status = "รอบนี้หยุดก่อนเก็บเสร็จ"
        scope = f" • {result.category_label}" if result.category_label else ""
        message = f"Shopee Top 50 สินค้าขายดี{scope}\n{status}\nเวลา {now()} • {result.top_count} แถวใน Top 50"
        telegram_request(config["token"], "sendMessage", {"chat_id": config["chat_id"], "text": message})
        print("[Telegram] ส่งแจ้งเตือนแล้ว")
    except TelegramError as error:
        print(f"[Telegram] {error}")
    except Exception:
        print("[Telegram] อ่านการตั้งค่าหรือส่งการแจ้งเตือนไม่สำเร็จ")
