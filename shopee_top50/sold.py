"""Sold-count labels on listing cards and product pages."""

import re


SOLD_NUMBER = r"(?P<number>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?)"
SOLD_AMOUNT = SOLD_NUMBER + r"[ \t]*(?P<unit>พัน|หมื่น|แสน|ล้าน|[kKmM])?[ \t]*\+?"
SOLD_PERIOD = r"(?:[ \t]*(?P<monthly>/[ \t]*เดือน|ต่อเดือน|monthly|/[ \t]*month))?"
SOLD_PATTERNS = (
    re.compile(r"(?:ขายแล้ว|ขายได้|จำหน่ายแล้ว)[ \t]*" + SOLD_AMOUNT + r"(?:[ \t]*ชิ้น)?" + SOLD_PERIOD + r"(?![0-9.,])", re.I),
    re.compile(r"(?<![0-9.,])" + SOLD_AMOUNT + r"[ \t]*(?:ชิ้น[ \t]*)?(?:ขายแล้ว|sold\b)" + SOLD_PERIOD, re.I),
    re.compile(r"\bsold[ \t]+" + SOLD_AMOUNT + SOLD_PERIOD + r"(?![0-9.,])", re.I),
)
SOLD_MULTIPLIERS = {"พัน": 1_000, "หมื่น": 10_000, "แสน": 100_000,
                    "ล้าน": 1_000_000, "k": 1_000, "m": 1_000_000}


def parse_listing_sold(text):
    hits = {}
    for pattern in SOLD_PATTERNS:
        for match in pattern.finditer(text):
            number = float(match["number"].replace(",", ""))
            unit = (match["unit"] or "").casefold()
            if not unit and not number.is_integer():
                continue
            count = int(number * SOLD_MULTIPLIERS.get(unit, 1))
            hits[count] = match.group().strip()
    if len(hits) != 1:
        return None, ""
    return next(iter(hits.items()))


def exact_sold_label(label):
    """Read an integer only from a complete, unabridged public sales label."""
    text = " ".join((label or "").split())
    if "+" in text:
        return None
    for pattern in SOLD_PATTERNS:
        match = pattern.fullmatch(text)
        if match and not match["unit"] and "." not in match["number"]:
            amount = int(match["number"].replace(",", ""))
            return amount, "Monthly" if match["monthly"] else "Unspecified", text
    return None


def read_detail_sold(driver, name):
    """Find a visible sold label in the product header, near its verified title."""
    labels = driver.execute_script(r"""
        const normalize = text => (text || '').replace(/\s+/g, ' ').trim();
        const title = normalize(arguments[0]);
        const heading = Array.from(document.querySelectorAll('h1, [data-testid="product-title"]'))
            .find(node => node.getClientRects().length && normalize(node.innerText) === title);
        if (!heading) return [];
        const relevant = text => text.length <= 64 && /[0-9]/.test(text) &&
            /ขายแล้ว|ขายได้|จำหน่ายแล้ว|\bsold\b/i.test(text);
        let block = heading.parentElement;
        for (let depth = 0; block && depth < 5; depth++, block = block.parentElement) {
            if (block === document.body || normalize(block.innerText).length > 750 ||
                block.querySelector('a[href*="-i."], a[href*="/product/"]')) break;
            const nodes = Array.from(block.querySelectorAll('div, span, button, [aria-label]'));
            const matches = nodes.filter(node => node.getClientRects().length)
                .map(node => normalize(node.innerText))
                .filter(relevant);
            if (matches.length) return Array.from(new Set(matches));
        }
        return [];
    """, name)
    public_labels = [label for label in labels or [] if any(
        pattern.fullmatch(label) for pattern in SOLD_PATTERNS
    )]
    exact = [reading for label in public_labels if (reading := exact_sold_label(label)) is not None]
    if len({(reading[0], reading[1]) for reading in exact}) == 1:
        return exact[0][2]
    if not exact and len(set(public_labels)) == 1:
        return public_labels[0]
    return ""


def exact_sold_fields(row):
    for source, field in (("Product page", "detail_sold_label"), ("Listing page", "sold_label")):
        reading = exact_sold_label(row.get(field))
        if reading is not None:
            amount, period, _ = reading
            return amount, source, period
    return None, "", ""
