"""Build the Top 50 workbooks from bestseller pages the user saved by hand.

Works offline: it only reads files, and never opens Chrome or contacts Shopee.
"""

import email
import re

from datetime import datetime
from email import policy
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from .checkpoint import save_checkpoint
from .config import MAIN_CATEGORIES, OUTPUT_DIR, RUN_ID, TOP_PER_CATEGORY
from .excel_export import save_results
from .rows import create_row, top_listing_rows
from .sold import parse_listing_sold
from .urls import category_ids, first_valid_image, product_key


CARD_PRICE = re.compile(r"฿\s*[\d,]+(?:\.\d+)?(?:\s*[-–]\s*฿?\s*[\d,]+(?:\.\d+)?)?")
# "Webpage, Complete" replaces image URLs with local copies that keep Shopee's image ID.
IMAGE_ID = re.compile(r"[a-z]{2}-\d+-[a-z0-9]+-[a-z0-9]+", re.I)


def read_saved_file(path):
    """Return (original page URL, HTML) from an .mhtml or .html file saved by a browser."""
    data = path.read_bytes()
    if path.suffix.lower() in {".mhtml", ".mht"}:
        message = email.message_from_bytes(data, policy=policy.default)
        for part in message.walk():
            if part.get_content_type() == "text/html":
                url = message.get("Snapshot-Content-Location") or part.get("Content-Location") or ""
                # Long header values can be folded across lines.
                return re.sub(r"\s+", "", str(url)), part.get_payload(decode=True).decode("utf-8", "replace")
        return "", ""
    html = data.decode("utf-8", "replace")
    match = re.search(r"saved from url=\(\d+\)(\S+)", html[:5000])
    return (match.group(1) if match else ""), html


def is_card(tag):
    return ("shopee-search-item-result__item" in (tag.get("class") or [])
            or tag.get("data-sqe") == "item"
            or (tag.has_attr("data-itemid") and tag.has_attr("data-shopid"))
            or (tag.has_attr("data-item-id") and tag.has_attr("data-shop-id")))


def card_image(card, page_url):
    values = []
    for image in card.select("img"):
        for name in ("src", "data-src", "data-original"):
            value = image.get(name) or ""
            local = not urlsplit(value).scheme and not value.startswith("//")
            image_id = IMAGE_ID.match(re.split(r"[\\/]", value)[-1]) if local else None
            if image_id:
                values.append(f"https://down-th.img.susercontent.com/file/{image_id.group()}")
            elif not local or not value.startswith("."):
                values.append(value)
    return first_valid_image(values, page_url)


def parse_cards(html, page_url):
    """Read each product once, in page order; a card with a sold label wins."""
    items = {}
    for link in BeautifulSoup(html, "html.parser").select("a[href]"):
        url = urljoin(page_url, link["href"])
        key = product_key(url)
        if not key:
            continue
        card = link.find_parent(is_card) or link
        text = card.get_text("\n", strip=True)
        sold_count, sold_label = parse_listing_sold(text)
        prices = {re.sub(r"\s+", "", price) for price in CARD_PRICE.findall(text)}
        item = {
            "url": url, "shop_id": key[0], "item_id": key[1],
            "listing_title": card.get("title") or "", "listing_text": text,
            # Several different prices are ambiguous, so none is guessed.
            "listing_price": prices.pop() if len(prices) == 1 else "",
            "listing_main_image_url": card_image(card, page_url),
            "sold_count": sold_count, "sold_label": " ".join(sold_label.split()),
        }
        if key not in items:
            items[key] = item
        elif items[key]["sold_count"] is None and sold_count is not None:
            del items[key]
            items[key] = item
    return list(items.values())


def load_saved_page(path):
    """Return (category_id, page_number, rows); raise ValueError when unusable."""
    url, html = read_saved_file(path)
    ids = category_ids(url) if url else ()
    label = next((name for key, name, _ in MAIN_CATEGORIES if ids == (key,)), None)
    if label is None:
        raise ValueError("ไม่ใช่หน้าหมวดหลักของ Shopee หรือไฟล์ไม่ได้บันทึก URL ไว้")
    query = parse_qs(urlsplit(url).query)
    if query.get("sortBy") != ["sales"]:
        raise ValueError("ไม่ใช่แท็บสินค้าขายดี (URL ต้องมี sortBy=sales)")
    page = query.get("page", ["0"])[0]
    page_number = int(page) + 1 if page.isdecimal() else 1
    saved_at = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for item in parse_cards(html, url):
        row = create_row(item, url, page_number)
        row.update(source_category=label, sort_mode="bestseller", datetime=saved_at)
        rows.append(row)
    if not rows:
        raise ValueError("ไม่พบการ์ดสินค้าในไฟล์")
    return ids[0], page_number, rows


def import_saved_pages(folder):
    """Write one set of result files per category; return True if every file was usable."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = sorted((path for path in folder.iterdir()
                    if path.suffix.lower() in {".mhtml", ".mht", ".html", ".htm"}),
                   key=lambda path: path.stat().st_mtime)
    if not paths:
        print(f"ไม่พบไฟล์ .mhtml หรือ .html ใน {folder}")
        return False
    success = True
    categories = {}
    for path in paths:
        try:
            category_id, page_number, rows = load_saved_page(path)
        except (OSError, ValueError) as error:
            print(f"[ข้าม] {path.name}: {error}")
            success = False
            continue
        pages = categories.setdefault(category_id, {})
        if page_number in pages:
            print(f"[INFO] มีหน้า {page_number} ของหมวดนี้ซ้ำ ใช้ไฟล์ล่าสุด: {path.name}")
        pages[page_number] = rows
        print(f"[อ่านแล้ว] {path.name}: {len(rows)} สินค้า")

    for category_id, pages in categories.items():
        rows = [row for number in sorted(pages) for row in pages[number]]
        label = rows[0]["source_category"]
        top = top_listing_rows(rows)
        missing_pages = sorted(set(range(1, max(pages) + 1)) - set(pages))
        run_id = f"{category_id}_{RUN_ID}_saved"
        checkpoint = OUTPUT_DIR / f"main_bestsellers_checkpoint_no_dedup_{run_id}.json"
        save_checkpoint(rows, checkpoint)
        _, filtered, raw_ok, filtered_ok = save_results(rows, run_id, "อ่านจากหน้าที่ผู้ใช้บันทึกเอง")
        print(f"\n===== {label} =====")
        print(f"Top {TOP_PER_CATEGORY}: {len(top)} | มีราคา {sum(bool(row['price']) for row in top)}"
              f" | มีรูป {sum(bool(row['main_image_url']) for row in top)}")
        if missing_pages:
            print(f"[คำเตือน] ขาดหน้า {missing_pages} อันดับจึงไม่ถูกต้อง")
        if len(top) < TOP_PER_CATEGORY:
            print("[คำเตือน] ได้ไม่ครบ ให้เลื่อนจนสุดหน้าก่อนบันทึก หรือบันทึกหน้าถัดไปเพิ่ม")
        print("FILE:", filtered if filtered_ok else "บันทึกไม่สำเร็จ")
        success = success and raw_ok and filtered_ok and not missing_pages
    return success
