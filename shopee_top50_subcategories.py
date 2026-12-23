# ==========================================================
# SHOPEE MAIN CATEGORY BESTSELLERS TOP 50 COLLECTOR
# Launcher: the code lives in the shopee_top50 package.
#
#   python shopee_top50_subcategories.py [options]
#   python -m shopee_top50 [options]
# ==========================================================

from shopee_top50.cli import run_cli


if __name__ == "__main__":
    raise SystemExit(run_cli())
