"""Text cleanup, product keys, brand inference and image URL helpers."""

import re
from datetime import datetime
from urllib.parse import (
    urlsplit,
    unquote,
    urljoin,
    urlunsplit,
)

from .config import ACCESSORY_PATTERN, NOT_DEVICE_PATTERN, SHOPEE_HOSTS

# ==========================================================
# 2. DATE AND TIME
# ==========================================================

def now():

    return datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )


# ==========================================================
# 3. CLEAN TEXT
# ==========================================================

def clean_text(value):

    if value is None:
        return ""

    if isinstance(value, dict):

        return clean_text(
            value.get("name", "")
        )

    if isinstance(value, list):

        return " > ".join(
            text
            for item in value
            if (text := clean_text(item))
        )

    return str(value).strip()


# ==========================================================
# 4. PRODUCT URL PARSER
# ใช้แยก ID เท่านั้น
# ไม่ใช้ตัดสินค้าซ้ำ
# ==========================================================

def product_key(url):

    try:

        parsed = urlsplit(url)

        if parsed.scheme not in {"http", "https"}:
            return None

        if parsed.hostname not in SHOPEE_HOSTS:
            return None

        path = unquote(parsed.path).rstrip("/")

        match = re.fullmatch(
            r"/product/(\d+)/(\d+)",
            path
        )

        if match is None:

            match = re.search(
                r"(?:-i\.|/i\.)(\d+)\.(\d+)$",
                path
            )

        return match.groups() if match else None

    except (ValueError, TypeError):

        return None


# ==========================================================
# 5. NORMALIZE BRAND
# ==========================================================

NO_BRAND_VALUES = {"", "no brand", "nobrand", "ไม่มีแบรนด์", "ไม่มียี่ห้อ", "อื่นๆ", "others", "other"}


def normalize_brand(brand):
    """Turn a page brand such as "Samsung(ซัมซุง)" into one spelling per brand."""
    brand = clean_text(brand)
    parts = [part.strip() for part in re.split(r"[()（）]", brand) if part.strip()]
    # "Samsung(ซัมซุง)" or "แอปเปิล(Apple)": keep the Latin-script name.
    latin = [part for part in parts if re.search(r"[A-Za-z]", part)]
    name = (latin or parts or [""])[0]
    if name.casefold().replace(" ", "") in NO_BRAND_VALUES:
        return ""
    for canonical, pattern in TITLE_BRAND_PATTERNS:
        if pattern.fullmatch(name) or canonical.casefold() == name.casefold():
            return canonical
    return name


# ==========================================================
# 6. BRAND INFERENCE
# วิเคราะห์แบรนด์จาก Category และ Product Name
# ==========================================================

TITLE_BRAND_PATTERNS = tuple(
    (brand, re.compile(pattern, re.I))
    for brand, pattern in (
        ("Apple", r"\b(?:apple|iphone|ipad)\b|ไอโฟน|ไอแพด|แอปเปิล|แอปเปิ้ล"),
        ("Samsung", r"\bsamsung(?:hero)?\b|ซัมซุง|\bgalaxy\s*(?:tab|[asmzf]\s*\d)"),
        ("Xiaomi", r"\b(?:xiaomi|redmi)\b|เสี่ยวหมี่|เรดมี"),
        ("POCO", r"\bpoco\b"),
        ("OPPO", r"\b[o0]ppo\b|ออปโป้"),
        ("vivo", r"\bvivo\b|วีโว่"),
        ("realme", r"\brealme\b|เรียลมี"),
        ("HONOR", r"\bhonor\b|ออเนอร์"),
        ("HUAWEI", r"\bhuawei\b|หัวเว่ย"),
        ("Lenovo", r"\blenovo\b|เลอโนโว"),
        ("Sony", r"\bsony\b|\bxperia\b|โซนี่"),
        ("Nokia", r"\bnokia\b|โนเกีย"),
        ("Motorola", r"\bmotorola\b|โมโตโรล่า"),
        ("OnePlus", r"\boneplus\b"),
        ("Google", r"\bgoogle\s+pixel\b"),
        ("Nothing", r"\bnothing\s+phone\b"),
        ("Infinix", r"\binfinix\b"),
        ("TECNO", r"\btecno\b"),
        ("itel", r"\bitel\b"),
        ("ASUS", r"\basus\b|เอซุส"),
        ("TCL", r"\btcl\b"),
        ("Alldocube", r"\balldocube\b"),
        ("Teclast", r"\bteclast\b"),
        ("Blackview", r"\bblackview\b"),
        ("DOOGEE", r"\bdoogee\b"),
        ("Ulefone", r"\bulefone\b"),
        ("Beyond", r"\bbeyond\s+\d"),
    )
)


def infer_brand(product_name):
    title = clean_text(product_name)
    primary = re.split(
        r"สำหรับ|รองรับ|ใช้กับ|เข้ากันได้กับ|\b(?:for|compatible with|fits)\b", title, maxsplit=1, flags=re.I
    )[0]
    found = {}
    for brand, pattern in TITLE_BRAND_PATTERNS:
        match = pattern.search(primary)
        if match:
            found[brand] = match.start()
    if len(found) != 1:
        return "", "Missing"
    brand, position = found.popitem()
    # An accessory word before the brand ("เคส iPhone 15") marks an accessory.
    # Words after it ("แบตเตอรี่ 5000mAh", "แถมเคส", "ไม่มีสายชาร์จ") describe the phone.
    accessory = ACCESSORY_PATTERN.search(primary)
    if accessory and accessory.start() < position:
        return "", "Missing"
    return brand, "Product Name (inferred)"


# ==========================================================
# 7. CLASSIFY PRODUCT
# คัดกรองประเภทสินค้าเท่านั้น
# ไม่ตัดรายการซ้ำ
# ==========================================================

def classify_product(name, brand="", category=""):
    # The selected category, not a brand/model keyword, defines scope.
    # Missing names are retained for review; empty boxes and dummies are excluded.
    name = clean_text(name)
    if not name:
        return "Review"
    if NOT_DEVICE_PATTERN.search(name):
        return "Excluded"
    return "Category Product"


# ==========================================================
# 8. VALIDATE IMAGE URL
# ==========================================================

def allowed_image_url(url):

    try:

        parsed = urlsplit(url)

        host = parsed.hostname or ""

        path = parsed.path.lower()

        if parsed.scheme != "https":

            return False

        if not path.strip("/"):

            return False

        allowed_host = (

            host == "susercontent.com"

            or host.endswith(".susercontent.com")

            or host == "shopee.co.th"

            or host.endswith(".shopee.co.th")

            or host == "shopeemobile.com"

            or host.endswith(".shopeemobile.com")

        )

        if not allowed_host:

            return False

        excluded_words = (

            "logo",

            "favicon",

            "placeholder",

            "sprite",

            "icon-",

            "payment-logo",

            "loading"

        )

        if any(
            word in path
            for word in excluded_words
        ):

            return False

        if product_key(url):
            return False

        if host in SHOPEE_HOSTS and not re.search(
            r"\.(?:jpg|jpeg|png|webp|gif|avif)(?:$|@)", path, re.I
        ) and "/file/" not in path:
            return False

        if path.endswith(".svg"):

            return False

        return True

    except (ValueError, TypeError):

        return False


def first_valid_image(values, page_url):
    """Return the first valid image URL, without retaining other images."""
    if isinstance(values, (list, tuple)):
        for item in values:
            url = first_valid_image(item, page_url)
            if url:
                return url
    elif isinstance(values, dict):
        for key in ("contentUrl", "url"):
            url = first_valid_image(values.get(key), page_url)
            if url:
                return url
    elif isinstance(values, str):
        value = values.strip()
        if value:
            url = urljoin(page_url, value)
            if allowed_image_url(url):
                return url
    return ""


# ==========================================================
# 32. MAIN PROGRAM
# ==========================================================

def category_ids(url):
    parsed = urlsplit(url)
    if parsed.hostname not in SHOPEE_HOSTS or parsed.scheme != "https":
        return ()
    match = re.search(r"-cat\.(\d+(?:\.\d+)*)/?$", unquote(parsed.path))
    return tuple(match.group(1).split(".")) if match else ()


def clean_category_url(url):
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
