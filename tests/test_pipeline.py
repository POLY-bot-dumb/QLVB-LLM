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
