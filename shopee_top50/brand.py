"""Brand normalization, brand inference from name/category, and classification."""

import re

from .config import ACCESSORY_PATTERN, APPLE_PATTERN, MODEL_PATTERN
from .text_utils import clean_text


# ==========================================================
# 5. NORMALIZE BRAND
# ==========================================================

def normalize_brand(brand):

    brand = clean_text(brand)

    normalized = re.sub(
        r"\s+",
        "",
        brand.casefold()
    )

    apple_names = {

        "apple",

        "apple(แอปเปิล)",

        "apple(แอปเปิ้ล)",

        "แอปเปิล",

        "แอปเปิ้ล",

        "แอปเปิล(apple)",

        "แอปเปิ้ล(apple)"

    }

    if normalized in apple_names:

        return "Apple"

    return brand


# ==========================================================
# 6. BRAND INFERENCE
# วิเคราะห์แบรนด์จาก Category และ Product Name
# ==========================================================

def infer_brand(product_name, category):

    product_name = clean_text(product_name)

    category = clean_text(category)

    # Brand names explicitly mentioned as the product brand.
    # Do not infer a maker from compatibility references or a list of brands.
    compatibility = re.compile(
        r"สำหรับ|รองรับ|ใช้กับ|เข้ากันได้กับ|\b(?:for|compatible with|fits)\b",
        re.I,
    )
    own_title = compatibility.split(product_name, maxsplit=1)[0].strip()
    electronic_brands = (
        ("JBL", r"\bjbl\b"),
        ("Marshall", r"\bmarshall\b|มาร์แชล"),
        ("Sony", r"\bsony\b|โซนี่"),
        ("Anker", r"\banker\b"),
        ("soundcore", r"\bsoundcore\b"),
        ("AUKEY", r"\baukey\b"),
        ("Bose", r"\bbose\b"),
        ("Edifier", r"\bedifier\b"),
        ("Sennheiser", r"\bsennheiser\b"),
        ("Audio-Technica", r"audio[- ]technica"),
        ("Logitech", r"\blogitech\b"),
        ("Razer", r"\brazer\b"),
        ("HyperX", r"\bhyperx\b"),
        ("SteelSeries", r"\bsteelseries\b"),
        ("Baseus", r"\bbaseus\b"),
        ("UGREEN", r"\bugreen\b"),
        ("REMAX", r"\bremax\b"),
        ("Eloop", r"\beloop\b"),
        ("Orsen", r"\borsen\b"),
        ("CUKTECH", r"\bcuktech\b"),
        ("Amazfit", r"\bamazfit\b"),
        ("imoo", r"\bimoo\b"),
        ("Jabra", r"\bjabra\b"),
        ("FiiO", r"\bfiio\b"),
        ("Shokz", r"\bshokz\b"),
        ("QCY", r"\bqcy\b"),
        ("Haylou", r"\bhaylou\b"),
        ("Harman Kardon", r"harman[ -]kardon"),
        ("Yamaha", r"\byamaha\b|ยามาฮ่า"),
    )
    matches = [(brand, re.search(pattern, own_title, re.I))
               for brand, pattern in electronic_brands]
    matches = [(brand, m) for brand, m in matches if m]
    if len(matches) == 1:
        brand, m = matches[0]
        # Accessories naming a third-party device are ambiguous; require
        # a brand prefix for accessory titles, rather than guessing.
        prefix = re.sub(r"[^\wก-๙]", "", own_title[:m.start()])
        if not ACCESSORY_PATTERN.search(own_title) or not prefix:
            if not re.search(r"\b(?:compatible|replacement)\b|อะไหล่ทดแทน", own_title, re.I):
                return brand, "Product Name (inferred)"
    if len(matches) > 1 or (own_title != product_name and not matches):
        return "", "Missing"

    # ไม่อนุมาน Apple จากชื่ออุปกรณ์เสริม

    if ACCESSORY_PATTERN.search(product_name):

        return "", "Missing"

    if ACCESSORY_PATTERN.search(category):

        return "", "Missing"

    # ------------------------------------------------------
    # วิธีที่ 1: อ่านจาก Category
    # ------------------------------------------------------

    if category:

        parts = re.split(
            r"\s*[>›»]\s*",
            category
        )

        parts = [
            normalize_brand(part)
            for part in parts
            if part.strip()
        ]

        if parts:

            if parts[-1] == "Apple":

                return (
                    "Apple",
                    "Category (inferred)"
                )

    # ------------------------------------------------------
    # วิธีที่ 2: วิเคราะห์จากชื่อสินค้า
    # ------------------------------------------------------

    if product_name:

        if (
            APPLE_PATTERN.search(product_name)
            and MODEL_PATTERN.search(product_name)
        ):

            return (
                "Apple",
                "Product Name (inferred)"
            )

    # Other brands: use only explicit, unambiguous tokens in the name.
    for brand, pattern in (
        ("Apple", r"\b(?:iphone|ipad|apple)\b|ไอโฟน|ไอแพด|แอปเปิล"),
        ("Samsung", r"\bsamsung\b|ซัมซุง"),
        ("Xiaomi", r"\bxiaomi\b|เสี่ยวหมี่"),
        ("OPPO", r"\boppo\b"),
        ("vivo", r"\bvivo\b"),
        ("realme", r"\brealme\b"),
        ("HONOR", r"\bhonor\b"),
        ("Huawei", r"\bhuawei\b|หัวเว่ย"),
        ("Lenovo", r"\blenovo\b"),
        ("OnePlus", r"\boneplus\b"),
        ("POCO", r"\bpoco\b"),
        ("Motorola", r"\bmotorola\b"),
    ):
        if re.search(pattern, product_name, re.I):
            return brand, "Product Name (inferred)"

    return "", "Missing"


# ==========================================================
# 7. CLASSIFY PRODUCT
# คัดกรองประเภทสินค้าเท่านั้น
# ไม่ตัดรายการซ้ำ
# ==========================================================

def classify_product(name, brand="", category=""):
    # The selected category, not a brand/model keyword, defines scope.
    # Missing names are retained for review.
    return "Category Product" if clean_text(name) else "Review"
