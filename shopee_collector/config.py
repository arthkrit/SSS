"""Configuration constants, selectors and patterns."""

import re
from datetime import datetime
from pathlib import Path
from uuid import uuid4

# ==========================================================
# 1. CONFIGURATION
# ==========================================================

# Project folder (parent of this package), so output and the Chrome profile stay where they were.
BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_DIR = BASE_DIR / "shopee_mobile_bestsellers_output"
CHROME_PROFILE = BASE_DIR / "shopee_schedule_chrome_profile"
TELEGRAM_SERVICE = "Shopee Top 50 Telegram"
TELEGRAM_ACCOUNT = "collector"

TOP_PER_CATEGORY = 10
PRODUCTS_PER_BATCH = 15
BATCH_PAUSE_SECONDS = 5 * 60

MOBILE_TABLET_CATEGORY_ID = "11044951"
MOBILE_TABLET_CATEGORY_URL = "https://shopee.co.th/มือถือ-และ-แท็บเล็ต-cat.11044951"
MOBILE_TARGETS = (
    (MOBILE_TABLET_CATEGORY_ID, "มือถือและแท็บเล็ต", MOBILE_TABLET_CATEGORY_URL),
    ("11045117", "โทรศัพท์มือถือ", "https://shopee.co.th/โทรศัพท์มือถือ-cat.11044951.11045117"),
    ("11045118", "แท็บเล็ต", "https://shopee.co.th/แท็บเล็ต-cat.11044951.11045118"),
)


OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

RUN_ID = (
    datetime.now().strftime("%Y%m%d_%H%M%S")
    + "_"
    + uuid4().hex[:6]
)

DEBUG_DIR = OUTPUT_DIR / "debug" / RUN_ID

PAGE_TIMEOUT = 20

# Product detail readiness (seconds); listing timeout is unchanged.
PRODUCT_MIN_WAIT = 10.0
PRODUCT_READY_TIMEOUT = 60.0
PRODUCT_POLL_INTERVAL = 1.5
PRODUCT_STABLE_CHECKS = 2
SCROLL_PAUSE = 2
BOTTOM_CHECKS = 5
MAX_SCROLLS_PER_PAGE = 300
SAVE_EVERY = 10
MAX_DEBUG_FILES = 3

SHOPEE_HOSTS = {
    "shopee.co.th",
    "www.shopee.co.th"
}

BLOCK_MESSAGES = (
    "access blocked",
    "access denied",
    "too many requests",
    "verify you are human",
    "verify that you are human",
    "ยืนยันว่าคุณไม่ใช่หุ่นยนต์",
    "กรุณายืนยันตัวตนเพื่อดำเนินการต่อ",
    "เข้าสู่ระบบเพื่อดูสินค้าเพิ่มเติม"
)

NEXT_SELECTORS = (
    ".shopee-page-controller .shopee-icon-button--right",
    ".shopee-mini-page-controller__next-btn",
    'button[aria-label="หน้าถัดไป"]',
    'button[aria-label="Next page" i]',
    'a[rel="next"]'
)

PRICE_SELECTORS = (
    '[itemprop="price"]',
    '[data-testid="product-price"]',
    '[class*="product-price"]',
    '[class*="current-price"]',
    '[class*="sale-price"]',
    '[class*="price-main"]'
)

IMAGE_SELECTORS = (
    '[itemprop="image"]',
    '[data-testid="product-image"] img',
    '[class*="product-image"] img',
    '[class*="product-gallery"] img',
    '[class*="product-carousel"] img'
)

MODEL_PATTERN = re.compile(
    r"(?:iphone|ไอโฟน)\s*"
    r"(?:\d{1,2}|x(?:s|r)?|se|air)",
    re.IGNORECASE
)

APPLE_PATTERN = re.compile(
    r"\bapple\b|\biphone\b|"
    r"ไอโฟน|แอปเปิล|แอปเปิ้ล",
    re.IGNORECASE
)

ACCESSORY_PATTERN = re.compile(
    r"เคส|case\b|ฟิล์ม|"
    r"สายชาร์จ|หัวชาร์จ|charger\b|"
    r"อะไหล่|แบตเตอรี่|battery\b|"
    r"กระจกกันรอย|เมนบอร์ด|"
    r"กล่องเปล่า|เครื่องจำลอง|"
    r"dummy|รับซ่อม|ค่ามัดจำ|เงินดาวน์",
    re.IGNORECASE
)

# Listings that are not a working device (empty box, display dummy, deposit).
# Matched on the product name only; such rows go to the Excluded sheet, never the Top list.
# Words such as "full box" or "แถมเคส" describe a real phone and are not matched.
NOT_DEVICE_PATTERN = re.compile(
    r"not\s*for\s*sale|box\s*only|empty\s*box|"
    r"กล่องเปล่า|เฉพาะกล่อง|ขายแต่กล่อง|"
    r"เครื่องจำลอง|เครื่องโชว์|โมเดลจำลอง|\bdummy\b|"
    r"ค่ามัดจำ|เงินดาวน์|รับซ่อม",
    re.IGNORECASE
)

PRICE_PATTERN = re.compile(
    r"฿\s*[\d,]+(?:\.\d+)?"
    r"(?:\s*[-–]\s*฿?\s*[\d,]+(?:\.\d+)?)?"
)

REQUIRED_FIELDS = (
    "name",
    "price",
    "description",
    "main_image_url",
    "brand",
    "category"
)


CORE_FIELDS = tuple(field for field in REQUIRED_FIELDS if field != "brand")
FIELD_SOURCES = {
    "price": "price_source",
    "main_image_url": "image_source",
    "brand": "brand_source",
    "category": "category_source",
}


class StopCollection(Exception):
    pass
