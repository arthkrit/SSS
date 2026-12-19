"""Product rows, detail extraction and condition checks."""

import re
from time import sleep, monotonic
from uuid import uuid4
from bs4 import BeautifulSoup
from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException,
    StaleElementReferenceException,
    ElementClickInterceptedException,
    JavascriptException,
)

from .config import (
    DEBUG_DIR,
    FIELD_SOURCES,
    MAX_DEBUG_FILES,
    PRODUCT_MIN_WAIT,
    PRODUCT_POLL_INTERVAL,
    PRODUCT_READY_TIMEOUT,
    PRODUCT_STABLE_CHECKS,
    REQUIRED_FIELDS,
)
from .text_utils import (
    classify_product,
    clean_text,
    now,
    product_key,
)
from .sold_stock import (
    STOCK_KEYS,
    read_detail_sold,
    read_stock,
    read_variant_stocks,
)
from .page_access import ProductPageIssue, check_product_unavailable, ensure_access
from .product_parse import (
    read_brand_category,
    read_description,
    read_main_image_url,
    read_name,
    read_price,
    read_product_json,
)

# ==========================================================
# 19. CREATE PRODUCT ROW
# ==========================================================

def create_row(item, source_url, page_number):

    shop_id = item["shop_id"]

    item_id = item["item_id"]

    listing_price = item.get(
        "listing_price", ""
    )

    listing_main_image = item.get(
        "listing_main_image_url", ""
    )

    return {

        "name": item.get("listing_title", ""),

        "url": (
            "https://shopee.co.th/product/"
            f"{shop_id}/{item_id}"
        ),

        "original_url": item["url"],

        "price": listing_price,

        "price_source": (
            "Listing Page"
            if listing_price else ""
        ),

        "description": "",

        "main_image_url": listing_main_image,

        "image_source": (
            "Listing Page"
            if listing_main_image else ""
        ),

        "sold_count": item.get("sold_count"),
        "sold_label": item.get("sold_label", ""),

        "listing_price": listing_price,

        "listing_main_image_url": listing_main_image,

        "shop_id": shop_id,

        "item_id": item_id,

        "brand": "",

        "category": "",

        "brand_source": "",

        "category_source": "",

        "page": page_number,

        "source_url": source_url,

        "classification": "Review",

        "status": "Link collected",

        "datetime": now()

    }


# ==========================================================
# 20. DATA STATUS
# ==========================================================

def update_status(row):

    missing = [

        field

        for field in REQUIRED_FIELDS

        if not row.get(field)

    ]

    row["status"] = (

        "Missing: " + ", ".join(missing)

        if missing

        else "Complete"

    )


# ==========================================================
# 21. DEBUG
# ==========================================================

def save_debug(driver, row):

    if all(
        row.get(field)
        for field in REQUIRED_FIELDS
    ):

        return

    DEBUG_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    existing = list(
        DEBUG_DIR.glob("debug_product_*.html")
    )

    if len(existing) >= MAX_DEBUG_FILES:

        return

    filename = (

        f"debug_product_"

        f"{row['shop_id']}_"

        f"{row['item_id']}_"

        f"{uuid4().hex[:6]}.html"

    )

    html_path = DEBUG_DIR / filename

    try:

        debug_soup = BeautifulSoup(

            driver.page_source,

            "html.parser"

        )

        for element in debug_soup.select(
            "script, input, textarea"
        ):

            element.decompose()

        html_path.write_text(

            str(debug_soup),

            encoding="utf-8"

        )

        print(
            "DEBUG HTML:",
            html_path
        )

    except (OSError, WebDriverException) as error:

        print(
            "[DEBUG WARNING]",
            error
        )


# ==========================================================
# 22. EXTRACT PRODUCT DETAILS
# ==========================================================

def wait_for_product_details(driver, row, expected):
    """Wait for core fields, then read the requested product fields."""
    started = monotonic()
    deadline = started + PRODUCT_READY_TIMEOUT
    last_signature = None
    stable_count = 0
    missing = ["name", "price", "description", "main_image_url", "category"]
    print("[WAIT] รอหน้าสินค้าโหลดข้อมูล...", flush=True)

    while True:
        page = ensure_access(driver, row["original_url"])
        if page.get("resumed"):
            started = monotonic()
            deadline = started + PRODUCT_READY_TIMEOUT
            last_signature = None
            stable_count = 0

        check_product_unavailable(page, expected)
        if product_key(page["url"]) == expected:
            state = driver.execute_script("return document.readyState")
            if state in {"interactive", "complete"}:
                soup = BeautifulSoup(driver.page_source, "html.parser")
                product = read_product_json(soup)
                name = read_name(product, soup)
                price, _ = read_price(driver, product, soup, {})
                description = read_description(product, soup)
                main_image, _ = read_main_image_url(driver, product, soup, {})
                _, category, _, _, _ = read_brand_category(
                    driver, product, soup, name
                )
                if clean_text(name).casefold() in {
                    "shopee", "shopee thailand", "shopee thailand | ช้อปปี้"
                }:
                    name = ""
                fields = {
                    "name": name, "price": price, "description": description,
                    "main_image_url": main_image, "category": category,
                }
                missing = [k for k, value in fields.items() if not value]
                signature = (name, price, description, main_image, category)
                if not missing:
                    stable_count = stable_count + 1 if signature == last_signature else 1
                    last_signature = signature
                    if (stable_count >= PRODUCT_STABLE_CHECKS
                            and monotonic() - started >= PRODUCT_MIN_WAIT
                            and monotonic() <= deadline):
                        print("[READY] ข้อมูลหลักพร้อมและคงที่ "
                              f"({monotonic() - started:.1f} วินาที)", flush=True)
                        return True
                else:
                    last_signature = None
                    stable_count = 0
            else:
                stable_count = 0
                last_signature = None
                missing = ["document ยังโหลดอยู่"]
        else:
            stable_count = 0
            last_signature = None
            missing = ["หน้าสินค้าไม่ตรงกับ URL"]

        remaining = deadline - monotonic()
        if remaining <= 0:
            print("[WAIT TIMEOUT] รอครบกำหนดแล้ว — "
                  + ("ยังขาด: " + ", ".join(missing) if missing
                     else "ข้อมูลยังไม่คงที่")
                  + " | อ่านข้อมูลที่มีและบันทึกสถานะตามจริง", flush=True)
            return False
        sleep(min(PRODUCT_POLL_INTERVAL, remaining))


NEW_TITLE = re.compile(
    r"มือ\s*(?:1(?![0-9])|หนึ่ง)|เครื่องใหม่"
    r"|สินค้าใหม่\s*100\s*%|\bbrand new\b",
    re.I,
)
NEW_DESCRIPTION = re.compile(
    r"(?:สภาพ(?:สินค้า|เครื่อง)?\s*[:：]\s*(?:ใหม่|มือ\s*(?:1(?![0-9])|หนึ่ง)|new\b)"
    r"|(?:สินค้า|ตัวเครื่อง|เครื่องนี้)\s*(?:เป็น|สภาพ)\s*(?:เครื่องใหม่|มือ\s*(?:1(?![0-9])|หนึ่ง))"
    r"|สินค้าใหม่\s*100\s*%|\bcondition\s*[:：]\s*(?:new|brand new)\b)",
    re.I,
)
NON_NEW_TEXT = re.compile(
    r"มือ\s*(?:2(?![0-9])|สอง)|เครื่อง(?:โชว์|สาธิต|รีเฟอร์บิช|ปรับสภาพ)"
    r"|(?:ไม่ใช่|เหมือน|เทียบเท่า)\s*(?:สินค้า)?(?:เครื่องใหม่|มือ\s*(?:1(?![0-9])|หนึ่ง))"
    r"|\b(?:pre[- ]?owned|second[- ]?hand|refurbished|open[- ]box|renewed)\b",
    re.I,
)
NON_NEW_DESCRIPTION = re.compile(
    r"(?:สภาพ(?:สินค้า|เครื่อง)?\s*[:：]\s*(?:ใช้แล้ว|ผ่านการใช้งาน|used\b)"
    r"|(?:สินค้า|ตัวเครื่อง|เครื่องนี้)\s*(?:เป็น|เคย)\s*(?:สินค้าที่)?(?:ใช้แล้ว|ผ่านการใช้งาน)"
    r"|\bcondition\s*[:：]\s*used\b)",
    re.I,
)


def read_structured_conditions(product):
    conditions = []
    branches = [product]
    while branches:
        branch = branches.pop()
        if isinstance(branch, list):
            branches.extend(branch)
        elif isinstance(branch, dict):
            condition = branch.get("itemCondition")
            if isinstance(condition, dict):
                condition = condition.get("@id") or condition.get("name")
            if isinstance(condition, str):
                conditions.append(condition)
            branches.extend(branch[key] for key in ("offers", "hasVariant") if key in branch)
    return conditions


def product_condition(row):
    name = row.get("name") or ""
    description = row.get("description") or ""
    conditions = {
        re.split(r"[/#]", value.strip().casefold())[-1]
        for value in row.get("declared_conditions", [])
    }
    non_new = conditions & {"usedcondition", "refurbishedcondition", "damagedcondition", "used", "refurbished"}
    if non_new:
        return "มือ 2 หรือปรับสภาพ", "itemCondition: " + ", ".join(sorted(non_new))

    for pattern, value, source in (
        (NON_NEW_TEXT, name, "ชื่อสินค้า"),
        (NON_NEW_TEXT, description, "คำอธิบาย"),
        (NON_NEW_DESCRIPTION, description, "คำอธิบาย"),
    ):
        match = pattern.search(value)
        if match:
            return "ต้องตรวจสภาพ", f"{source}: {match.group()}"

    if conditions & {"newcondition", "new"}:
        return "มือ 1", "itemCondition: NewCondition"
    for pattern, value, source in (
        (NEW_TITLE, name, "ชื่อสินค้า"),
        (NEW_DESCRIPTION, description, "คำอธิบาย"),
    ):
        match = pattern.search(value)
        if match:
            # A negation immediately before a condition claim makes it ambiguous.
            before = value[max(0, match.start() - 12):match.start()]
            if re.search(r"(?:ไม่ใช่|ไม่เป็น|ไม่ใช่สินค้า|not)\s*$", before, re.I):
                return "ต้องตรวจสภาพ", f"{source}: {before.strip()} {match.group()}"
            return "มือ 1", f"{source}: {match.group()}"
    return "ไม่ระบุสภาพ", ""


def is_confirmed_new(row):
    return row.get("classification") == "Category Product" and product_condition(row)[0] == "มือ 1"


def extract_details(driver, row):

    expected = (

        row["shop_id"],

        row["item_id"]

    )

    wait_for_product_details(driver, row, expected)

    page = ensure_access(driver, row["original_url"])

    check_product_unavailable(page, expected)
    if product_key(page["url"]) != expected:
        raise ProductPageIssue("Review", "หน้าปลายทางไม่ตรงกับรหัสสินค้า")

    soup = BeautifulSoup(

        driver.page_source,

        "html.parser"

    )

    product = read_product_json(soup)
    row["declared_conditions"] = read_structured_conditions(product)

    # Name

    name = read_name(product, soup)

    if not name or clean_text(name).casefold() in {
        "shopee", "shopee thailand", "shopee thailand | ช้อปปี้"
    }:
        raise ProductPageIssue("Review", "ยังยืนยันชื่อสินค้าจากหน้าเว็บไม่ได้")
    row["name"] = name
    row["detail_sold_label"] = read_detail_sold(driver, name)
    for key in STOCK_KEYS:
        row.pop(key, None)

    # Price

    price, price_source = read_price(

        driver,

        product,

        soup,

        row

    )

    if price:

        row["price"] = price

        row["price_source"] = price_source

    # Description

    description = read_description(

        product,

        soup

    )

    if description:

        row["description"] = description

    # Main Image URL

    main_image, image_source = read_main_image_url(

        driver,

        product,

        soup,

        row

    )

    if main_image:

        row["main_image_url"] = main_image

        row["image_source"] = image_source

    # Brand and Category

    (

        brand,

        category,

        brand_source,

        category_source,

        brand_raw

    ) = read_brand_category(

        driver,

        product,

        soup,

        row["name"]

    )

    row["brand"] = brand
    row["brand_raw"] = brand_raw

    row["category"] = category

    row["brand_source"] = brand_source

    row["category_source"] = category_source

    # Stock: shown label first, then the quantity-box probe.
    # Runs after price is read because the probe changes the quantity box.
    try:
        row.update(read_stock(driver))
    except JavascriptException:
        row["stock_status"] = "อ่านสต็อกไม่ได้"

    # Per-option stock (clicks options, so it runs after price is read)
    try:
        variant_stock = read_variant_stocks(driver)
    except (JavascriptException, StaleElementReferenceException, ElementClickInterceptedException):
        variant_stock = {"stock_by_option": "อ่านสต็อกแยกตัวเลือกไม่ได้"}
    if variant_stock:
        row.update(variant_stock)

    # Classification

    row["classification"] = classify_product(

        row["name"],

        row["brand"],

        row["category"]

    )

    row["datetime"] = now()

    update_status(row)

    save_debug(driver, row)

    return row


# ==========================================================
# 24. PROCESS PRODUCT DETAILS
# ==========================================================

def inspect_product(driver, row, *, fill_only=False):
    """Read one product while preserving previous values on page errors."""
    url = row["original_url"]
    expected = (row["shop_id"], row["item_id"])
    candidate = dict(row)
    try:
        try:
            driver.get(url)
        except TimeoutException:
            # If the browser landed on an access denial, stop the whole run.
            page = ensure_access(driver, url)
            check_product_unavailable(page, expected)
            raise ProductPageIssue("Review", "หน้าสินค้าโหลดเกินเวลา")
        extract_details(driver, candidate)
        page = ensure_access(driver, url)
        check_product_unavailable(page, expected)
        if product_key(page["url"]) != expected:
            raise ProductPageIssue("Review", "หน้าปลายทางไม่ตรงกับรหัสสินค้า")
        # Do not treat listing fallback or a generic site title as verification.
        if not candidate.get("name") or clean_text(candidate["name"]).casefold() in {
            "shopee", "shopee thailand", "shopee thailand | ช้อปปี้"
        }:
            raise ProductPageIssue("Review", "ยังยืนยันชื่อสินค้าจากหน้าเว็บไม่ได้")
    except ProductPageIssue as issue:
        row["classification"] = issue.status
        row["status"] = ("Unavailable: " if issue.status == "Unavailable" else "Link review: ") + str(issue)
        row["datetime"] = now()
        print(row["status"], flush=True)
        return

    if fill_only:
        fill_blank_fields(row, candidate)
        row["classification"] = candidate["classification"]
        row["declared_conditions"] = candidate.get("declared_conditions", [])
        if candidate.get("brand_raw"):
            row["brand_raw"] = candidate["brand_raw"]
        if candidate.get("detail_sold_label"):
            row["detail_sold_label"] = candidate["detail_sold_label"]
        for key in STOCK_KEYS:
            if key in candidate:
                row[key] = candidate[key]
            else:
                row.pop(key, None)
        row["datetime"] = candidate["datetime"]
        update_status(row)
    else:
        row.update(candidate)


# ==========================================================
# 31. SAVE RAW / FILTERED
# ==========================================================

def fill_blank_fields(target, source):
    for field in REQUIRED_FIELDS:
        if not target.get(field) and source.get(field):
            target[field] = source[field]
            if field in FIELD_SOURCES:
                key = FIELD_SOURCES[field]
                target[key] = source.get(key, "")
