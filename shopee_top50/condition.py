"""Decide whether a product is new (มือ 1) from itemCondition, title and description."""

import re


NEW_TITLE = re.compile(
    r"มือ\s*(?:1(?![0-9])|หนึ่ง)|เครื่องใหม่"
    r"|สินค้าใหม่\s*100\s*%|\bbrand new\b",
    re.I,
)
NEW_DESCRIPTION = re.compile(
    r"(?:สภาพ(?:สินค้า|เครื่อง)?\s*[:：]\s*(?:ใหม่|มือ\s*(?:1(?![0-9])|หนึ่ง)|new\b)"
    r"|(?:สินค้า|ตัวเครื่อง|เครื่องนี้)\s*(?:เป็น|สภาพ)\s*(?:เครื่องใหม่|มือ\s*(?:1(?![0-9])|หนึ่ง))"
    r"|สินค้าใหม่\s*100\s*%|\bcondition\s*[:：]\s*(?:new|brand new)\b)",
    re.I,
)
NON_NEW_TEXT = re.compile(
    r"มือ\s*(?:2(?![0-9])|สอง)|เครื่อง(?:โชว์|สาธิต|รีเฟอร์บิช|ปรับสภาพ)"
    r"|(?:ไม่ใช่|เหมือน|เทียบเท่า)\s*(?:สินค้า)?(?:เครื่องใหม่|มือ\s*(?:1(?![0-9])|หนึ่ง))"
    r"|\b(?:pre[- ]?owned|second[- ]?hand|refurbished|open[- ]box|renewed)\b",
    re.I,
)
NON_NEW_DESCRIPTION = re.compile(
    r"(?:สภาพ(?:สินค้า|เครื่อง)?\s*[:：]\s*(?:ใช้แล้ว|ผ่านการใช้งาน|used\b)"
    r"|(?:สินค้า|ตัวเครื่อง|เครื่องนี้)\s*(?:เป็น|เคย)\s*(?:สินค้าที่)?(?:ใช้แล้ว|ผ่านการใช้งาน)"
    r"|\bcondition\s*[:：]\s*used\b)",
    re.I,
)


def read_structured_conditions(product):
    conditions = []
    branches = [product]
    while branches:
        branch = branches.pop()
        if isinstance(branch, list):
            branches.extend(branch)
        elif isinstance(branch, dict):
            condition = branch.get("itemCondition")
            if isinstance(condition, dict):
                condition = condition.get("@id") or condition.get("name")
            if isinstance(condition, str):
                conditions.append(condition)
            branches.extend(branch[key] for key in ("offers", "hasVariant") if key in branch)
    return conditions


def product_condition(row):
    name = row.get("name") or ""
    description = row.get("description") or ""
    conditions = {
        re.split(r"[/#]", value.strip().casefold())[-1]
        for value in row.get("declared_conditions", [])
    }
    non_new = conditions & {"usedcondition", "refurbishedcondition", "damagedcondition", "used", "refurbished"}
    if non_new:
        return "มือ 2 หรือปรับสภาพ", "itemCondition: " + ", ".join(sorted(non_new))

    for pattern, value, source in (
        (NON_NEW_TEXT, name, "ชื่อสินค้า"),
        (NON_NEW_TEXT, description, "คำอธิบาย"),
        (NON_NEW_DESCRIPTION, description, "คำอธิบาย"),
    ):
        match = pattern.search(value)
        if match:
            return "ต้องตรวจสภาพ", f"{source}: {match.group()}"

    if conditions & {"newcondition", "new"}:
        return "มือ 1", "itemCondition: NewCondition"
    for pattern, value, source in (
        (NEW_TITLE, name, "ชื่อสินค้า"),
        (NEW_DESCRIPTION, description, "คำอธิบาย"),
    ):
        match = pattern.search(value)
        if match:
            # A negation immediately before a condition claim makes it ambiguous.
            before = value[max(0, match.start() - 12):match.start()]
            if re.search(r"(?:ไม่ใช่|ไม่เป็น|ไม่ใช่สินค้า|not)\s*$", before, re.I):
                return "ต้องตรวจสภาพ", f"{source}: {before.strip()} {match.group()}"
            return "มือ 1", f"{source}: {match.group()}"
    return "ไม่ระบุสภาพ", ""


def is_confirmed_new(row):
    return row.get("classification") == "Category Product" and product_condition(row)[0] == "มือ 1"
