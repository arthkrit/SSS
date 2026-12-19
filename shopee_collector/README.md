# Shopee Mobile & Tablet Bestsellers Collector

เก็บข้อมูลสินค้าขายดี Top 10 หมวด **มือถือและแท็บเล็ต** ของ Shopee Thailand ด้วย Selenium (กึ่งอัตโนมัติ)
แล้วบันทึกเป็นไฟล์ Excel ใหม่ทุกครั้งที่รัน

## สิ่งที่ต้องมี

- Python 3 และ Google Chrome
- ติดตั้งไลบรารี:

```bash
pip install selenium beautifulsoup4 openpyxl keyring
```

`keyring` ใช้เฉพาะตอนเปิดแจ้งเตือน Telegram เท่านั้น

## วิธีรัน

รันจากโฟลเดอร์โปรเจกต์ (โฟลเดอร์ที่มีไฟล์ `shopee_mobile_bestsellers10สินค้า.py`)
ใช้ได้ 2 แบบ ผลเหมือนกัน:

```bash
python shopee_mobile_bestsellers10สินค้า.py
python -m shopee_collector
```

### ครั้งแรก: เตรียมโปรไฟล์ Chrome

```bash
python shopee_mobile_bestsellers10สินค้า.py --prepare-profile
```

Chrome จะเปิดขึ้นมา ให้ล็อกอิน Shopee (ถ้าระบบขอ) จนเห็นหน้าหมวดมือถือและแท็บเล็ต แล้วกลับมากด Enter
โปรไฟล์จะถูกเก็บไว้ที่ `shopee_schedule_chrome_profile/` และใช้ซ้ำในการรันครั้งต่อไป

### ตัวเลือกคำสั่ง

| คำสั่ง | ทำอะไร |
|---|---|
| *(ไม่ใส่ตัวเลือก)* | เก็บข้อมูลหมวดหลัก มือถือและแท็บเล็ต |
| `--category-id 11045117` | เก็บเฉพาะหมวดโทรศัพท์มือถือ |
| `--category-id 11045118` | เก็บเฉพาะหมวดแท็บเล็ต |
| `--menu` | เปิดเมนู: เริ่มเก็บใหม่ / อ่านรายละเอียดต่อจาก Checkpoint / เติมข้อมูลที่ว่าง / แปลง Checkpoint เป็น Excel แบบออฟไลน์ |
| `--prepare-profile` | เปิด Chrome เพื่อล็อกอินและบันทึกโปรไฟล์ |
| `--setup-telegram` | ผูกแชท Telegram ส่วนตัวเพื่อรับแจ้งเตือนเมื่อรันเสร็จ (วาง Bot Token จาก BotFather) |
| `--setup-telegram-clipboard` | เหมือนข้างบน แต่อ่าน Bot Token จากคลิปบอร์ด Windows |
| `--help` | แสดงตัวเลือกทั้งหมด |

ตอนเริ่ม โปรแกรมจะถามยืนยันว่าได้รับอนุญาตให้เก็บข้อมูล ให้พิมพ์ `y`
ระหว่างรันจะพักเป็นช่วงๆ (ทุก 15 สินค้า พัก 5 นาที) กด `Ctrl+C` เพื่อยกเลิก

### ผลลัพธ์

ไฟล์จะอยู่ใน `shopee_mobile_bestsellers_output/`:

- `mobile_bestsellers_top10_<run_id>.xlsx` ผล Top 10 ที่ตัดสินค้าซ้ำแล้ว
- `mobile_bestsellers_raw_no_dedup_<run_id>.xlsx` ข้อมูลดิบทุกรายการที่เจอ
- `mobile_bestsellers_checkpoint_no_dedup_<run_id>.json` จุดบันทึกความคืบหน้า ใช้กู้คืนผ่าน `--menu` ถ้ารันค้าง
- `debug/<run_id>/` ไฟล์ช่วยตรวจปัญหาเมื่ออ่านหน้าสินค้าไม่สำเร็จ

แท็บในไฟล์ Top 10:

- **Top 10** สินค้ามือ 1 เรียงตามลำดับขายดีของ Shopee
- **Excluded** สินค้าที่ไม่ใช่เครื่องจริง เช่น กล่องเปล่า, "not for sale", เครื่องจำลอง, ค่ามัดจำ (คำที่ใช้กรองอยู่ใน `NOT_DEVICE_PATTERN` ใน `config.py`)
- **Review** แถวที่ยังเก็บแค่ลิงก์ หรือยืนยันชื่อสินค้าไม่ได้
- **Summary** ความครบถ้วนแยกเป็น 2 ส่วน: ใน Top 10 และในแถวที่อ่านหน้าสินค้าแล้ว
  แถวที่เก็บแค่ลิงก์ไม่ถูกนำมาหาร เพราะโปรแกรมเปิดหน้าสินค้าแค่จนได้ Top 10 ครบ

ยอดขายเป็นตัวเลขปัดเศษตามที่ Shopee แสดง (เช่น "5พัน+") Shopee ไม่แสดงยอดขายที่แน่นอน

## Test

ทดสอบฟังก์ชันที่ไม่ต้องเปิดเว็บ (อ่านยอดขาย, เดายี่ห้อ, กรองสินค้า, เขียน Excel):

```bash
pip install pytest
python -m pytest
```

## หน้าที่ของแต่ละไฟล์

| ไฟล์ | หน้าที่ |
|---|---|
| `config.py` | ค่าตั้งค่าทั้งหมด: โฟลเดอร์ผลลัพธ์, หมวดที่เก็บ, จำนวน Top, เวลารอ/พัก, selectors และ regex |
| `text_utils.py` | จัดข้อความ, สร้างรหัสสินค้าจากลิงก์, เดายี่ห้อจากชื่อสินค้า, แยกสินค้าหลักกับอุปกรณ์เสริม, ตรวจลิงก์รูป, อ่านรหัสหมวดจากลิงก์ |
| `sold_stock.py` | อ่านยอดขาย, จำนวนสต็อก และสต็อกของแต่ละตัวเลือกสินค้า (สี/ความจุ) |
| `page_access.py` | อ่านสถานะหน้าเว็บ, ตรวจว่าถูกบล็อก/ต้องยืนยันตัวตน/สินค้าไม่มีแล้วหรือไม่ |
| `product_parse.py` | อ่านชื่อ, ราคา, คำอธิบาย, ยี่ห้อ, หมวด และรูปหลักจากหน้าสินค้า (JSON-LD, meta, HTML) |
| `product_detail.py` | สร้างแถวข้อมูลสินค้า, เปิดหน้าสินค้าแล้วดึงรายละเอียด, ตรวจว่าเป็นสินค้าใหม่, บันทึกไฟล์ debug |
| `listing.py` | เลื่อนหน้ารายการเก็บลิงก์สินค้า, เปลี่ยนหน้า, เลือกเรียงตามขายดี, วนอ่านสินค้าเป็นชุด |
| `excel_export.py` | บันทึก Checkpoint, รวมสินค้าซ้ำ, จัดอันดับ Top และเขียนไฟล์ Excel |
| `browser.py` | เปิด Chrome ด้วยโปรไฟล์เฉพาะ และขั้นตอน `--prepare-profile` |
| `collector.py` | ตัวคุมการเก็บข้อมูลทั้งรอบ: วนตามหมวด, พักเป็นชุด, สรุปผล |
| `recovery.py` | เมนู `--menu` สำหรับกู้คืนงานจาก Checkpoint |
| `telegram_notify.py` | ผูกแชท Telegram (เก็บ token ใน Windows Credential Manager) และส่งสรุปผลเมื่อรันเสร็จ |
| `cli.py` | อ่านตัวเลือกคำสั่งและเรียกส่วนที่เกี่ยวข้อง |
| `__main__.py` | ทำให้รัน `python -m shopee_collector` ได้ |

ลำดับการเรียกใช้ (ไฟล์บนใช้ไฟล์ล่าง):
`cli` → `collector` / `recovery` / `telegram_notify` → `listing` / `excel_export` / `browser` → `product_detail` → `product_parse` / `page_access` / `sold_stock` → `text_utils` → `config`

## ปรับค่าที่ใช้บ่อย

แก้ใน `config.py`:

- `TOP_PER_CATEGORY` จำนวนสินค้าต่อหมวด (ค่าเริ่มต้น 10)
- `PRODUCTS_PER_BATCH`, `BATCH_PAUSE_SECONDS` จำนวนสินค้าต่อชุด และเวลาพักระหว่างชุด
- `MOBILE_TARGETS` รายการหมวดที่เลือกได้
