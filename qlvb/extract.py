"""Nhận dạng chữ + tách các thành phần thể thức bằng LLM (Claude vision).

Có thể thay bằng Tesseract (chỉ ra văn bản thô) khi không có khoá API.
"""
from __future__ import annotations

import base64
import json
import os
import re

import cv2
import numpy as np

FIELDS = [
    "co_quan_chu_quan", "co_quan_ban_hanh", "so_ky_hieu", "dia_danh", "ngay_thang_nam",
    "ten_loai", "trich_yeu", "can_cu", "noi_dung", "chuc_vu_nguoi_ky", "quyen_han_ky",
    "ho_ten_nguoi_ky", "noi_nhan",
]

PROMPT = """Bạn là chuyên viên văn thư. Các ảnh sau là các trang của MỘT văn bản đã được làm sạch
(có thể còn vết nhòe, chữ mờ). Chữ in đã chuyển sang đen trắng; dấu đỏ, chữ ký và bút phê mực màu
được giữ nguyên màu. Không chép chữ trong con dấu, dấu "CÔNG VĂN ĐẾN" hay bút phê vào nội dung văn bản. Hãy đọc chính xác từng chữ tiếng Việt và trả về DUY NHẤT một JSON
với các khoá sau (thiếu thì để chuỗi rỗng hoặc mảng rỗng, KHÔNG được bịa nội dung):

{
  "co_quan_chu_quan": "tên cơ quan chủ quản (nếu có)",
  "co_quan_ban_hanh": "tên cơ quan ban hành",
  "so_ky_hieu": "ví dụ 12/2026/NĐ-CP (không kèm chữ 'Số:')",
  "dia_danh": "ví dụ Hà Nội",
  "ngay_thang_nam": "dạng dd/mm/yyyy",
  "ten_loai": "ví dụ NGHỊ ĐỊNH, QUYẾT ĐỊNH, THÔNG TƯ, CÔNG VĂN (rỗng nếu là công văn)",
  "trich_yeu": "trích yếu nội dung",
  "can_cu": ["mỗi dòng căn cứ một phần tử"],
  "noi_dung": ["mỗi đoạn một phần tử; giữ nguyên 'Điều 1.', 'Chương I', '1.', 'a)'"],
  "chuc_vu_nguoi_ky": "ví dụ BỘ TRƯỞNG",
  "quyen_han_ky": "TM., KT., TL., TUQ., Q. ... kèm tập thể/người đứng đầu nếu có, ví dụ 'KT. BỘ TRƯỞNG'",
  "ho_ten_nguoi_ky": "họ tên người ký",
  "noi_nhan": ["mỗi nơi nhận một phần tử, bỏ dấu '-' đầu dòng"],
  "co_chu_ky": true/false (có nét chữ ký ở phần người ký),
  "co_dau": true/false (có con dấu của cơ quan ban hành),
  "ghi_chu_ngoai_van_ban": ["dấu 'Công văn đến', số đến, bút phê viết tay... nếu có, ghi nguyên văn"],
  "do_tin_cay": "cao | trung_binh | thap",
  "cho_khong_doc_duoc": ["mô tả các chỗ chữ không đọc chắc chắn"]
}
Chữ nào không đọc được thì ghi [không rõ] tại chỗ đó."""


def _b64_png(img: np.ndarray, max_side: int = 2000) -> str:
    s = max_side / max(img.shape[:2])
    if s < 1:
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", img)
    return base64.b64encode(buf.tobytes()).decode()


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("LLM không trả về JSON")
    data = json.loads(m.group(0))
    for k in FIELDS:
        data.setdefault(k, [] if k in ("can_cu", "noi_dung", "noi_nhan") else "")
    return data


def extract_with_claude(pages: list[np.ndarray], model: str | None = None) -> dict:
    import anthropic

    client = anthropic.Anthropic()  # đọc ANTHROPIC_API_KEY
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64_png(p)}}
        for p in pages
    ]
    content.append({"type": "text", "text": PROMPT})
    msg = client.messages.create(
        model=model or os.getenv("QLVB_MODEL", "claude-sonnet-5-5"),
        max_tokens=8000,
        messages=[{"role": "user", "content": content}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return _parse_json(text)


def extract_with_tesseract(pages: list[np.ndarray]) -> dict:
    """Dự phòng: chỉ OCR thô, đưa cả vào phần nội dung để người dùng tự chỉnh."""
    import pytesseract

    # bỏ dấu/chữ ký màu (lấy kênh sáng nhất) trước khi OCR
    text = "\n".join(pytesseract.image_to_string(p.max(axis=2) if p.ndim == 3 else p, lang="vie")
                     for p in pages)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    data = {k: [] if k in ("can_cu", "noi_dung", "noi_nhan") else "" for k in FIELDS}
    data["noi_dung"] = paras
    data["do_tin_cay"] = "thap"
    data["cho_khong_doc_duoc"] = ["Chế độ Tesseract không tự tách thể thức, cần soát lại."]
    return data


def extract(pages: list[np.ndarray], engine: str = "auto", model: str | None = None) -> dict:
    if engine == "claude" or (engine == "auto" and os.getenv("ANTHROPIC_API_KEY")):
        return extract_with_claude(pages, model)
    return extract_with_tesseract(pages)
