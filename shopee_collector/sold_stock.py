"""Sold-count, stock and variant-stock readers."""

import re
from time import sleep
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import WebDriverException

# ==========================================================
# 9. READ PAGE
# อ่านข้อมูลจากหน้าผลการค้นหา
# ==========================================================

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


STOCK_INTEGER = r"(?P<count>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
EXACT_STOCK_PATTERNS = (
    re.compile(
        r"(?:มีสินค้า(?:ทั้งหมด|พร้อมส่ง)?|สินค้าในสต็อก|จำนวนสินค้าในสต็อก|จำนวนสต็อก|สต็อก(?:คงเหลือ)?"
        r"|สินค้าคงเหลือ|in stock|stock(?: remaining)?|available)"
        r"\s*[:：]?\s*" + STOCK_INTEGER + r"\s*(?:ชิ้น|pieces?|items?|units?)?",
        re.I,
    ),
    re.compile(r"(?:คงเหลือ|เหลือ(?:เพียง)?|มี)\s*" + STOCK_INTEGER + r"\s*ชิ้น", re.I),
    re.compile(STOCK_INTEGER + r"\s*(?:ชิ้น|pieces?|items?|units?)?\s*(?:available|in stock)", re.I),
)
OUT_OF_STOCK_LABELS = {
    "สินค้าหมด", "หมดสต็อก", "หมดชั่วคราว", "out of stock", "sold out",
}
IN_STOCK_LABELS = {"มีสินค้า", "มีสินค้าพร้อมส่ง", "สินค้าพร้อมส่ง", "in stock", "available"}


def read_stock_panel(driver):
    """Read visible text beside the quantity control in the purchasing panel."""
    return driver.execute_script(r"""
        const normalize = (text) => (text || '').replace(/\s+/g, ' ').trim();
        const visible = (node) => node.getClientRects().length > 0;
        const quantityControls = document.querySelectorAll(
            '.shopee-input-quantity, [data-testid="quantity-selector"], ' +
            'input[aria-label="Quantity"], input[aria-label="จำนวน"]'
        );
        const groups = new Set();
        const labels = new Set();
        for (const control of quantityControls) {
            if (!visible(control)) continue;
            let block = control.parentElement;
            for (let depth = 0; block && depth < 4; depth++, block = block.parentElement) {
                if (block === document.body || normalize(block.innerText).length > 1400 ||
                    block.querySelector('a[href*="-i."], a[href*="/product/"]')) break;
                for (const node of block.querySelectorAll('div, span, p, small, button')) {
                    if (!visible(node)) continue;
                    const text = normalize(node.innerText);
                    if (text && text.length <= 72) labels.add(text);
                }
                for (const option of block.querySelectorAll(
                    '.selection-box-selected, ' +
                    '.product-variation--selected, .product-variation[aria-pressed="true"], ' +
                    '.product-variation[aria-checked="true"]'
                )) {
                    if (visible(option) && normalize(option.innerText)) {
                        groups.add(normalize(option.innerText));
                    }
                }
            }
        }
        return {labels: Array.from(labels), options: Array.from(groups)};
    """) or {}


def stock_fields(panel):
    labels = {" ".join(label.split()) for label in panel.get("labels", [])}
    counts = {}
    for label in sorted(labels):
        for pattern in EXACT_STOCK_PATTERNS:
            match = pattern.fullmatch(label)
            if match:
                counts.setdefault(int(match["count"].replace(",", "")), label)
    unavailable = next((label for label in sorted(labels) if label.casefold() in OUT_OF_STOCK_LABELS), "")
    available = next((label for label in sorted(labels) if label.casefold() in IN_STOCK_LABELS), "")
    if len(counts) > 1 or (unavailable and (available or any(counts))) or (available and 0 in counts):
        return {"stock_status": "ข้อมูลขัดกัน", "stock_label": " | ".join(
            dict.fromkeys([*counts.values(), *filter(None, (unavailable, available))])
        )}
    if counts:
        count, evidence = next(iter(counts.items()))
        result = {"stock_count": count, "stock_status": "มีสินค้า" if count else "สินค้าหมด", "stock_label": evidence}
    elif unavailable or available:
        result = {"stock_status": "สินค้าหมด" if unavailable else "มีสินค้า",
                  "stock_label": unavailable or available}
    else:
        return {"stock_status": "ไม่แสดง"}
    options = panel.get("options") or []
    result["stock_scope"] = "ตัวเลือกที่หน้าแสดง" if options else "ไม่ระบุขอบเขต"
    result["stock_options"] = " | ".join(options)
    return result


STOCK_KEYS = (
    "stock_count", "stock_status", "stock_label", "stock_scope", "stock_options",
    "stock_by_option", "stock_method", "stock_max_quantity",
)

# Stock probe: type a quantity far above any stock. Shopee lowers the box to the
# largest quantity it allows and shows "มีสินค้าทั้งหมด N ชิ้น" beside it.
# The probe never clicks add-to-cart or buy, and puts the quantity back afterwards.
STOCK_PROBE_QUANTITY = 99999
STOCK_PROBE_PAUSE = 1.2

FIND_QUANTITY_INPUT_JS = r"""
    const visible = node => node.getClientRects().length > 0;
    for (const control of document.querySelectorAll(
        '.shopee-input-quantity, [data-testid="quantity-selector"]'
    )) {
        if (!visible(control)) continue;
        const input = control.querySelector('input');
        if (input && visible(input) && !input.disabled && !input.readOnly) return input;
    }
    return Array.from(document.querySelectorAll(
        'input[aria-label="Quantity"], input[aria-label="จำนวน"]'
    )).find(node => visible(node) && !node.disabled && !node.readOnly) || null;
"""


def set_quantity(driver, field, value):
    """Replace the quantity box value like a typing user, then leave the box."""
    driver.execute_script("arguments[0].focus(); arguments[0].select();", field)
    field.send_keys(str(value))
    field.send_keys(Keys.TAB)


def probe_stock_by_quantity(driver):
    """Read the stock Shopee reveals when the quantity box exceeds it."""
    field = driver.execute_script(FIND_QUANTITY_INPUT_JS)
    if field is None:
        return {"stock_method": "ไม่พบช่องจำนวน"}
    original = (field.get_attribute("value") or "").strip()
    if not original.isdecimal() or int(original) < 1:
        original = "1"
    try:
        set_quantity(driver, field, STOCK_PROBE_QUANTITY)
        sleep(STOCK_PROBE_PAUSE)
        fields = stock_fields(read_stock_panel(driver))
        current = driver.execute_script(FIND_QUANTITY_INPUT_JS) or field
        clamped = (current.get_attribute("value") or "").replace(",", "").strip()
    except WebDriverException:
        return {"stock_method": "ทดลองกรอกจำนวนไม่สำเร็จ"}
    finally:
        try:
            current = driver.execute_script(FIND_QUANTITY_INPUT_JS)
            if current is not None:
                set_quantity(driver, current, original)
                sleep(0.3)
        except WebDriverException:
            pass

    result = {"stock_method": "กรอกจำนวนเกินสต็อก"}
    # The box value alone can be a per-order purchase limit, so it is kept
    # separately and never reported as stock without Shopee's stock label.
    if clamped.isdecimal() and 0 < int(clamped) < STOCK_PROBE_QUANTITY:
        result["stock_max_quantity"] = int(clamped)
    if fields.get("stock_count") is not None:
        result.update(fields)
    return result


def read_stock(driver):
    """Read the stock label as shown; probe the quantity box only if no number is shown."""
    fields = stock_fields(read_stock_panel(driver))
    if fields.get("stock_count") is not None:
        fields["stock_method"] = "ข้อความบนหน้า"
        return fields
    if fields.get("stock_status") == "สินค้าหมด":
        return fields
    probe = probe_stock_by_quantity(driver)
    if probe.get("stock_count") is not None:
        return probe
    fields.update({key: value for key, value in probe.items() if key != "stock_count"})
    return fields


MAX_VARIANT_COMBINATIONS = 60
VARIANT_CLICK_PAUSE = 1.2

FIND_VARIANT_GROUPS_JS = r"""
    const visible = node => node.getClientRects().length > 0;
    const control = Array.from(document.querySelectorAll(
        '.shopee-input-quantity, [data-testid="quantity-selector"]'
    )).find(visible);
    if (!control) return [];
    const optionSelector = 'button.selection-box-selected, button.selection-box-unselected, ' +
        'button.product-variation';
    let block = control.parentElement;
    for (let depth = 0; block && depth < 8; depth++, block = block.parentElement) {
        if (block === document.body || block.querySelector('a[href*="-i."], a[href*="/product/"]')) break;
        const options = Array.from(block.querySelectorAll(optionSelector)).filter(visible);
        if (!options.length) continue;
        const groups = new Map();
        for (const option of options) {
            const parent = option.parentElement;
            if (!groups.has(parent)) groups.set(parent, []);
            groups.get(parent).push(option);
        }
        return Array.from(groups.values());
    }
    return [];
"""


def option_state(driver, button):
    return driver.execute_script(r"""
        const b = arguments[0];
        const cls = b.className || '';
        return {
            text: (b.innerText || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim(),
            selected: /selection-box-selected|product-variation--selected/.test(cls) ||
                b.getAttribute('aria-pressed') === 'true' || b.getAttribute('aria-checked') === 'true',
            disabled: b.disabled || b.getAttribute('aria-disabled') === 'true' || /disabled/i.test(cls)
        };
    """, button)


def read_variant_stocks(driver):
    """Select each option combination, then read the count Shopee shows for it."""
    from itertools import product as combinations
    groups = driver.execute_script(FIND_VARIANT_GROUPS_JS) or []
    if not groups:
        return None
    sizes = [len(group) for group in groups]
    total = 1
    for size in sizes:
        total *= size
    if total > MAX_VARIANT_COMBINATIONS:
        return {"stock_by_option": f"ตัวเลือกมาก ({total} แบบ) ไม่ได้อ่านแยก"}
    readings = []
    for indexes in combinations(*(range(size) for size in sizes)):
        # Re-find buttons each time because Shopee may re-render the panel.
        groups = driver.execute_script(FIND_VARIANT_GROUPS_JS) or []
        if [len(group) for group in groups] != sizes:
            return {"stock_by_option": "แผงตัวเลือกเปลี่ยนระหว่างอ่าน"}
        names, unavailable = [], False
        for group, index in zip(groups, indexes):
            state = option_state(driver, group[index])
            names.append(state["text"])
            if state["disabled"]:
                unavailable = True
                break
            if not state["selected"]:
                driver.execute_script("arguments[0].click();", group[index])
                sleep(VARIANT_CLICK_PAUSE)
        name = " / ".join(names)
        if unavailable:
            readings.append((name, 0, "สินค้าหมด"))
            continue
        fields = read_stock(driver)
        readings.append((name, fields.get("stock_count"), fields.get("stock_status", "ไม่แสดง")))
    counts = [count for _, count, _ in readings if count is not None]
    result = {
        "stock_by_option": " | ".join(
            f"{name}: {count if count is not None else status}" for name, count, status in readings
        )
    }
    if counts and len(counts) == len(readings):
        result.update({
            "stock_count": sum(counts),
            "stock_status": "มีสินค้า" if sum(counts) else "สินค้าหมด",
            "stock_label": "รวมจากทุกตัวเลือก",
            "stock_scope": f"รวม {len(readings)} ตัวเลือก",
            "stock_options": "",
            "stock_method": "แยกตามตัวเลือก",
        })
    elif counts:
        result.update({
            "stock_count": sum(counts),
            "stock_status": "มีสินค้า",
            "stock_label": "รวมเฉพาะตัวเลือกที่อ่านตัวเลขได้",
            "stock_scope": f"อ่านได้ {len(counts)}/{len(readings)} ตัวเลือก",
            "stock_options": "",
            "stock_method": "แยกตามตัวเลือก",
        })
    return result


def exact_sold_fields(row):
    for source, field in (("Product page", "detail_sold_label"), ("Listing page", "sold_label")):
        reading = exact_sold_label(row.get(field))
        if reading is not None:
            amount, period, _ = reading
            return amount, source, period
    return None, "", ""
