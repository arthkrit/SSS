import pytest

from shopee_collector.product_detail import is_confirmed_new, product_condition
from shopee_collector.sold_stock import exact_sold_label, parse_listing_sold


@pytest.mark.parametrize("text, count", [
    ("ขายได้ 5พัน+ ชิ้น/เดือน", 5000),
    ("ขายแล้ว 7k+ ชิ้น", 7000),
    ("ขายแล้ว 345", 345),
    ("ขายแล้ว 1,234 ชิ้น", 1234),
    ("", None),
])
def test_parse_listing_sold(text, count):
    assert parse_listing_sold(text)[0] == count


def test_exact_sold_label_only_accepts_unrounded_numbers():
    assert exact_sold_label("ขายแล้ว 1,234 ชิ้น") == (1234, "Unspecified", "ขายแล้ว 1,234 ชิ้น")
    assert exact_sold_label("ขายแล้ว 7k+ ชิ้น") is None
    assert exact_sold_label("ขายได้ 5พัน+ ชิ้น/เดือน") is None


def test_product_condition():
    assert product_condition({"name": "iPhone 15 มือ1 ศูนย์ไทย"})[0] == "มือ 1"
    assert product_condition({"name": "iPhone 15", "declared_conditions": ["https://schema.org/NewCondition"]})[0] == "มือ 1"
    assert product_condition({"name": "iPhone 15", "declared_conditions": ["UsedCondition"]})[0] == "มือ 2 หรือปรับสภาพ"
    assert product_condition({"name": "iPhone 15"})[0] == "ไม่ระบุสภาพ"


def test_excluded_rows_are_never_confirmed_new():
    row = {"name": "realme c100 box not for sale มือ1", "declared_conditions": ["NewCondition"]}
    assert is_confirmed_new(dict(row, classification="Category Product"))
    assert not is_confirmed_new(dict(row, classification="Excluded"))
