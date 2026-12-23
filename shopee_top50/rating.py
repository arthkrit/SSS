"""Average rating and rating count from JSON-LD or the product header."""

import re

from .text_utils import clean_text


RATING_KEYS = ("rating", "rating_count", "rating_source")

# Product header: "4.9" (average, beside the stars) and "1.3k รีวิว" (count).
READ_HEADER_RATING_JS = r"""
    const normalize = text => (text || '').replace(/\s+/g, ' ').trim();
    const visible = node => node.getClientRects().length > 0;
    const title = normalize(arguments[0]);
    const heading = Array.from(document.querySelectorAll('h1, [data-testid="product-title"]'))
        .find(node => visible(node) && normalize(node.innerText) === title);
    if (!heading) return null;
    const averageText = /^[0-5](?:[.,][0-9]{1,2})?$/;
    const countText = /^[0-9][0-9.,]*\s*(?:พัน|หมื่น|แสน|ล้าน|[kKmM])?\+?\s*(?:รีวิว|คะแนน|ratings?|reviews?)$/i;
    const noRating = /^(?:ยังไม่มีคะแนน|ยังไม่มีรีวิว|no ratings? yet|no reviews? yet)$/i;
    let block = heading.parentElement;
    for (let depth = 0; block && depth < 5; depth++, block = block.parentElement) {
        if (block === document.body || normalize(block.innerText).length > 750 ||
            block.querySelector('a[href*="-i."], a[href*="/product/"]')) break;
        const nodes = Array.from(block.querySelectorAll('button, [role="button"], div, span')).filter(visible);
        const texts = nodes.map(node => normalize(node.innerText));
        // The average sits alone in its control, next to the star icons.
        const average = nodes.find((node, i) => node.children.length === 0 && averageText.test(texts[i]) &&
            node.parentElement && normalize(node.parentElement.innerText) === texts[i]);
        const count = texts.find(text => countText.test(text));
        const none = texts.find(text => noRating.test(text));
        if (average || count || none) {
            return {average: average ? normalize(average.innerText) : '', count: count || '', none: none || ''};
        }
    }
    return null;
"""


def read_rating(driver, product, name):
    """Average rating and rating count: JSON-LD first, then the product header."""
    aggregate = product.get("aggregateRating") if isinstance(product, dict) else None
    if isinstance(aggregate, dict):
        try:
            average = round(float(str(aggregate.get("ratingValue")).replace(",", ".")), 2)
        except ValueError:
            average = None
        count = aggregate.get("ratingCount") or aggregate.get("reviewCount")
        if average is not None and 0 < average <= 5:
            return {"rating": average, "rating_count": clean_text(count), "rating_source": "Product JSON-LD"}

    header = driver.execute_script(READ_HEADER_RATING_JS, name) or {}
    average = (header.get("average") or "").replace(",", ".")
    count = re.sub(r"\s*(?:รีวิว|คะแนน|ratings?|reviews?)$", "", header.get("count") or "", flags=re.I)
    if average:
        return {"rating": float(average), "rating_count": count, "rating_source": "Product Header"}
    if header.get("none"):
        return {"rating": "", "rating_count": "0", "rating_source": "ยังไม่มีคะแนน"}
    return {"rating": "", "rating_count": count, "rating_source": "Missing"}
