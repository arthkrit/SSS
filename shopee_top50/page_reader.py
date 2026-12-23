"""Read the current listing page: sort state, pagination and product cards."""

import json

from .sold import parse_listing_sold
from .urls import category_ids, first_valid_image, product_key


# Match the visible sort control by its label and read the selected state
# from the same element that Shopee uses to render the active sort option.
FIND_BESTSELLER_CONTROL_JS = r"""
    const sortLabels = /^(ยอดนิยม|ล่าสุด|สินค้าขายดี|สินค้าขายดีที่สุด|ขายดี|popular|latest|top sales|top selling|best selling|best sellers)$/i;
    const bestsellerLabel = /^(สินค้าขายดี|สินค้าขายดีที่สุด|ขายดี|top sales|top selling|best selling|best sellers)$/i;
    const sortText = node => (node.innerText || '').trim();
    const visible = node => node.getClientRects().length > 0;
    const sortControls = () => {
        const selector = 'button, [role="button"], [role="tab"], .shopee-sort-by-options__option, a, [tabindex]';
        const controls = Array.from(document.querySelectorAll(selector))
            .filter(node => visible(node) && sortLabels.test(sortText(node)));
        if (controls.some(node => bestsellerLabel.test(sortText(node)))) return controls;
        // Some storefront layouts put the label in a plain div or span.
        return Array.from(document.querySelectorAll('div, span'))
            .filter(node => visible(node) && sortLabels.test(sortText(node)) &&
                !Array.from(node.children).some(child => sortText(child) === sortText(node)));
    };
    const findBestsellerControl = () =>
        sortControls().find(node => bestsellerLabel.test(sortText(node)));
    const selectedControl = node => {
        const selectedClass = '.shopee-sort-by-options__option--selected, .shopee-button-solid--primary, ' +
            '[aria-selected="true"], [aria-pressed="true"], [aria-current="true"], ' +
            '[data-state="active"], [data-state="selected"]';
        if (node.matches(selectedClass) || node.parentElement?.matches(selectedClass)) return true;
        // Shopee also uses a solid orange background on the active sort button.
        for (const element of [node, node.parentElement]) {
            if (!element) continue;
            const [r, g, b] = (getComputedStyle(element).backgroundColor.match(/[0-9.]+/g) || []).map(Number);
            if (r >= 200 && g >= 35 && g <= 135 && b <= 100 && r - g >= 80 && g - b >= 15) return true;
        }
        return false;
    };
"""


def read_page(driver):

    result = driver.execute_script(FIND_BESTSELLER_CONTROL_JS + r"""

        const root =
            document.scrollingElement ||
            document.documentElement;

        const active = document.querySelector(
            '.shopee-page-controller [aria-current="page"], ' +
            '.shopee-page-controller .shopee-button-solid--primary, ' +
            '.shopee-mini-page-controller__current'
        );

        const captcha = Array.from(
            document.querySelectorAll(
                'iframe[src*="captcha"], ' +
                'iframe[src*="challenge"], ' +
                '[id*="captcha"] canvas, [class*="captcha"] canvas, ' +
                '[id*="captcha"] [role="slider"], [class*="captcha"] [role="slider"]'
            )
        ).some(
            e => e.getClientRects().length > 0
        );

        const controls = sortControls();
        const bestseller = controls.find(node => bestsellerLabel.test(sortText(node)));
        const sortBox = bestseller?.getBoundingClientRect();
        const activeControls = controls.filter(node => {
            if (sortBox && Math.abs(node.getBoundingClientRect().top - sortBox.top) > 12) return false;
            return selectedControl(node);
        });
        const otherSelected = activeControls.some(node => !bestsellerLabel.test(sortText(node)));
        const selected = !otherSelected && activeControls.some(node => bestsellerLabel.test(sortText(node)));
        const cardSelector = '.shopee-search-item-result__item, [data-sqe="item"], [data-itemid][data-shopid], ' +
            '[data-item-id][data-shop-id]';
        const gridSelector = '.shopee-search-item-result__items, ' + cardSelector;
        const links = Array.from(document.querySelectorAll('a[href], [data-href], ' +
            '[data-itemid][data-shopid], [data-item-id][data-shop-id]'));
        const productLinks = links.map(node => {
            const card = node.closest(cardSelector);
            const itemId = node.dataset?.itemid || node.dataset?.itemId;
            const shopId = node.dataset?.shopid || node.dataset?.shopId;
            const realLink = node.getAttribute('href') || node.getAttribute('data-href');
            const canonical = /^[0-9]+$/.test(shopId || '') && /^[0-9]+$/.test(itemId || '')
                ? location.origin + '/product/' + shopId + '/' + itemId : '';
            let url = '';
            try {
                if (realLink) url = new URL(realLink, location.href).href;
            } catch {
                // An invalid link can still have explicit product IDs on its card.
            }
            const a = card || node;
            const box = node.getBoundingClientRect();
            const hasPosition = box.width > 0 && box.height > 0;

            const images = [];

            for (const img of a.querySelectorAll('img')) {

                for (const value of [

                    img.currentSrc,

                    img.getAttribute('src'),

                    img.getAttribute('data-src'),

                    img.getAttribute('data-original')

                ]) {

                    if (value && !images.includes(value)) {

                        images.push(value);

                    }

                }

            }

            const text = a.innerText || '';

            const prices = text.match(
                /฿\s*[\d,]+(?:\.\d+)?(?:\s*[-–]\s*฿?\s*[\d,]+(?:\.\d+)?)?/g
            ) || [];

            const distinctPrices = [
                ...new Set(prices.map(price => price.replace(/\s+/g, '')))
            ];

            return {

                url: url || canonical,
                canonical: canonical,
                in_grid: Boolean(node.closest(gridSelector)),
                above_sort: Boolean(hasPosition && sortBox && box.bottom <= sortBox.bottom),

                title: a.getAttribute('title') || '',

                text: text,

                price: distinctPrices.length === 1
                    ? distinctPrices[0]
                    : '',

                images: images

            };

        });

        return JSON.stringify({

            url: location.href,

            title: document.title,
            error_headings: Array.from(document.querySelectorAll('h1, h2, [role="alert"]'))
                .filter(node => node.getClientRects().length)
                .map(node => (node.innerText || '').trim()).slice(0, 30),

            text: (
                document.body?.innerText || ''
            ).slice(0, 12000),

            captcha: captcha,
            bestseller_selected: selected,
            other_sort_selected: otherSelected,
            bestseller_control_found: Boolean(bestseller),

            active_page:
                active?.textContent.trim() || '',

            at_bottom:
                root.scrollTop + root.clientHeight
                >= root.scrollHeight - 5,

            links: productLinks

        });

    """)

    page = json.loads(result)

    product_links = []

    page["anchor_count"] = len(page["links"])
    recognized_links = []
    for item in page["links"]:
        url = item["url"]
        key = product_key(url)
        if not key:
            url = item.get("canonical", "")
            key = product_key(url)
        if key:
            recognized_links.append((item, url, key))

    page["recognized_link_count"] = len(recognized_links)
    if category_ids(page["url"]):
        recognized_links = [entry for entry in recognized_links
                     if entry[0]["in_grid"] or not entry[0]["above_sort"]]

    for item, url, key in recognized_links:
        sold_count, sold_label = parse_listing_sold(item.get("text") or "")
        product_links.append({

            "sold_count": sold_count,
            "sold_label": sold_label,

            "url": url,

            "shop_id": key[0],

            "item_id": key[1],

            "listing_title": item.get(
                "title", ""
            ),

            "listing_text": item.get(
                "text", ""
            ),

            "listing_price": item.get(
                "price", ""
            ),

            "listing_main_image_url": first_valid_image(

                item.get("images", []),

                page["url"]

            )

        })

    page["product_links"] = product_links

    return page
