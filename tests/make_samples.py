"""Tạo dữ liệu thử: văn bản giả có watermark, nhòe mực, lệch 7°; chữ ký và dấu MẪU."""
import json, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent.parent / "examples"
OUT.mkdir(exist_ok=True)
F = "C:/Windows/Fonts/times.ttf"; FB = "C:/Windows/Fonts/timesbd.ttf"

LINES = [
    ("UỶ BAN NHÂN DÂN XÃ MẪU", FB), ("Số: 15/2026/QĐ-UBND", F), ("", F),
    ("QUYẾT ĐỊNH", FB), ("Về việc ban hành quy chế quản lý văn bản điện tử", FB), ("", F),
    ("Căn cứ Luật Văn bản quy phạm pháp luật số 32/2026/QH16;", F),
    ("Điều 1. Ban hành kèm theo Quyết định này Quy chế quản lý văn bản điện tử.", F),
    ("Điều 2. Quyết định có hiệu lực kể từ ngày ký.", F),
    ("Điều 3. Văn phòng và các đơn vị liên quan chịu trách nhiệm thi hành.", F),
] * 2


def messy_doc():
    W, H = 2480, 3508
    img = Image.new("RGB", (W, H), (250, 247, 238))
    d = ImageDraw.Draw(img)
    y = 250
    for text, font in LINES:
        d.text((300, y), text, fill=(25, 25, 25), font=ImageFont.truetype(font, 58)); y += 120
    # watermark xám nhạt chéo
    wm = Image.new("L", (W, H), 0); dw = ImageDraw.Draw(wm)
    dw.text((300, 1500), "BẢN SAO - MẪU", fill=110, font=ImageFont.truetype(FB, 260))
    wm = wm.rotate(35, center=(W / 2, H / 2))
    gray = Image.new("RGB", (W, H), (185, 185, 185))
    img = Image.composite(gray, img, wm)
    # nhòe mực + vết bẩn
    img = img.filter(ImageFilter.GaussianBlur(2.2))
    d = ImageDraw.Draw(img)
    for i in range(40):
        x, yy = (i * 397) % W, (i * 811) % H
        d.ellipse((x, yy, x + 9, yy + 9), fill=(70, 70, 70))
    img = img.rotate(-7, expand=True, fillcolor=(255, 255, 255))
    img.save(OUT / "van_ban_loi.jpg", quality=70)
    img.save(OUT / "van_ban_loi.pdf", resolution=300)


def signature():
    im = Image.new("RGB", (600, 220), "white"); d = ImageDraw.Draw(im)
    pts = [(40 + t * 5, 120 + 60 * math.sin(t / 9) * math.cos(t / 23)) for t in range(105)]
    d.line(pts, fill=(20, 30, 120), width=6)
    d.text((200, 170), "MẪU", fill=(20, 30, 120), font=ImageFont.truetype(F, 36))
    im.save(OUT / "chu_ky_mau.png")


def stamp():
    S = 500; im = Image.new("RGB", (S, S), "white"); d = ImageDraw.Draw(im)
    red = (200, 20, 30)
    d.ellipse((10, 10, S - 10, S - 10), outline=red, width=14)
    d.ellipse((70, 70, S - 70, S - 70), outline=red, width=6)
    f = ImageFont.truetype(FB, 46)
    d.text((S / 2, S / 2), "DẤU MẪU\nKHÔNG HIỆU LỰC", fill=red, font=f, anchor="mm", align="center")
    im.save(OUT / "dau_mau.png")


def fields():
    data = {
        "co_quan_chu_quan": "", "co_quan_ban_hanh": "Uỷ ban nhân dân xã Mẫu",
        "so_ky_hieu": "15/2026/QĐ-UBND", "dia_danh": "Xã Mẫu", "ngay_thang_nam": "5/2/2026",
        "ten_loai": "Quyết định", "trich_yeu": "Về việc ban hành quy chế quản lý văn bản điện tử",
        "can_cu": ["Căn cứ Luật Văn bản quy phạm pháp luật số 32/2026/QH16;"],
        "noi_dung": ["Điều 1. Ban hành kèm theo Quyết định này Quy chế quản lý văn bản điện tử.",
                     "Điều 2. Quyết định có hiệu lực kể từ ngày ký.",
                     "Điều 3. Văn phòng và các đơn vị liên quan chịu trách nhiệm thi hành Quyết định này."],
        "chuc_vu_nguoi_ky": "Chủ tịch", "quyen_han_ky": "TM. Uỷ ban nhân dân",
        "ho_ten_nguoi_ky": "Nguyễn Văn Mẫu", "noi_nhan": ["Như Điều 3", "Lưu: VT"],
        "do_tin_cay": "cao", "cho_khong_doc_duoc": [],
    }
    (OUT / "truong_mau.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    messy_doc(); signature(); stamp(); fields(); print("Đã tạo mẫu trong", OUT)
