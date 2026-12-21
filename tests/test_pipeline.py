import sys
from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from qlvb.cli import process  # noqa: E402
from qlvb.preprocess import clean_page, load_pages  # noqa: E402
import make_samples  # noqa: E402

EX = ROOT / "examples"


def setup_module():
    make_samples.messy_doc(); make_samples.signature(); make_samples.stamp(); make_samples.fields()


def test_deskew_recovers_angle():
    for f in ("van_ban_loi.jpg", "van_ban_loi.pdf"):
        _, info = clean_page(load_pages(EX / f)[0])
        assert abs(abs(info["goc_nghieng_do"]) - 7) < 0.5, info


def test_full_pipeline(tmp_path):
    log = process(str(EX / "van_ban_loi.pdf"), str(tmp_path), str(EX / "chu_ky_mau.png"),
                  str(EX / "dau_mau.png"), fields_json=str(EX / "truong_mau.json"))
    pdf = fitz.open(log["ket_qua"]["pdf"])
    text = pdf[0].get_text().replace("\u00ad", "-").replace("\xa0", " ").replace("\u037e", ";")
    for s in ("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "QUYẾT ĐỊNH", "Số: 15/2026/QĐ-UBND",
              "ngày 05 tháng 02 năm 2026", "Nơi nhận:", "TM. UỶ BAN NHÂN DÂN", "CHỦ TỊCH"):
        assert s in text, s
    assert len(pdf[0].get_images()) == 2  # chữ ký + dấu
    assert Path(log["ket_qua"]["docx"]).stat().st_size > 5000
    assert log["dau"]["sha256"] and log["nguon"]["sha256"]


def test_orientation_quarter_and_upside_down():
    import numpy as np
    img = load_pages(EX / "van_ban_loi.jpg")[0]
    for k in (1, 2, 3):
        _, info = clean_page(np.ascontiguousarray(np.rot90(img, k)))
        assert info.get("xoay_huong_do", 0) == (360 - 90 * k) % 360, (k, info)


def test_colored_watermark_keeps_black_text_and_marks():
    import numpy as np
    from qlvb.preprocess import clean_page_full
    img = np.full((2339, 1654, 3), 255, np.uint8)        # A4 300 dpi
    for y in range(300, 1900, 80):
        img[y:y + 14, 150:1500] = 20                      # dòng chữ đen
    img[250:1950, 700:900] = np.minimum(img[250:1950, 700:900], np.array((240, 200, 170), np.uint8))
    import cv2
    cv2.circle(img, (1200, 2100), 120, (40, 40, 220), 10)  # dấu đỏ
    r = clean_page_full(img, binarize=False)
    assert "phong_to" not in r["info"]
    band = r["chu"][300:314, 720:880]
    assert band.mean() < 100, band.mean()                 # chữ dưới watermark không bị thủng
    assert r["chu"][320:370, 720:880].mean() > 240         # watermark giữa các dòng đã bị xoá
    assert r["info"]["dau_chu_ky"]["co_dau_do"]
