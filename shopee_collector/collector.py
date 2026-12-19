"""Collection run orchestration."""

import traceback
from dataclasses import dataclass
from time import sleep
from urllib.parse import urlsplit, parse_qs
from selenium.common.exceptions import TimeoutException, WebDriverException

from .config import (
    BATCH_PAUSE_SECONDS,
    DEBUG_DIR,
    MOBILE_TABLET_CATEGORY_ID,
    MOBILE_TARGETS,
    OUTPUT_DIR,
    PRODUCTS_PER_BATCH,
    RUN_ID,
    StopCollection,
    TOP_PER_CATEGORY,
)
from .text_utils import category_ids, clean_category_url
from .page_access import ensure_access
from .product_detail import is_confirmed_new
from .listing import (
    click_next_page,
    collect_page_links,
    process_products,
    select_bestseller_sort,
    wait_for_next_page,
)
from .excel_export import (
    build_top_rows,
    group_products,
    merge_product_group,
    ranked_detail_candidates,
    save_checkpoint,
    save_results,
)
from .browser import open_collector_browser

@dataclass
class CollectionResult:
    finished: bool
    files_saved: bool
    top_count: int
    reason: str
    category_label: str = ""

    @property
    def exit_code(self):
        return 0 if self.finished and self.files_saved and self.top_count > 0 else 1


@dataclass
class BatchProgress:
    goal: int
    count: int = 0


def run_collection(requested_category_id=None):
    if input("ยืนยันว่าได้รับอนุญาตให้เก็บข้อมูล (y/n): ").strip().lower() != "y":
        return None
    # Default: the main category only. --category-id can still pick a subcategory.
    requested_category_id = requested_category_id or MOBILE_TABLET_CATEGORY_ID
    targets = [entry for entry in MOBILE_TARGETS if entry[0] == requested_category_id]
    batch = BatchProgress(goal=TOP_PER_CATEGORY * len(targets))
    raw_all = []
    selected_rows = {label: [] for _, label, _ in targets}
    statuses = []
    finished = True

    for category_id, label, url in targets:
        category_rows = []
        try:
            result = main(category_id, label, url, raw_rows=category_rows, batch=batch,
                          run_id=f"{RUN_ID}_{category_id}")
        except Exception:
            traceback.print_exc()
            result = CollectionResult(False, False, 0, "บันทึกผลหมวดไม่สำเร็จ", label)
        raw_all.extend(category_rows)
        unique_rows = [merge_product_group(rows)[1] for rows in group_products(category_rows).values()]
        selected_rows[label] = build_top_rows(category_rows, unique_rows).get(label, [])
        statuses.append(f"{label} {len(selected_rows[label])}/{TOP_PER_CATEGORY} • {result.reason}")
        if not result.finished or not result.files_saved:
            finished = False
            break

    reason = " | ".join(statuses)
    raw_path, filtered_path, raw_saved, filtered_saved = save_results(
        raw_all, f"{RUN_ID}_combined", reason, selected_rows_by_category=selected_rows
    )
    total = sum(map(len, selected_rows.values()))
    print(f"ผลรวม {total}/{batch.goal} รายการ", flush=True)
    if filtered_saved:
        print(f"ไฟล์ผลรวม: {filtered_path}", flush=True)
    if raw_saved:
        print(f"ไฟล์ข้อมูลดิบรวม: {raw_path}", flush=True)
    return CollectionResult(finished and total == batch.goal, raw_saved and filtered_saved, total, reason,
                            targets[0][1])


def main(category_id, category_label, category_url, *, raw_rows, batch, run_id):

    print("=" * 60)

    print(f"Shopee Bestsellers Top {TOP_PER_CATEGORY} — Mobile and Tablets")

    print("Python + Semi-Automated Selenium")

    print("Product Details + Main Image URL")

    print("Brand Inference + Category")

    print(f"TOP {TOP_PER_CATEGORY}: เฉพาะสินค้ามือ 1 ในแท็บสินค้าขายดีของหมวด {category_label}")
    print(f"เก็บชุดละ {PRODUCTS_PER_BATCH} รายการ พัก {BATCH_PAUSE_SECONDS // 60} นาทีระหว่างชุด")

    print("NO IMAGE DOWNLOAD")

    print("=" * 60)

    opened_products = set()
    confirmed_count = 0

    completed_pages = set()

    driver = None

    page_number = 1

    reason = "จบการทำงาน"
    collection_finished = False

    checkpoint_path = OUTPUT_DIR / (

        f"mobile_bestsellers_checkpoint_no_dedup_{run_id}.json"

    )

    def checkpoint():

        save_checkpoint(

            raw_rows,

            checkpoint_path

        )

    def save_excel_callback(reason="กำลังเก็บข้อมูล"):
        checkpoint()
        save_results(raw_rows, run_id, reason)

    def after_product(row):
        nonlocal confirmed_count
        if not is_confirmed_new(row):
            return
        confirmed_count += 1
        batch.count += 1
        if batch.count < batch.goal and batch.count % PRODUCTS_PER_BATCH == 0:
            minutes = BATCH_PAUSE_SECONDS // 60
            message = f"เก็บสินค้ามือ 1 รวม {batch.count}/{batch.goal} รายการ พัก {minutes} นาที"
            save_excel_callback(message)
            print(f"[BATCH PAUSE] {message}", flush=True)
            sleep(BATCH_PAUSE_SECONDS)
            print("[BATCH RESUME] เริ่มเก็บรายการถัดไป", flush=True)

    try:

        print(

            "\nกำลังเปิด Chrome...",

            flush=True

        )

        driver = open_collector_browser()
        driver.get(category_url)

        main_page = ensure_access(driver)
        root_url = clean_category_url(main_page["url"])
        expected_ids = (
            (MOBILE_TABLET_CATEGORY_ID,) if category_id == MOBILE_TABLET_CATEGORY_ID
            else (MOBILE_TABLET_CATEGORY_ID, category_id)
        )
        if category_ids(root_url) != expected_ids:
            # Shopee can return to its home page after a manual sign-in.
            driver.get(category_url)
            root_url = clean_category_url(ensure_access(driver)["url"])
            if category_ids(root_url) != expected_ids:
                raise StopCollection(f"ยังยืนยันหน้าหมวด {category_label} ไม่ได้: {category_url}")
        source_url = root_url
        source_category = category_label
        print(f"\n===== หมวด: {source_category} =====", flush=True)
        current_url = driver.current_url
        current_page = parse_qs(urlsplit(current_url).query).get("page", ["0"])
        if clean_category_url(current_url) != source_url or current_page != ["0"]:
            driver.get(source_url)
        ensure_access(driver, source_url)
        manual_sort = select_bestseller_sort(driver, source_url)
        completed_pages = set()
        page_number = 1
        while True:

            page = ensure_access(driver)

            signature = (

                page["url"],

                page["active_page"]

            )

            if signature in completed_pages:

                reason = (
                    "พบหน้าผลการค้นหาเดิมซ้ำ"
                )

                break

            completed_pages.add(signature)

            print("\n" + "=" * 60)

            print(

                f"กำลังรวบรวมลิงก์หน้า "
                f"{page_number}",

                flush=True

            )

            print("=" * 60)

            page, page_rows, reached_bottom = (

                collect_page_links(

                    driver,

                    raw_rows,

                    page_number,

                    checkpoint,
                    source_category,
                    manual_sort

                )

            )

            if not page_rows:

                reason = (

                    f"ไม่พบสินค้าในหน้า "
                    f"{page_number}"

                )

                break

            print(

                "\nจำนวนสินค้าในหน้านี้:",

                len(page_rows)

            )

            print(

                "มีราคาจากหน้าค้นหา:",

                sum(

                    bool(row["listing_price"])

                    for row in page_rows

                )

            )

            print(

                "มีลิงก์รูปจากหน้าค้นหา:",

                sum(

                    bool(row["listing_main_image_url"])

                    for row in page_rows

                )

            )

            save_excel_callback()

            print(

                f"\nเก็บข้อมูลหน้า "
                f"{page_number} เรียบร้อย"

            )

            print(

                "จำนวนข้อมูลทั้งหมด:",

                len(raw_rows)

            )

            process_products(
                driver, ranked_detail_candidates(raw_rows),
                checkpoint, save_excel_callback, opened_products,
                on_product_finished=after_product,
            )
            if confirmed_count >= TOP_PER_CATEGORY:
                reason = f"เก็บสินค้ามือ 1 ครบ {TOP_PER_CATEGORY} รายการในหมวด {category_label}"
                break

            if not reached_bottom:

                reason = (

                    "เลื่อนถึงขีดจำกัดก่อนท้ายหน้า"

                )

                break

            previous = ensure_access(driver)

            if not click_next_page(driver):

                reason = (

                    "ถึงหน้าสุดท้ายหรือ"
                    "ไม่พบปุ่มหน้าถัดไป"

                )

                break

            print(

                f"กำลังเปิดหน้า "
                f"{page_number + 1}...",

                flush=True

            )

            next_page = wait_for_next_page(

                driver,

                previous,
                manual_sort

            )

            if next_page is None:

                reason = (

                    "ไม่พบผลการค้นหาหน้าใหม่"

                )

                break

            page_number += 1

        collection_finished = True
        reason = f"จบการเก็บหมวด {category_label}: {reason}"

    except StopCollection as error:

        reason = str(error)

        print(

            "\nหยุดการทำงาน:",

            reason

        )

    except KeyboardInterrupt:

        reason = "ผู้ใช้กด Ctrl+C"

        print("\nกำลังบันทึกข้อมูล...")

    except TimeoutException:

        reason = (

            "เว็บไซต์โหลดเกินเวลาที่กำหนด"

        )

    except WebDriverException as error:

        reason = (

            "Selenium หรือ Chrome ไม่ตอบสนอง"

        )

        print(error)

        traceback.print_exc()

    except Exception as error:

        reason = f"เกิดข้อผิดพลาด: {error}"

        traceback.print_exc()

    finally:

        try:

            checkpoint()

            (

                raw_path,

                filtered_path,

                raw_saved,

                filtered_saved

            ) = save_results(

                raw_rows,

                run_id,

                reason

            )

            print("\n" + "=" * 60)

            print("ผลการเก็บข้อมูล")

            print("=" * 60)

            print(

                "Raw:",

                len(raw_rows)

            )

            for label, field in (

                ("มีชื่อสินค้า", "name"),

                ("มีราคาสินค้า", "price"),

                ("มีคำอธิบาย", "description"),

                ("มี Main Image URL", "main_image_url"),

                ("มี Brand", "brand"),

                ("มี Category", "category")

            ):

                count = sum(

                    bool(row.get(field))

                    for row in raw_rows

                )

                print(

                    f"{label}: "

                    f"{count}/{len(raw_rows)}"

                )

            print(

                "Brand จาก Product Name:",

                sum(

                    row.get("brand_source")

                    == "Product Name (inferred)"

                    for row in raw_rows

                )

            )

            print(

                "ข้อมูลครบทุกช่อง:",

                sum(

                    row["status"] == "Complete"

                    for row in raw_rows

                )

            )

            print(

                "สินค้าทุกแบรนด์รวมรายการซ้ำ:",

                sum(

                    row["classification"]

                    == "Category Product"

                    for row in raw_rows

                )

            )

            print(

                "สถานะ:",

                reason

            )

            print("\nRAW FILE:")

            print(

                raw_path

                if raw_saved

                else "บันทึกไม่สำเร็จ"

            )

            print("\nFILTERED FILE:")

            print(

                filtered_path

                if filtered_saved

                else "บันทึกไม่สำเร็จ"

            )

            print("\nCHECKPOINT:")

            print(checkpoint_path)

            if DEBUG_DIR.exists():

                print("\nDEBUG FOLDER:")

                print(DEBUG_DIR)

        finally:

            if driver is not None:

                try:

                    driver.quit()

                except WebDriverException:

                    pass

        print("\nจบการทำงานของโปรแกรม")

    unique_rows = [merge_product_group(group)[1] for group in group_products(raw_rows).values()]
    top_count = sum(map(len, build_top_rows(raw_rows, unique_rows).values()))
    return CollectionResult(collection_finished, raw_saved and filtered_saved, top_count, reason, category_label)
