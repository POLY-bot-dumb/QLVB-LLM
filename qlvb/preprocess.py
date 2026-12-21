"""Tiền xử lý ảnh văn bản: chỉnh nghiêng, xoá watermark, phục hồi mực nhòe."""
from __future__ import annotations

from pathlib import Path

import cv2
import pymupdf as fitz
import numpy as np

IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def load_pages(path: str | Path, dpi: int = 300) -> list[np.ndarray]:
    """Đọc PDF (mỗi trang một ảnh) hoặc file ảnh, trả về list ảnh BGR."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        pages = []
        with fitz.open(path) as doc:
            for page in doc:
                pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csRGB)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3)
                pages.append(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))
        return pages
    if ext in IMG_EXT:
        data = np.fromfile(str(path), dtype=np.uint8)  # hỗ trợ đường dẫn tiếng Việt
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Không đọc được ảnh: {path}")
        return [img]
    raise ValueError(f"Định dạng không hỗ trợ: {ext}")


def remove_colored_marks(img: np.ndarray, sat_thresh: int = 60) -> np.ndarray:
    """Xoá dấu đỏ/xanh, watermark màu: điểm ảnh bão hoà màu cao -> trắng."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = (hsv[..., 1] > sat_thresh) & (hsv[..., 2] > 60)
    out = img.copy()
    out[mask] = 255
    return out


def normalize_background(gray: np.ndarray) -> np.ndarray:
    """Chia cho nền ước lượng để khử bóng, ố vàng, vệt sáng không đều."""
    k = max(31, (min(gray.shape) // 30) | 1)
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    bg = cv2.medianBlur(bg, 21)
    norm = cv2.divide(gray, bg, scale=255)
    return norm


def remove_gray_watermark(gray: np.ndarray, keep_below: int | None = None) -> np.ndarray:
    """Watermark xám nhạt sáng hơn mực chữ: đẩy các mức xám nhạt về trắng.

    Ngưỡng tự tính bằng Otsu trên phần không phải nền trắng.
    """
    if keep_below is None:
        non_bg = gray[gray < 245]
        if non_bg.size < 100:
            return gray
        t, _ = cv2.threshold(non_bg.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        keep_below = int(t)
    out = gray.copy()
    out[gray > keep_below] = 255
    return out


def restore_ink(gray: np.ndarray) -> np.ndarray:
    """Giảm nhòe: khử nhiễu, làm nét, nhị phân hoá thích nghi, nối nét đứt."""
    den = cv2.fastNlMeansDenoising(gray, None, h=12, templateWindowSize=7, searchWindowSize=21)
    blur = cv2.GaussianBlur(den, (0, 0), 2)
    sharp = cv2.addWeighted(den, 1.6, blur, -0.6, 0)
    bw = cv2.adaptiveThreshold(sharp, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 35, 15)
    # bỏ chấm nhiễu nhỏ
    inv = 255 - bw
    n, labels, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=8)
    small = np.where(stats[:, cv2.CC_STAT_AREA] < 6)[0]
    inv[np.isin(labels, small)] = 0
    return 255 - inv


def _row_score(bin_inv: np.ndarray, angle: float) -> float:
    h, w = bin_inv.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rot = cv2.warpAffine(bin_inv, m, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    prof = rot.sum(axis=1, dtype=np.float64)
    return float(np.var(prof))


def estimate_skew(gray: np.ndarray, max_angle: float = 20.0) -> float:
    """Ước lượng góc nghiêng (độ) bằng phép chiếu hàng: góc đúng làm dòng chữ thẳng hàng nhất."""
    scale = 1000 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    _, bin_inv = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    best, step = 0.0, 1.0
    candidates = np.arange(-max_angle, max_angle + 1e-6, step)
    best = max(candidates, key=lambda a: _row_score(bin_inv, a))
    for step in (0.2, 0.05):
        candidates = np.arange(best - step * 5, best + step * 5 + 1e-6, step)
        best = max(candidates, key=lambda a: _row_score(bin_inv, a))
    return float(best)


def rotate(img: np.ndarray, angle: float) -> np.ndarray:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    border = 255 if img.ndim == 2 else (255, 255, 255)
    return cv2.warpAffine(img, m, (nw, nh), flags=cv2.INTER_CUBIC, borderValue=border)


def clean_page(img: np.ndarray, binarize: bool = True) -> tuple[np.ndarray, dict]:
    """Toàn bộ quy trình cho một trang. Trả về (ảnh sạch, thông tin xử lý)."""
    info: dict = {}
    no_color = remove_colored_marks(img)
    gray = cv2.cvtColor(no_color, cv2.COLOR_BGR2GRAY)
    gray = normalize_background(gray)
    gray = remove_gray_watermark(gray)
    angle = estimate_skew(gray)
    info["goc_nghieng_do"] = round(angle, 2)
    if abs(angle) > 0.1:
        gray = rotate(gray, angle)
    if binarize:
        gray = restore_ink(gray)
    return gray, info
