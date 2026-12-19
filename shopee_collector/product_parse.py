"""Product data parsers: JSON-LD, name, price, description, brand, category, image."""

import re
import json
from urllib.parse import urljoin
from bs4 import BeautifulSoup

from .config import IMAGE_SELECTORS, PRICE_PATTERN, PRICE_SELECTORS
from .text_utils import (
    clean_text,
    first_valid_image,
    infer_brand,
    normalize_brand,
    product_key,
)

# ==========================================================
# 11. JSON-LD
# ==========================================================

def find_json_type(data, target_type):

    if isinstance(data, dict):

        types = data.get("@type", [])

        if isinstance(types, str):

            types = [types]

        if (
            isinstance(types, list)
            and target_type in types
        ):

            return data

        for value in data.values():

            result = find_json_type(
                value,
                target_type
            )

            if result:

                return result

    elif isinstance(data, list):

        for value in data:

            result = find_json_type(
                value,
                target_type
            )

            if result:

                return result

    return {}


def read_json_ld(soup):

    result = []

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):

        try:

            data = json.loads(
                script.string or script.get_text()
            )

            result.append(data)

        except (ValueError, TypeError):

            continue

    return result


def read_product_json(soup):

    for data in read_json_ld(soup):

        product = find_json_type(
            data,
            "Product"
        )

        if product:

            return product

    return {}


# ==========================================================
# 12. META TAG
# ==========================================================

def get_meta(soup, name):

    element = soup.find(

        "meta",

        attrs={"property": name}

    )

    if not element:

        element = soup.find(

            "meta",

            attrs={"name": name}

        )

    if element:

        return element.get(
            "content", ""
        ).strip()

    return ""


# ==========================================================
# 13. PRODUCT NAME
# ==========================================================

def read_name(product, soup):

    name = clean_text(
        product.get("name")
    )

    if name:

        return name

    heading = soup.find("h1")

    if heading:

        name = heading.get_text(
            " ", strip=True
        )

        if name:

            return name

    return get_meta(
        soup,
        "og:title"
    )


# ==========================================================
# 14. STRUCTURED PRICE
# ==========================================================

def structured_price(product):

    offers = product.get("offers") or {}

    if isinstance(offers, dict):

        low = offers.get("lowPrice")

        high = offers.get("highPrice")

        price = offers.get("price")

        if low is not None and high is not None:

            if str(low) == str(high):

                return str(low)

            return f"{low} - {high}"

        if price is not None:

            return str(price)

        if low is not None:

            return str(low)

    elif isinstance(offers, list):

        prices = []

        for offer in offers:

            if isinstance(offer, dict):

                price = offer.get("price")

                if price is not None:

                    prices.append(str(price))

        if prices:

            return " / ".join(
                dict.fromkeys(prices)
            )

    return ""


# ==========================================================
# 15. READ PRICE
# ==========================================================

def read_price(driver, product, soup, row):

    price = structured_price(product)

    if price:

        return price, "Product JSON-LD"

    price = get_meta(
        soup,
        "product:price:amount"
    )

    if price:

        return price, "Product Meta"

    # HTML Selector

    for selector in PRICE_SELECTORS:

        candidates = []

        for element in soup.select(selector):

            text = (

                element.get("content")

                or element.get_text(
                    " ", strip=True
                )

            ).strip()

            if not text:

                continue

            if PRICE_PATTERN.fullmatch(text):

                candidates.append(text)

            elif re.fullmatch(
                r"[\d,]+(?:\.\d+)?",
                text
            ):

                candidates.append(text)

        candidates = list(
            dict.fromkeys(candidates)
        )

        if len(candidates) == 1:

            return (
                candidates[0],
                "Product HTML"
            )

    # Visible DOM

    result = driver.execute_script(r"""

        const heading = document.querySelector('h1');

        if (!heading) {
            return [];
        }

        let root = heading.parentElement;

        for (
            let level = 0;
            level < 4 && root;
            level++
        ) {

            const found = [];

            for (
                const element
                of root.querySelectorAll('div, span')
            ) {

                if (element.children.length > 0) {
                    continue;
                }

                if (!element.getClientRects().length) {
                    continue;
                }

                const style = getComputedStyle(element);

                if (
                    style.visibility === 'hidden' ||
                    style.display === 'none' ||
                    style.textDecorationLine.includes('line-through') ||
                    element.closest('del, s')
                ) {
                    continue;
                }

                const text = (
                    element.innerText || ''
                ).trim();

                if (
                    /^฿\s*[\d,]+(?:\.\d+)?(?:\s*[-–]\s*฿?\s*[\d,]+(?:\.\d+)?)?$/.test(text)
                ) {

                    if (!found.includes(text)) {

                        found.push(text);

                    }

                }

            }

            if (found.length) {

                return found;

            }

            root = root.parentElement;

        }

        return [];

    """)

    if isinstance(result, list):

        if len(result) == 1:

            return (
                result[0],
                "Product Visible DOM"
            )

    # Listing Page Fallback

    if row.get("listing_price"):

        return (
            row["listing_price"],
            "Listing Page"
        )

    return "", "Missing"


# ==========================================================
# 16. PRODUCT DESCRIPTION
# ==========================================================

def read_description(product, soup):

    headings = {

        "รายละเอียดสินค้า",

        "คำอธิบายสินค้า",

        "Product Description"

    }

    for heading in soup.find_all(
        ["h1", "h2", "h3", "h4"]
    ):

        text = heading.get_text(
            " ", strip=True
        )

        if text not in headings:

            continue

        sibling = heading.find_next_sibling()

        if sibling:

            description = sibling.get_text(
                "\n", strip=True
            )

            if description:

                return description

    description = product.get("description") or ""

    if description:

        return BeautifulSoup(

            str(description),

            "html.parser"

        ).get_text(
            "\n",
            strip=True
        )

    return ""


# ==========================================================
# 17. READ BRAND AND CATEGORY
# ==========================================================

def read_brand_category(
    driver,
    product,
    soup,
    product_name
):

    brand = clean_text(
        product.get("brand")
    )

    category = clean_text(
        product.get("category")
    )

    brand_source = (
        "Product JSON-LD"
        if brand else ""
    )

    category_source = (
        "Product JSON-LD"
        if category else ""
    )

    # ------------------------------------------------------
    # 1. Meta Tag
    # ------------------------------------------------------

    if not brand:

        brand = (

            get_meta(soup, "product:brand")

            or get_meta(soup, "og:brand")

        )

        if brand:

            brand_source = "Product Meta"

    if not category:

        category = get_meta(
            soup,
            "product:category"
        )

        if category:

            category_source = "Product Meta"

    # ------------------------------------------------------
    # 2. HTML itemprop
    # ------------------------------------------------------

    if not brand:

        element = soup.select_one(
            '[itemprop="brand"]'
        )

        if element:

            brand = (

                element.get("content")

                or element.get_text(
                    " ", strip=True
                )

            ).strip()

            if brand:

                brand_source = "Product HTML"

    if not category:

        element = soup.select_one(
            '[itemprop="category"]'
        )

        if element:

            category = (

                element.get("content")

                or element.get_text(
                    " ", strip=True
                )

            ).strip()

            if category:

                category_source = "Product HTML"

    # ------------------------------------------------------
    # 3. Product Specifications DOM
    # ------------------------------------------------------

    if not brand or not category:

        result = driver.execute_script(r"""

            const output = {

                brand: '',

                category: ''

            };

            const brandLabels = [

                'แบรนด์',

                'ยี่ห้อ',

                'ตราสินค้า',

                'brand'

            ];

            const categoryLabels = [

                'หมวดหมู่',

                'หมวดหมู่สินค้า',

                'category'

            ];

            function normalize(text) {

                return (text || '')

                    .trim()

                    .replace(/[:：]+$/, '')

                    .trim()

                    .toLowerCase();

            }

            function visible(element) {

                return Boolean(
                    element &&
                    element.getClientRects().length
                );

            }

            const elements = document.querySelectorAll(
                'label, span, div, dt, th'
            );

            const specHeading = Array.from(
                document.querySelectorAll('h1, h2, h3, h4, div, section')
            ).find(node => visible(node) && [
                'ข้อมูลจำเพาะของสินค้า', 'ข้อมูลจำเพาะสินค้า', 'product specifications'
            ].includes(normalize(node.innerText)));

            const specRoot = specHeading ? specHeading.parentElement : null;

            for (const element of elements) {

                if (!visible(element)) {

                    continue;

                }

                const label = normalize(
                    element.innerText ||
                    element.textContent
                );

                // Shopee's spec table labels the brand row "สินค้า"; accept that
                // label only inside the spec section, where it cannot mean anything else.
                const isBrand =
                    brandLabels.includes(label) ||
                    (label === 'สินค้า' && specRoot && specRoot.contains(element));

                const isCategory =
                    categoryLabels.includes(label);

                if (!isBrand && !isCategory) {

                    continue;

                }

                let value = '';

                const sibling = element.nextElementSibling;

                if (sibling && visible(sibling)) {

                    value = (
                        sibling.innerText || ''
                    ).trim();

                }

                if (!value) {

                    continue;

                }

                if (
                    isBrand &&
                    !output.brand &&
                    value.length <= 80
                ) {

                    output.brand = value;

                }

                if (
                    isCategory &&
                    !output.category &&
                    value.length <= 300
                ) {

                    output.category = value;

                }

            }

            return output;

        """)

        if isinstance(result, dict):

            if not brand:

                brand = clean_text(
                    result.get("brand")
                )

                if brand:

                    brand_source = (
                        "Product Specifications DOM"
                    )

            if not category:

                category = clean_text(
                    result.get("category")
                )

                if category:

                    category_source = (
                        "Product Specifications DOM"
                    )

    # ------------------------------------------------------
    # 4. Breadcrumb JSON-LD
    # ------------------------------------------------------

    if not category:

        for data in read_json_ld(soup):

            breadcrumb = find_json_type(
                data,
                "BreadcrumbList"
            )

            if not breadcrumb:

                continue

            names = []

            for entry in breadcrumb.get(
                "itemListElement", []
            ):

                if not isinstance(entry, dict):

                    continue

                name = clean_text(
                    entry.get("name")
                )

                if not name:

                    item = entry.get("item")

                    if isinstance(item, dict):

                        name = clean_text(
                            item.get("name")
                        )

                if not name:

                    continue

                if name.casefold() in {

                    "shopee",

                    "home",

                    "หน้าแรก",

                    "shopee thailand"

                }:

                    continue

                if (
                    product_name
                    and name.casefold()
                    == product_name.casefold()
                ):

                    continue

                item = entry.get("item", "")

                if isinstance(item, dict):

                    item = item.get("@id") or item.get("url") or ""

                if isinstance(item, str):

                    full_url = urljoin(
                        driver.current_url,
                        item
                    )

                    if product_key(full_url):

                        continue

                names.append(name)

            if names:

                category = " > ".join(names)

                category_source = (
                    "Breadcrumb JSON-LD"
                )

                break

    # ------------------------------------------------------
    # 5. Breadcrumb HTML
    # ------------------------------------------------------

    if not category:

        selectors = (

            '[aria-label="breadcrumb" i]',

            'nav[aria-label*="breadcrumb" i]',

            '[class*="breadcrumb"]'

        )

        for selector in selectors:

            for container in soup.select(selector):

                names = []

                for anchor in container.select("a[href]"):

                    name = anchor.get_text(
                        " ", strip=True
                    )

                    href = anchor.get("href", "")

                    if not name:

                        continue

                    if name.casefold() in {

                        "home",

                        "shopee",

                        "หน้าแรก"

                    }:

                        continue

                    full_url = urljoin(
                        driver.current_url,
                        href
                    )

                    if product_key(full_url):

                        continue

                    if name == product_name:

                        continue

                    if name not in names:

                        names.append(name)

                if names:

                    category = " > ".join(names)

                    category_source = (
                        "Breadcrumb HTML"
                    )

                    break

            if category:

                break

    # Use the brand the product page states; guess from the name only without one.
    brand_raw = brand
    brand = normalize_brand(brand)
    if not brand:
        brand, brand_source = infer_brand(product_name)

    return (

        brand,

        category,

        brand_source or "Missing",

        category_source or "Missing",

        brand_raw

    )


# ==========================================================
# 18. READ MAIN IMAGE URL
# ไม่ดาวน์โหลดรูปภาพ
# ==========================================================

def read_main_image_url(driver, product, soup, row):
    """Select one main image; prefer product-specific data over fallbacks."""
    page_url = driver.current_url

    for candidate, source in (
        (product.get("image"), "Product JSON-LD"),
        (get_meta(soup, "og:image"), "Product Meta"),
        (get_meta(soup, "twitter:image"), "Product Meta"),
    ):
        image = first_valid_image(candidate, page_url)
        if image:
            return image, source

    # Prefer the rendered product gallery over raw lazy-loading attributes.
    visible_candidates = driver.execute_script("""
        const result = [];
        const selectors = [
            '[data-testid="product-image"] img',
            '[class*="product-image"] img',
            '[class*="product-gallery"] img',
            '[class*="product-carousel"] img',
            '[itemprop="image"]'
        ];
        for (const selector of selectors) {
            for (const img of document.querySelectorAll(selector)) {
                if (!img.getClientRects().length) continue;
                for (const value of [
                    img.currentSrc, img.getAttribute('src'),
                    img.getAttribute('data-src'), img.getAttribute('data-original'),
                    img.getAttribute('content')
                ]) {
                    if (value && !result.includes(value)) result.push(value);
                }
            }
        }
        return result;
    """)
    image = first_valid_image(visible_candidates, page_url)
    if image:
        return image, "Product Visible DOM"

    for selector in IMAGE_SELECTORS:
        for element in soup.select(selector):
            for attribute in ("src", "data-src", "data-original", "content", "href"):
                image = first_valid_image(element.get(attribute), page_url)
                if image:
                    return image, "Product HTML"
            for value in element.get("srcset", "").split(","):
                parts = value.strip().split()
                if parts:
                    image = first_valid_image(parts[0], page_url)
                    if image:
                        return image, "Product HTML"

    # Only use the corresponding listing card if no product image is found.
    image = first_valid_image(row.get("listing_main_image_url", ""), page_url)
    return (image, "Listing Page") if image else ("", "Missing")
