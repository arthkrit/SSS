# ==========================================================
# SHOPEE MOBILE AND TABLET BESTSELLERS TOP 10 COLLECTOR (MAIN CATEGORY)
# Python + Semi-Automated Selenium
#
# The code lives in the shopee_collector package next to this file:
#   config.py           settings, selectors, patterns
#   text_utils.py       text, product key, brand, image and category URL helpers
#   sold_stock.py       sold count, stock and variant stock
#   page_access.py      page state, block detection, access checks
#   product_parse.py    name, price, description, brand, category, image parsers
#   product_detail.py   product rows, detail extraction, condition checks
#   listing.py          listing pages, pagination, bestseller sort
#   excel_export.py     checkpoints and Excel output
#   browser.py          Chrome setup and profile preparation
#   collector.py        collection run
#   recovery.py         recovery menu
#   telegram_notify.py  Telegram pairing and notifications
#   cli.py              command-line options
#
# Run this file as before, or: python -m shopee_collector
# ==========================================================

from shopee_collector.cli import run_cli

if __name__ == "__main__":
    raise SystemExit(run_cli())
