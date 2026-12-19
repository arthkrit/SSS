"""Checkpoints, Excel sheets, grouping and saving results."""

import re
import json
from uuid import uuid4
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.utils import get_column_letter

from .config import CORE_FIELDS, OUTPUT_DIR, TOP_PER_CATEGORY
from .sold_stock import exact_sold_fields
from .product_detail import (
    fill_blank_fields,
    is_confirmed_new,
    product_condition,
    update_status,
)

# ==========================================================
# 27. CHECKPOINT
# ==========================================================

def save_checkpoint(rows, path):

    temp = path.with_suffix(".tmp")

    temp.write_text(

        json.dumps(

            rows,

            ensure_ascii=False,

            indent=2

        ),

        encoding="utf-8"

    )

    temp.replace(path)


# ==========================================================
# 28. SAFE EXCEL TEXT
# ==========================================================

def safe_text(value):

    if value is None:

        return ""

    if not isinstance(value, str):

        return value

    value = ILLEGAL_CHARACTERS_RE.sub(
        "", value
    )

    value = value[:32766]

    if value.startswith(
        ("=", "+", "-", "@")
    ):

        value = "'" + value

    return value


# ==========================================================
# 29. WRITE EXCEL SHEET
# ==========================================================

def condition_cells(row):
    """Condition only means something after the product page was opened."""
    if row.get("status") == "Link collected":
        return "", ""
    return product_condition(row)


def exact_cell(index):
    return lambda row: exact_sold_fields(row)[index]


# (หัวคอลัมน์, ความกว้าง, ฟังก์ชันอ่านค่า)
COLUMN_SPECS = {
    "No.": (8, None),  # ใส่ลำดับแถวตอนเขียน
    "Product Name": (55, lambda row: row.get("name", "")),
    "Product URL": (65, lambda row: row.get("url", "")),
    "Price (THB)": (20, lambda row: row.get("price", "")),
    "Product Description": (90, lambda row: row.get("description", "")),
    "Main Image URL": (75, lambda row: row.get("main_image_url", "")),
    "Shop ID": (20, lambda row: row.get("shop_id", "")),
    "Item ID": (20, lambda row: row.get("item_id", "")),
    "Brand": (20, lambda row: row.get("brand", "")),
    "Category": (50, lambda row: row.get("category", "")),
    "Page": (10, lambda row: row.get("page", "")),
    "Original URL": (75, lambda row: row.get("original_url", "")),
    "Source Page URL": (75, lambda row: row.get("source_url", "")),
    "Price Source": (30, lambda row: row.get("price_source", "")),
    "Image Source": (30, lambda row: row.get("image_source", "")),
    "Brand Source": (35, lambda row: row.get("brand_source", "")),
    "Category Source": (40, lambda row: row.get("category_source", "")),
    "Classification": (25, lambda row: row.get("classification", "")),
    "Data Status": (55, lambda row: row.get("status", "")),
    "DateTime": (25, lambda row: row.get("datetime", "")),
    "Source Category": (24, lambda row: row.get("source_category", "")),
    "Sold Count (displayed)": (24, lambda row: row.get("sold_count")),
    "Sold Label": (26, lambda row: row.get("sold_label", "")),
    "Best Seller Rank in Source Category": (26, lambda row: row.get("bestseller_rank")),
    "Product Condition": (24, lambda row: condition_cells(row)[0]),
    "Condition Evidence": (45, lambda row: condition_cells(row)[1]),
    "Product Page Sold Label": (26, lambda row: row.get("detail_sold_label", "")),
    "Exact Sold Count (displayed)": (24, exact_cell(0)),
    "Exact Sold Source": (24, exact_cell(1)),
    "Exact Sold Period": (22, exact_cell(2)),
    "Stock Count (displayed)": (24, lambda row: row.get("stock_count")),
    "Stock Availability": (22, lambda row: row.get("stock_status", "")),
    "Stock Evidence": (48, lambda row: row.get("stock_label", "")),
    "Stock Scope": (25, lambda row: row.get("stock_scope", "")),
    "Stock Options": (40, lambda row: row.get("stock_options", "")),
    "Stock by Option": (90, lambda row: row.get("stock_by_option", "")),
    "Stock Method": (24, lambda row: row.get("stock_method", "")),
    "Max Quantity (probe)": (20, lambda row: row.get("stock_max_quantity")),
    "Brand (ตามหน้าเว็บ)": (28, lambda row: row.get("brand_raw", "")),
}

# ไฟล์ Raw: เก็บครบทุกคอลัมน์ไว้ตรวจสอบ (ลำดับเดิม)
RAW_COLUMNS = tuple(COLUMN_SPECS)

# ไฟล์ Top 10: ตารางหลักสำหรับใช้งาน
MAIN_COLUMNS = (
    "No.",
    "Product Name",
    "Product URL",
    "Price (THB)",
    "Product Description",
    "Main Image URL",
    "Shop ID",
    "Item ID",
    "Brand",
    "Category",
    "Source Category",
    "Best Seller Rank in Source Category",
    "Product Condition",
    "Data Status",
    "DateTime",
    "Sold Label",
    "Sold Count (displayed)",
    "Product Page Sold Label",
    "Stock Count (displayed)",
    "Stock Availability",
    "Stock by Option",
)

# ชีต Debug: ที่มาของข้อมูลและหลักฐาน ใช้ตรวจสคริปต์ (จับคู่กับตารางหลักด้วย Shop ID + Item ID)
DEBUG_COLUMNS = (
    "No.",
    "Shop ID",
    "Item ID",
    "Product Name",
    "Original URL",
    "Source Page URL",
    "Page",
    "Price Source",
    "Image Source",
    "Brand Source",
    "Category Source",
    "Classification",
    "Condition Evidence",
    "Stock Evidence",
    "Stock Scope",
    "Stock Method",
    "Max Quantity (probe)",
    "Brand (ตามหน้าเว็บ)",
)

HYPERLINK_COLUMNS = {"Product URL": "url", "Main Image URL": "main_image_url"}
WRAP_COLUMNS = {"Product Name", "Product Description", "Category"}


def write_sheet(sheet, rows, columns=MAIN_COLUMNS):

    sheet.append(list(columns))

    for number, row in enumerate(rows, start=1):

        values = [
            number if header == "No." else COLUMN_SPECS[header][1](row)
            for header in columns
        ]

        sheet.append([safe_text(value) for value in values])

        excel_row = sheet.max_row

        for index, header in enumerate(columns, start=1):
            field = HYPERLINK_COLUMNS.get(header)
            if field and row.get(field):
                cell = sheet.cell(row=excel_row, column=index)
                cell.hyperlink = row[field]
                cell.style = "Hyperlink"

        wrap = {index for index, header in enumerate(columns, start=1) if header in WRAP_COLUMNS}
        for cell in sheet[excel_row]:
            cell.alignment = Alignment(vertical="top", wrap_text=cell.column in wrap)

    # Header Style

    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(fill_type="solid", fgColor="305496")

    for index, header in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = COLUMN_SPECS[header][0]

    sheet.freeze_panes = "D2"

    sheet.auto_filter.ref = sheet.dimensions


# ==========================================================
# 30. SAFE SAVE
# ==========================================================

def safe_save(book, path):

    temp = path.with_suffix(".tmp.xlsx")

    temp_saved = False
    try:

        book.save(temp)
        temp_saved = True

        temp.replace(path)

        return path

    except PermissionError:

        print(

            "[WARNING] กรุณาปิดไฟล์ Excel:",

            path.name

        )

        if temp_saved:
            backup = path.with_name(f"{path.stem}_backup_{uuid4().hex[:6]}.xlsx")
            try:
                temp.replace(backup)
                print("[BACKUP SAVED]", backup)
                return backup
            except OSError as error:
                print("[BACKUP ERROR]", error)
        return None

    except OSError as error:

        print("[SAVE ERROR]", error)

        return False

    finally:

        book.close()


def detail_read(row):
    """True when the product page was read (complete or with some fields missing)."""
    status = row.get("status") or ""
    return status == "Complete" or status.startswith("Missing")


def group_products(rows):
    grouped = {}
    for row in rows:
        key = (str(row["shop_id"]), str(row["item_id"]))
        grouped.setdefault(key, []).append(row)
    return grouped


def merge_product_group(group):
    # Prefer a detail row, then the row with the most core fields.
    ranked = sorted(
        group,
        key=lambda row: (
            row.get("classification") == "Unavailable",
            row.get("status") != "Link collected",
            row.get("classification") == "Category Product",
            sum(bool(row.get(field)) for field in CORE_FIELDS),
            row.get("datetime") or "",
        ),
        reverse=True,
    )
    primary = ranked[0]
    merged = dict(primary)
    for row in ranked[1:]:
        fill_blank_fields(merged, row)
    # When duplicate cards show different counts, retain the lowest observed value.
    observed = [row for row in group if row.get("sold_count") is not None]
    if observed:
        sold_row = min(observed, key=lambda row: row["sold_count"])
        merged["sold_count"] = sold_row["sold_count"]
        merged["sold_label"] = sold_row.get("sold_label", "")
    if merged.get("classification") == "Category Product":
        update_status(merged)
    return primary, merged


def ranked_category_keys(rows):
    """Keep each listing's first position in Shopee's displayed order."""
    categories = {}
    for row in rows:
        label = row.get("source_category") or row.get("category") or "Unknown"
        key = (str(row["shop_id"]), str(row["item_id"]))
        categories.setdefault(label, {}).setdefault(key, None)
    return categories


def ranked_detail_candidates(raw_rows):
    grouped = group_products(raw_rows)
    primary_rows = {}
    for key, group in grouped.items():
        primary_rows[key], _ = merge_product_group(group)
    for label, keys in ranked_category_keys(raw_rows).items():
        print(f"ตรวจรายการสินค้าขายดีในหมวด {label} จาก {len(keys)} รายการ")
        accepted = 0
        for key in keys:
            row = primary_rows[key]
            # The caller updates this row and keeps one visit per listing per run.
            if row["classification"] not in {"Category Product", "Unavailable", "Excluded"}:
                yield row
            if is_confirmed_new(row):
                accepted += 1
                if accepted >= TOP_PER_CATEGORY:
                    break


def build_top_rows(raw_rows, unique_rows):
    products = {
        (str(row["shop_id"]), str(row["item_id"])): row for row in unique_rows
    }
    top = {}
    for label, keys in ranked_category_keys(raw_rows).items():
        top[label] = [
            dict(products[key], source_category=label, bestseller_rank=rank)
            for rank, key in enumerate(keys, start=1)
            if is_confirmed_new(products[key])
        ][:TOP_PER_CATEGORY]
    return top


def save_results(raw_rows, run_id, reason, *, selected_rows_by_category=None):
    unique_rows = []
    duplicates = []
    for group in group_products(raw_rows).values():
        primary, merged = merge_product_group(group)
        unique_rows.append(merged)
        duplicates.extend(row for row in group if row is not primary)
    unavailable_rows = [row for row in unique_rows if row["classification"] == "Unavailable"]
    excluded_rows = [row for row in unique_rows if row["classification"] == "Excluded"]

    top_by_category = (
        build_top_rows(raw_rows, unique_rows) if selected_rows_by_category is None
        else selected_rows_by_category
    )
    category_rows = [row for top_rows in top_by_category.values() for row in top_rows]
    unknown_rows = [
        row for row in unique_rows
        if row.get("sold_count") is None and row["classification"] != "Unavailable"
    ]

    review_rows = [

        row for row in unique_rows

        if row["classification"] == "Review"

    ]

    raw_path = OUTPUT_DIR / (

        f"mobile_bestsellers_raw_no_dedup_{run_id}.xlsx"

    )

    filtered_path = OUTPUT_DIR / (

        f"mobile_bestsellers_top{TOP_PER_CATEGORY}_{run_id}.xlsx"

    )

    # RAW WORKBOOK

    raw_book = Workbook()

    raw_sheet = raw_book.active

    raw_sheet.title = "Raw Products"

    write_sheet(raw_sheet, raw_rows, RAW_COLUMNS)

    # FILTERED WORKBOOK

    filtered_book = Workbook()

    products = filtered_book.active

    products.title = f"Top {TOP_PER_CATEGORY}"

    write_sheet(products, category_rows)
    write_sheet(filtered_book.create_sheet("Sold unknown"), unknown_rows)

    review_sheet = filtered_book.create_sheet(
        "Review"
    )

    write_sheet(review_sheet, review_rows)

    write_sheet(filtered_book.create_sheet("Duplicates"), duplicates)
    write_sheet(filtered_book.create_sheet("Unavailable"), unavailable_rows)
    write_sheet(filtered_book.create_sheet("Excluded"), excluded_rows)

    # ชีตแยกหมวดมีประโยชน์เมื่อมีหลายหมวด ถ้ามีหมวดเดียวจะซ้ำกับชีต Top
    if len(top_by_category) > 1:
        for number, (label, rows) in enumerate(top_by_category.items(), 1):
            leaf = re.split(r"\s*[>›»]\s*", label)[-1]
            leaf = re.sub(r'[\\/*?:\[\]]', "_", leaf).strip().strip("'") or "Unknown"
            title = f"{number:03d} {leaf}"[:31]
            write_sheet(filtered_book.create_sheet(title), rows)

    # ที่มาของข้อมูลแต่ละแถว (ย้ายออกจากตารางหลัก)
    write_sheet(filtered_book.create_sheet("Debug"), unique_rows, DEBUG_COLUMNS)

    # SUMMARY

    for book, summary_rows in ((raw_book, raw_rows), (filtered_book, unique_rows)):

        summary = book.create_sheet("Summary")

        summary.append([

            "รายการ",

            "จำนวน",

            "ความครบถ้วน (%)"

        ])

        total = len(summary_rows)

        summary.append([
            "ข้อมูลทั้งหมด",
            total
        ])

        summary.append(["รายการซ้ำส่วนเกินใน Raw", len(duplicates)])
        summary.append(["รายการขายไม่พบสินค้า", len(unavailable_rows)])
        summary.append(["จำนวนรายการสูงสุดต่อหมวด", TOP_PER_CATEGORY])
        summary.append([f"แถวสินค้ามือ 1 ใน Top {TOP_PER_CATEGORY}", len(category_rows)])
        summary.append([f"แถว Top {TOP_PER_CATEGORY} ที่หน้าเว็บแสดงยอดขายเป็นตัวเลขเต็ม",
                        sum(exact_sold_fields(row)[0] is not None for row in category_rows)])
        summary.append(["จำนวนรายการขายที่ไม่พบยอดขาย", len(unknown_rows)])
        summary.append([f"แถว Top {TOP_PER_CATEGORY} ที่มีจำนวนสต็อกแสดงบนหน้าสินค้า",
                        sum(row.get("stock_count") is not None for row in category_rows)])
        for label, rows in top_by_category.items():
            summary.append([f"Top {TOP_PER_CATEGORY} สินค้าขายดี - {label}", len(rows)])

        # Completeness is measured on rows whose product page was read.
        # Rows that only have a listing link were never opened (by design, the run
        # opens product pages only until the Top list is full), so they are counted
        # separately instead of lowering every percentage.
        opened_rows = [row for row in summary_rows if detail_read(row)]
        summary.append(["อ่านหน้าสินค้าแล้ว", len(opened_rows)])
        summary.append([
            "เก็บแค่ลิงก์ (ยังไม่เปิดหน้าสินค้า)",
            sum(row.get("status") == "Link collected" for row in summary_rows),
        ])
        summary.append(["สินค้าที่ไม่ใช่เครื่องจริง (Excluded)",
                        sum(row.get("classification") == "Excluded" for row in summary_rows)])

        fields = {
            "ชื่อสินค้า": "name",
            "ลิงก์สินค้า": "url",
            "ราคาสินค้า": "price",
            "คำอธิบายสินค้า": "description",
            "Main Image URL": "main_image_url",
            "Brand": "brand",
            "Category": "category",
        }
        for heading, rows in (
            (f"ความครบถ้วนใน Top {TOP_PER_CATEGORY} ({len(category_rows)} แถว)", category_rows),
            (f"ความครบถ้วนในแถวที่อ่านหน้าสินค้าแล้ว ({len(opened_rows)} แถว)", opened_rows),
        ):
            summary.append([])
            summary.append([heading, "จำนวน", "ความครบถ้วน (%)"])
            for cell in summary[summary.max_row]:
                cell.font = Font(bold=True)
            counts = [(label, sum(bool(row.get(field)) for row in rows)) for label, field in fields.items()]
            counts.append((
                "ข้อมูลหลักครบ (ไม่นับ Brand)",
                sum(all(row.get(field) for field in CORE_FIELDS) for row in rows),
            ))
            for label, count in counts:
                summary.append([label, count, count / len(rows) if rows else 0])
                summary.cell(row=summary.max_row, column=3).number_format = "0.00%"
        summary.append([])

        # Brand Source Summary

        direct_brand_count = sum(

            bool(row.get("brand"))

            and "inferred" not in row.get(
                "brand_source", ""
            )

            for row in summary_rows

        )

        name_brand_count = sum(

            row.get("brand_source")

            == "Product Name (inferred)"

            for row in summary_rows

        )

        summary.append([

            "Brand จากข้อมูลสินค้าโดยตรง",

            direct_brand_count

        ])

        summary.append([

            "Brand จาก Product Name",

            name_brand_count

        ])

        summary.append([

            "รายการสินค้าในหมวด",

            sum(row["classification"] == "Category Product" for row in summary_rows)

        ])

        summary.append([

            "Review",

            sum(row["classification"] == "Review" for row in summary_rows)

        ])

        summary.append([
            "ตัดสินค้าซ้ำ",
            "เก็บทุกรายการ" if book is raw_book else "Shop ID + Item ID"
        ])

        summary.append([
            "สถานะ",
            reason
        ])

        for cell in summary[1]:

            cell.font = Font(

                bold=True,

                color="FFFFFF"

            )

            cell.fill = PatternFill(

                fill_type="solid",

                fgColor="305496"

            )

        summary.column_dimensions["A"].width = 45

        summary.column_dimensions["B"].width = 65

        summary.column_dimensions["C"].width = 25

    raw_saved = safe_save(
        raw_book,
        raw_path
    )

    filtered_saved = safe_save(
        filtered_book,
        filtered_path
    )

    return (

        raw_saved or raw_path,

        filtered_saved or filtered_path,

        bool(raw_saved),

        bool(filtered_saved)

    )
