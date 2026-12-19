"""Recovery menu for interrupted runs."""

import json
from pathlib import Path
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException

from .config import (
    CORE_FIELDS,
    MOBILE_TABLET_CATEGORY_URL,
    OUTPUT_DIR,
    RUN_ID,
    StopCollection,
)
from .text_utils import product_key
from .page_access import ensure_access
from .product_detail import inspect_product
from .excel_export import (
    group_products,
    merge_product_group,
    save_checkpoint,
    save_results,
)
from .collector import run_collection
from .telegram_notify import send_collection_result

# ==========================================================
# 33. RUN PROGRAM
# ==========================================================

def load_recovery_rows(path):
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Checkpoint ต้องมีรายการสินค้าอย่างน้อย 1 รายการ")
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"รายการ {number} มีรูปแบบไม่ถูกต้อง")
        key = (str(row.get("shop_id", "")), str(row.get("item_id", "")))
        urls = (row.get("url"), row.get("original_url"))
        if any(not isinstance(url, str) or product_key(url) != key for url in urls):
            raise ValueError(f"URL หรือรหัสสินค้าไม่ตรงกันในรายการ {number}")
        if row.get("sort_mode") != "bestseller":
            raise ValueError("กรุณาใช้ Checkpoint จากโหมดเก็บสินค้าขายดี")
        if not row.get("classification") or not row.get("status"):
            raise ValueError(f"รายการ {number} ขาด classification หรือ status")
    return rows


def recovery_menu():
    print("\n1. เริ่มเก็บข้อมูลใหม่")
    print("2. อ่านรายละเอียดจากลิงก์ที่ค้างใน Checkpoint")
    print("3. เติมเฉพาะข้อมูลหลักที่ว่างจาก Checkpoint")
    print("4. แปลง Checkpoint เป็น Excel แบบออฟไลน์")
    print("0. ออก")
    choice = input("เลือกเมนู: ").strip()
    if choice == "1":
        try:
            result = run_collection()
            if result is not None:
                send_collection_result(result)
        except (StopCollection, WebDriverException, OSError) as error:
            print("หยุดก่อนเลือกหมวด:", error)
        return
    if choice not in {"2", "3", "4"}:
        return

    paths = sorted(
        OUTPUT_DIR.glob("mobile_bestsellers_checkpoint*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for number, path in enumerate(paths, 1):
        print(f"{number}. {path.name}")
    selection = input("พิมพ์หมายเลขหรือพาธไฟล์ Checkpoint: ").strip().strip('"')
    try:
        if selection.isdecimal():
            index = int(selection) - 1
            if not 0 <= index < len(paths):
                raise ValueError("หมายเลขไม่ถูกต้อง")
            source = paths[index]
        else:
            source = Path(selection).expanduser()
        rows = load_recovery_rows(source)
    except (ValueError, OSError) as error:
        print("โหลด Checkpoint ไม่สำเร็จ:", error)
        return

    recovery_id = f"{RUN_ID}_recovery"
    target = OUTPUT_DIR / f"mobile_bestsellers_checkpoint_{recovery_id}.json"
    reason = "ส่งออกข้อมูลที่มีใน Checkpoint"
    driver = None
    try:
        if choice == "4":
            return

        pending = []
        for group in group_products(rows).values():
            primary, merged = merge_product_group(group)
            if merged["classification"] in {"Unavailable", "Excluded"}:
                continue
            if choice == "2":
                selected = all(row["status"] == "Link collected" for row in group)
            else:
                selected = any(not merged.get(field) for field in CORE_FIELDS)
            if selected:
                pending.append((primary, merged))

        print(f"รายการขายที่ต้องอ่าน {len(pending)} รายการ")
        if not pending:
            reason = "ไม่มีรายการที่ตรงเงื่อนไข"
            return
        if input("ยืนยันว่าได้รับอนุญาตให้เก็บข้อมูล (y/n): ").strip().lower() != "y":
            reason = "ยกเลิกการเก็บข้อมูล"
            return

        options = webdriver.ChromeOptions()
        options.page_load_strategy = "eager"
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(45)
        driver.set_script_timeout(20)
        driver.maximize_window()
        driver.get(MOBILE_TABLET_CATEGORY_URL)
        input("เข้าสู่ระบบด้วยตนเองหากจำเป็น แล้วกด Enter: ")
        ensure_access(driver)

        for number, (primary, merged) in enumerate(pending, 1):
            print(f"\nกำลังอ่านสินค้า {number}/{len(pending)}: {merged['url']}", flush=True)
            inspect_product(driver, merged, fill_only=True)
            primary.update(merged)
            save_checkpoint(rows, target)
        reason = "อ่านรายการที่เลือกเสร็จแล้ว"
    except StopCollection as error:
        reason = str(error)
        print(reason)
    except (TimeoutException, WebDriverException) as error:
        reason = f"หยุดเนื่องจาก Chrome หรือการเชื่อมต่อ: {type(error).__name__}"
        print(reason)
    except KeyboardInterrupt:
        reason = "ผู้ใช้หยุดโปรแกรม"
    finally:
        try:
            save_checkpoint(rows, target)
            raw, filtered, raw_ok, filtered_ok = save_results(rows, recovery_id, reason)
            print("RAW:", raw if raw_ok else "บันทึกไม่สำเร็จ")
            print("FILTERED:", filtered if filtered_ok else "บันทึกไม่สำเร็จ")
            print("CHECKPOINT:", target)
        finally:
            if driver is not None:
                try:
                    driver.quit()
                except WebDriverException:
                    pass
