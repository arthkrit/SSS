"""Listing pages, pagination, category URLs and bestseller sort."""

from collections import Counter
from time import sleep, monotonic
from urllib.parse import urlsplit, parse_qs
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, StaleElementReferenceException, ElementClickInterceptedException

from .config import (
    BOTTOM_CHECKS,
    MAX_SCROLLS_PER_PAGE,
    NEXT_SELECTORS,
    PAGE_TIMEOUT,
    SAVE_EVERY,
    SCROLL_PAUSE,
    StopCollection,
)
from .text_utils import category_ids
from .page_access import (
    FIND_BESTSELLER_CONTROL_JS,
    ensure_access,
    read_page,
    stop_reason,
)
from .product_detail import create_row, inspect_product

# ==========================================================
# 23. AUTO SCROLL
# ไม่ตัดสินค้าซ้ำ
# ==========================================================

def collect_page_links(
    driver,
    raw_rows,
    page_number,
    checkpoint,
    source_category,
    manual_sort=False
):

    page = ensure_access(driver)
    listing_url = page["url"]

    start_index = len(raw_rows)

    observed_counts = Counter()

    rows_by_url = {}

    bottom_checks = 0

    for scroll in range(MAX_SCROLLS_PER_PAGE):
        if not bestseller_sort_valid(page, listing_url, manual_sort):
            raise StopCollection(f"หลุดจากแท็บสินค้าขายดีของหมวด {source_category}")

        current_counts = Counter()

        added = 0

        changed = False

        for item in page["product_links"]:

            url = item["url"]

            current_counts[url] += 1

            occurrence = current_counts[url]

            # ป้องกันการนับ DOM เดิมซ้ำ
            # ไม่ใช่การตัดซ้ำด้วย Shop ID + Item ID

            if occurrence > observed_counts[url]:

                row = create_row(

                    item,

                    page["url"],

                    page_number

                )

                row["source_category"] = source_category
                row["sort_mode"] = "bestseller"
                raw_rows.append(row)

                rows_by_url.setdefault(
                    url, []
                ).append(row)

                added += 1

                changed = True

            else:

                existing = rows_by_url.get(
                    url, []
                )

                if occurrence <= len(existing):

                    row = existing[occurrence - 1]

                    if row.get("sold_count") is None and item.get("sold_count") is not None:
                        row["sold_count"] = item["sold_count"]
                        row["sold_label"] = item["sold_label"]
                        changed = True

                    # เติมราคาที่โหลดภายหลัง

                    if (

                        not row["listing_price"]

                        and item.get("listing_price")

                    ):

                        row["listing_price"] = (
                            item["listing_price"]
                        )

                        row["price"] = (
                            item["listing_price"]
                        )

                        row["price_source"] = (
                            "Listing Page"
                        )

                        changed = True

                    # เติมลิงก์รูปภาพที่โหลดภายหลัง

                    if (

                        not row["listing_main_image_url"]

                        and item.get("listing_main_image_url")

                    ):

                        row["listing_main_image_url"] = (
                            item["listing_main_image_url"]
                        )

                        row["main_image_url"] = (
                            item["listing_main_image_url"]
                        )

                        row["image_source"] = (
                            "Listing Page"
                        )

                        changed = True

        observed_counts |= current_counts

        if changed:

            checkpoint()

        print(

            f"หน้า {page_number} | "

            f"Scroll {scroll + 1} | "

            f"เพิ่ม {added} | "

            f"Raw {len(raw_rows)}",

            flush=True

        )

        if page["at_bottom"] and added == 0:

            bottom_checks += 1

        else:

            bottom_checks = 0

        if bottom_checks >= BOTTOM_CHECKS:

            return (

                page,

                raw_rows[start_index:],

                True

            )

        driver.execute_script("""

            window.scrollBy(

                0,

                Math.floor(
                    window.innerHeight * 0.85
                )

            );

        """)

        sleep(SCROLL_PAUSE)

        page = ensure_access(driver, listing_url)

    return (

        page,

        raw_rows[start_index:],

        False

    )


def process_products(
    driver,
    page_rows,
    checkpoint,
    save_excel_callback,
    opened_products,
    *,
    on_product_finished=None,
):

    listing_handle = driver.current_window_handle
    listing_url = driver.current_url

    checked = 0

    for row in page_rows:

        key = (row["shop_id"], row["item_id"])
        if key in opened_products:
            continue

        ensure_access(driver, listing_url)
        checked += 1

        print("\n" + "-" * 60)

        print(
            f"กำลังอ่านสินค้าลำดับที่ {checked}",
            flush=True
        )

        print(row["url"])

        detail_handle = None

        try:

            driver.switch_to.new_window("tab")

            detail_handle = (
                driver.current_window_handle
            )

            inspect_product(driver, row)

            opened_products.add(key)
            checkpoint()

            print(

                "ชื่อสินค้า:",

                row["name"] or "ไม่พบ"

            )

            print(

                "ราคา:",

                row["price"] or "ไม่พบ"

            )

            print(

                "Price Source:",

                row["price_source"] or "ไม่พบ"

            )

            print(

                "คำอธิบาย:",

                len(row["description"]),

                "ตัวอักษร"

            )

            print(

                "Brand:",

                row["brand"] or "ไม่พบ"

            )

            print(

                "Brand Source:",

                row["brand_source"] or "ไม่พบ"

            )

            print(

                "Category:",

                row["category"] or "ไม่พบ"

            )

            print(

                "Category Source:",

                row["category_source"] or "ไม่พบ"

            )

            stock_count = row.get("stock_count")
            print("Stock Count:", stock_count if stock_count is not None else "ไม่แสดง")
            print("Stock Availability:", row.get("stock_status", "ไม่แสดง"))
            print("Main Image URL:", row["main_image_url"] or "ไม่พบ")
            print("Image Source:", row["image_source"] or "ไม่พบ")

            print(

                "Classification:",

                row["classification"]

            )

            print(

                "Status:",

                row["status"]

            )

            if checked % SAVE_EVERY == 0:

                save_excel_callback()

        finally:

            if detail_handle:

                if detail_handle in driver.window_handles:

                    driver.switch_to.window(
                        detail_handle
                    )

                    driver.close()

            if listing_handle in driver.window_handles:

                driver.switch_to.window(
                    listing_handle
                )

        if on_product_finished is not None:
            on_product_finished(row)


# ==========================================================
# 25. CLICK NEXT PAGE
# ==========================================================

def click_next_page(driver):

    previous_url = driver.current_url
    ensure_access(driver, previous_url)

    for selector in NEXT_SELECTORS:

        buttons = driver.find_elements(

            By.CSS_SELECTOR,

            selector

        )

        for button in buttons:

            try:

                if not button.is_displayed():

                    continue

                if not button.is_enabled():

                    continue

                classes = (

                    button.get_attribute("class")

                    or ""

                ).lower()

                aria_disabled = button.get_attribute(
                    "aria-disabled"
                )

                if (

                    aria_disabled == "true"

                    or "disabled" in classes

                ):

                    continue

                button.click()

                return True

            except (

                StaleElementReferenceException,

                ElementClickInterceptedException

            ):
                if stop_reason(read_page(driver)):
                    ensure_access(driver, previous_url)
                    # Reacquire elements after the user solves the challenge.
                    return click_next_page(driver)
                continue

    # A challenge may have appeared after the initial check.
    if stop_reason(read_page(driver)):
        ensure_access(driver, previous_url)
        return click_next_page(driver)
    return False


# ==========================================================
# 26. WAIT FOR NEXT PAGE
# ==========================================================

def wait_for_next_page(driver, previous, manual_sort=False):

    previous_links = [

        item["url"]

        for item in previous["product_links"]

    ]

    def changed(browser):

        current = ensure_access(browser)
        if not bestseller_sort_valid(current, previous["url"], manual_sort):
            return False

        current_links = [

            item["url"]

            for item in current["product_links"]

        ]

        navigation_changed = (

            current["url"] != previous["url"]

            or current["active_page"]
            != previous["active_page"]

        )

        if not current_links:

            return False

        if (

            navigation_changed

            and current_links != previous_links

        ):

            return current

        return False

    deadline = monotonic() + PAGE_TIMEOUT
    while monotonic() < deadline:
        started = monotonic()
        result = changed(driver)
        if result:
            return result
        # Manual verification time must not consume the navigation timeout.
        elapsed = monotonic() - started
        if elapsed > 2:
            deadline += elapsed
        sleep(0.5)
    return None


def bestseller_sort_valid(page, expected_url, manual_sort):
    if category_ids(page["url"]) != category_ids(expected_url) or page.get("other_sort_selected"):
        return False
    if page["bestseller_selected"]:
        return True
    if manual_sort:
        actual = parse_qs(urlsplit(page["url"]).query)
        expected = parse_qs(urlsplit(expected_url).query)
        return all(actual.get(key) == expected.get(key) for key in ("sortBy", "sort_by", "sort", "order"))
    return False


def print_listing_counts(page):
    print(f"ปุ่มสินค้าขายดีที่ตรวจพบ: {'พบ' if page.get('bestseller_control_found') else 'ไม่พบ'}"
          f" | ลิงก์บนหน้า: {page.get('anchor_count', 0)}"
          f" | ลิงก์สินค้าที่รู้จัก: {page.get('recognized_link_count', 0)}"
          f" | รายการในหมวดที่อ่านได้: {len(page['product_links'])}")


def select_bestseller_sort(driver, category_url):
    """Return True when the user confirms a tab the page cannot verify."""
    clicked_at = None
    last_page = None

    def bestseller_ready(browser):
        nonlocal clicked_at, last_page
        page = ensure_access(browser)
        last_page = page
        if category_ids(page["url"]) != category_ids(category_url):
            return False
        if page["bestseller_selected"]:
            return bool(page["product_links"] and
                        (clicked_at is None or monotonic() - clicked_at >= 2))
        if clicked_at is None and page.get("bestseller_control_found"):
            control = browser.execute_script(FIND_BESTSELLER_CONTROL_JS + "return findBestsellerControl();")
            if control is not None:
                try:
                    control.click()
                except (StaleElementReferenceException, ElementClickInterceptedException):
                    return False
                clicked_at = monotonic()
        return False

    try:
        WebDriverWait(driver, PAGE_TIMEOUT).until(bestseller_ready)
        return False
    except TimeoutException:
        if last_page is not None:
            print_listing_counts(last_page)

    print("กรุณาเลือกแท็บ สินค้าขายดี ของหมวดนี้ใน Chrome และรอให้การ์ดสินค้าแสดง")
    if input("เมื่อแท็บสินค้าขายดีถูกเลือกแล้ว ให้พิมพ์ y แล้วกด Enter (หรือกด Enter เพื่อหยุด): ").strip().lower() != "y":
        raise StopCollection("หยุดตามที่ผู้ใช้เลือกก่อนเก็บรายการสินค้าขายดี")

    def manually_confirmed(browser):
        nonlocal last_page
        page = ensure_access(browser)
        last_page = page
        return (category_ids(page["url"]) == category_ids(category_url)
                and bool(page["product_links"]) and not page.get("other_sort_selected"))

    try:
        WebDriverWait(driver, PAGE_TIMEOUT).until(manually_confirmed)
    except TimeoutException as error:
        if last_page is not None:
            print_listing_counts(last_page)
        raise StopCollection(f"ยังอ่านการ์ดสินค้าในแท็บสินค้าขายดีไม่ได้: {category_url}") from error
    return True
