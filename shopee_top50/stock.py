"""Displayed stock: read the labels in the purchasing panel."""

import re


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


def read_stock(driver):
    """Read the stock label exactly as shown; never type a quantity or click an option."""
    fields = stock_fields(read_stock_panel(driver))
    if fields.get("stock_count") is not None:
        fields["stock_method"] = "ข้อความบนหน้า"
    return fields
