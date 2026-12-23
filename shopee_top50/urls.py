"""Shopee URL parsing: product IDs, category IDs and image URL checks."""

import re

from urllib.parse import urlsplit, unquote, urljoin, urlunsplit

from .config import SHOPEE_HOSTS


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


def category_ids(url):
    parsed = urlsplit(url)
    if parsed.hostname not in SHOPEE_HOSTS or parsed.scheme != "https":
        return ()
    match = re.search(r"-cat\.(\d+(?:\.\d+)*)/?$", unquote(parsed.path))
    return tuple(match.group(1).split(".")) if match else ()


def clean_category_url(url):
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def name_from_url(url):
    """Read the title Shopee puts in a product link; hyphens replace its spaces."""
    match = re.fullmatch(r"/(.*?)-?i\.\d+\.\d+/?", unquote(urlsplit(url).path))
    return " ".join(match.group(1).replace("-", " ").split()) if match else ""
