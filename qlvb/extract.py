"""Nhận dạng chữ tiếng Việt bằng Tesseract (chạy offline, không cần khoá API).

Tesseract chỉ ra văn bản thô: toàn bộ chữ được đưa vào phần nội dung để người dùng soát lại,
hoặc sửa file *_truong.json rồi xuất lại bằng --truong.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import numpy as np

FIELDS = [
    "co_quan_chu_quan", "co_quan_ban_hanh", "so_ky_hieu", "dia_danh", "ngay_thang_nam",
    "ten_loai", "trich_yeu", "can_cu", "noi_dung", "chuc_vu_nguoi_ky", "quyen_han_ky",
    "ho_ten_nguoi_ky", "noi_nhan",
]

# nơi cài mặc định trên Windows khi tesseract.exe không nằm trong PATH
_WIN_CANDIDATES = [
    Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    Path(os.getenv("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe",
    Path(os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Tesseract-OCR" / "tesseract.exe",
]


class OcrError(RuntimeError):
    """Thiếu Tesseract / pytesseract / gói tiếng Việt."""


def find_tesseract() -> str | None:
    """Đường dẫn tesseract: biến TESSERACT_CMD, PATH, rồi các thư mục cài mặc định."""
    env = os.getenv("TESSERACT_CMD")
    if env and Path(env).is_file():
        return env
    found = shutil.which("tesseract")
    if found:
        return found
    for c in _WIN_CANDIDATES:
        if c.is_file():
            return str(c)
    return None


def check_ocr(lang: str = "vie") -> None:
    """Kiểm tra sớm, trước khi xử lý ảnh, để báo lỗi ngắn gọn."""
    try:
        import pytesseract
    except ImportError as e:
        raise OcrError("Thiếu gói pytesseract: chạy 'pip install -r requirements.txt'.") from e
    cmd = find_tesseract()
    if not cmd:
        raise OcrError("Không tìm thấy Tesseract. Cài Tesseract (kèm gói tiếng Việt 'vie') "
                       "hoặc đặt biến TESSERACT_CMD trỏ tới tesseract.exe.")
    pytesseract.pytesseract.tesseract_cmd = cmd
    langs = pytesseract.get_languages(config="")
    if lang not in langs:
        raise OcrError(f"Tesseract tại '{cmd}' chưa có gói ngôn ngữ '{lang}' "
                       f"(đang có: {', '.join(langs)}). Tải {lang}.traineddata vào thư mục tessdata.")


def extract_with_tesseract(pages: list[np.ndarray]) -> dict:
    """OCR thô, đưa cả vào phần nội dung để người dùng tự chỉnh."""
    import pytesseract

    check_ocr()
    # bỏ dấu/chữ ký màu (lấy kênh sáng nhất) trước khi OCR
    text = "\n".join(pytesseract.image_to_string(p.max(axis=2) if p.ndim == 3 else p, lang="vie")
                     for p in pages)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    data = {k: [] if k in ("can_cu", "noi_dung", "noi_nhan") else "" for k in FIELDS}
    data["noi_dung"] = paras
    data["do_tin_cay"] = "thap"
    data["cho_khong_doc_duoc"] = ["Chế độ Tesseract không tự tách thể thức, cần soát lại."]
    return data


def extract(pages: list[np.ndarray], engine: str = "tesseract") -> dict:
    return extract_with_tesseract(pages)
