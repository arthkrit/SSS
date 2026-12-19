"""Chrome browser setup and profile preparation."""

from selenium import webdriver
from selenium.common.exceptions import WebDriverException

from .config import CHROME_PROFILE, MOBILE_TABLET_CATEGORY_ID, MOBILE_TABLET_CATEGORY_URL
from .text_utils import category_ids
from .page_access import read_page, stop_reason

def open_collector_browser():
    options = webdriver.ChromeOptions()
    options.page_load_strategy = "eager"
    options.add_argument(f"--user-data-dir={CHROME_PROFILE}")
    driver = webdriver.Chrome(options=options)
    try:
        driver.set_page_load_timeout(45)
        driver.set_script_timeout(20)
        driver.maximize_window()
    except WebDriverException:
        driver.quit()
        raise
    return driver


def prepare_chrome_profile():
    driver = open_collector_browser()
    try:
        driver.get(MOBILE_TABLET_CATEGORY_URL)
        print("เข้าสู่ระบบ Shopee ใน Chrome หน้าต่างนี้หากระบบขอ แล้วกลับมาที่หมวดมือถือและแท็บเล็ต")
        input("เมื่อเห็นหน้าหมวดแล้วกด Enter เพื่อปิด Chrome และบันทึกโปรไฟล์: ")
        page = read_page(driver)
        if stop_reason(page) or category_ids(page["url"]) != (MOBILE_TABLET_CATEGORY_ID,):
            print("ยังยืนยันหน้าหมวดไม่ได้ กรุณารัน --prepare-profile อีกครั้งเพื่อเตรียมโปรไฟล์")
            return 1
        print("เตรียมโปรไฟล์ Chrome แล้ว")
        return 0
    finally:
        driver.quit()
