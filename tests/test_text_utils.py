import pytest

from shopee_collector.text_utils import (
    category_ids,
    classify_product,
    clean_category_url,
    infer_brand,
    normalize_brand,
    product_key,
)


@pytest.mark.parametrize("url, expected", [
    ("https://shopee.co.th/abc-i.123.456", ("123", "456")),
    ("https://shopee.co.th/product/123/456?x=1", ("123", "456")),
    ("https://example.com/x-i.1.2", None),
])
def test_product_key(url, expected):
    assert product_key(url) == expected


def test_category_ids():
    assert category_ids("https://shopee.co.th/แท็บเล็ต-cat.11044951.11045118") == ("11044951", "11045118")
    assert category_ids("http://shopee.co.th/a-cat.1") == ()  # not https
    assert category_ids("https://example.com/a-cat.1") == ()


def test_clean_category_url_drops_query_and_fragment():
    assert clean_category_url("https://shopee.co.th/a-cat.1?sortBy=sales#top") == "https://shopee.co.th/a-cat.1"


@pytest.mark.parametrize("name, brand", [
    ("Apple iPhone 15 Pro Max 256GB", "Apple"),
    ("Samsung Galaxy A55 5G", "Samsung"),
    ("Xiaomi Redmi Note 13", "Xiaomi"),
    ("OPPO A78 แถมเคส", "OPPO"),  # accessory word after the brand describes the phone
    ("เคส iPhone 15", ""),  # accessory word before the brand
    ("พร้อมส่ง A56 Ram 8GB", ""),  # no known brand
])
def test_infer_brand(name, brand):
    assert infer_brand(name)[0] == brand


def test_normalize_brand():
    assert normalize_brand("No Brand") == ""
    assert normalize_brand("SAMSUNG") == "Samsung"


@pytest.mark.parametrize("name, expected", [
    ("", "Review"),
    ("   ", "Review"),
    ("Samsung Galaxy A55 5G", "Category Product"),
    ("iPhone 17 Full Box ประกันศูนย์", "Category Product"),
    ("OPPO A78 แถมเคส ฟิล์ม", "Category Product"),
    ("(พร้อมส่งจากไทย) โทรศัพท์ มือถือ ฝาพับพกพา", "Category Product"),
    ("realme c100 box not for sale 1", "Excluded"),
    ("กล่องเปล่า iPhone 16 Pro Max", "Excluded"),
    ("เครื่องจำลอง iPhone 17 Dummy", "Excluded"),
    ("Empty Box Samsung S25", "Excluded"),
    ("ค่ามัดจำ iPhone 17 Pro", "Excluded"),
])
def test_classify_product(name, expected):
    assert classify_product(name) == expected
