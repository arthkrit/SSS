from openpyxl import load_workbook

from shopee_collector import excel_export
from shopee_collector.excel_export import build_top_rows, group_products, merge_product_group, save_results
from shopee_collector.product_detail import create_row, update_status


def make_row(item_id, name, *, classification="Category Product", opened=True, rank_sold=1000, description="desc"):
    row = create_row(
        {"shop_id": "1", "item_id": str(item_id), "url": f"https://shopee.co.th/x-i.1.{item_id}",
         "listing_title": name, "sold_count": rank_sold, "sold_label": f"ขายแล้ว {rank_sold}"},
        "https://shopee.co.th/มือถือ-และ-แท็บเล็ต-cat.11044951", 1,
    )
    row["source_category"] = "มือถือและแท็บเล็ต"
    if opened:
        row.update(price="1000", description=description, main_image_url="https://down-th.img.susercontent.com/a",
                   brand="Samsung", category="มือถือ", classification=classification,
                   declared_conditions=["NewCondition"])
        update_status(row)
    return row


def sample_rows():
    return [
        make_row(1, "Samsung Galaxy A55"),
        make_row(2, "realme c100 box not for sale 1", classification="Excluded"),
        make_row(3, "Samsung Galaxy A16", description=""),
        make_row(4, "", opened=False),
        make_row(5, "", opened=False),
    ]


def unique(rows):
    return [merge_product_group(group)[1] for group in group_products(rows).values()]


def test_build_top_rows_skips_excluded_and_unopened():
    rows = sample_rows()
    top = build_top_rows(rows, unique(rows))["มือถือและแท็บเล็ต"]
    assert [row["item_id"] for row in top] == ["1", "3"]
    assert [row["bestseller_rank"] for row in top] == [1, 3]  # rank keeps Shopee's order


def test_save_results_writes_excluded_sheet_and_fair_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(excel_export, "OUTPUT_DIR", tmp_path)
    _, filtered_path, raw_saved, filtered_saved = save_results(sample_rows(), "test", "ok")
    assert raw_saved and filtered_saved

    book = load_workbook(filtered_path, read_only=True)
    excluded = list(book["Excluded"].iter_rows(values_only=True))
    assert len(excluded) == 2 and "not for sale" in excluded[1][1]

    summary = {row[0]: row[1:] for row in book["Summary"].iter_rows(values_only=True) if row and row[0]}
    assert summary["อ่านหน้าสินค้าแล้ว"][0] == 3
    assert summary["เก็บแค่ลิงก์ (ยังไม่เปิดหน้าสินค้า)"][0] == 2
    assert summary["สินค้าที่ไม่ใช่เครื่องจริง (Excluded)"][0] == 1
    assert "ความครบถ้วนใน Top 10 (2 แถว)" in summary
    assert "ความครบถ้วนในแถวที่อ่านหน้าสินค้าแล้ว (3 แถว)" in summary

    # Rows are labelled the same in both sections; read them in order.
    values = [row for row in book["Summary"].iter_rows(values_only=True) if row and row[0] == "คำอธิบายสินค้า"]
    top_description, opened_description = values
    assert top_description[1:3] == (1, 0.5)  # 1 of 2 Top rows has a description
    assert opened_description[1] == 2 and abs(opened_description[2] - 2 / 3) < 1e-9
