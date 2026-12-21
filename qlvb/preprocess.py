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


def upscale_small(img: np.ndarray, target: int = 2000) -> tuple[np.ndarray, float]:
    """Ảnh nhỏ (ảnh chụp màn hình, ảnh gửi qua chat) được phóng lên để chữ đủ nét khi xử lý."""
    long_side = max(img.shape[:2])
    if long_side >= target * 0.75:
        return img, 1.0
    f = target / long_side
    return cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC), f


def _order_quad(pts: np.ndarray) -> np.ndarray:
    pts = pts.reshape(4, 2).astype(np.float32)
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], np.float32)


def find_page_quad(img: np.ndarray) -> np.ndarray | None:
    """Tìm 4 góc tờ giấy trong ảnh chụp (giấy sáng trên nền tối hơn). Không thấy thì trả về None."""
    h, w = img.shape[:2]
    scale = 800 / max(h, w)
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    # viền ảnh phải tối hơn rõ rệt so với giữa ảnh, nếu không thì đây là bản scan
    b = max(4, int(min(small.shape[:2]) * 0.03))
    border = np.concatenate([gray[:b].ravel(), gray[-b:].ravel(), gray[:, :b].ravel(), gray[:, -b:].ravel()])
    hh, ww = gray.shape
    centre = gray[hh // 4: 3 * hh // 4, ww // 4: 3 * ww // 4]
    if np.median(border) > np.median(centre) - 40:
        return None
    blur = cv2.GaussianBlur(gray, (7, 7), 0)
    _, th = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))
    cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    area = cv2.contourArea(c) / (hh * ww)
    if not 0.2 < area < 0.97:
        return None
    peri = cv2.arcLength(c, True)
    for eps in (0.02, 0.03, 0.05):
        approx = cv2.approxPolyDP(c, eps * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            return _order_quad(approx) / scale
    rect = cv2.boxPoints(cv2.minAreaRect(c))
    return _order_quad(rect) / scale


def warp_page(img: np.ndarray, quad: np.ndarray) -> np.ndarray:
    tl, tr, br, bl = quad
    w = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    h = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float32)
    m = cv2.getPerspectiveTransform(quad.astype(np.float32), dst)
    out = cv2.warpPerspective(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    # bỏ một dải mép mỏng còn sót nền bàn
    m_ = max(2, int(min(w, h) * 0.006))
    return out[m_:h - m_, m_:w - m_]


def chroma(img: np.ndarray) -> np.ndarray:
    i = img.astype(np.int16)
    return (i.max(axis=2) - i.min(axis=2)).astype(np.uint8)


def text_layer(img: np.ndarray) -> np.ndarray:
    """Ảnh xám chỉ giữ mực đen/xám.

    Lấy kênh sáng nhất của mỗi điểm ảnh: watermark màu, dấu đỏ, mực xanh đều sáng ở ít nhất
    một kênh nên thành nhạt, còn chữ đen nằm dưới watermark vẫn tối ở mọi kênh nên giữ nguyên
    (không bị thủng chữ như cách xoá điểm ảnh có màu trước đây).
    """
    return img.max(axis=2)


def white_balance(img: np.ndarray) -> np.ndarray:
    """Khử bóng và ám màu theo từng kênh, để màu dấu bị nhạt (ảnh chụp, ánh đèn vàng) rõ trở lại."""
    return cv2.merge([normalize_background(img[..., i]) for i in range(3)])


def mark_mask(img: np.ndarray, min_chroma: int = 75, min_chroma_red: int = 40) -> np.ndarray:
    """Mặt nạ dấu đỏ, chữ ký/bút phê mực màu.

    Watermark màu thường nhạt (độ đậm màu < 70) nên không lọt vào. Riêng màu đỏ (dấu) dùng
    ngưỡng thấp hơn vì dấu trên ảnh chụp điện thoại thường bị bạc màu.
    """
    wb = white_balance(img)
    c = chroma(wb)
    hue = cv2.cvtColor(wb, cv2.COLOR_BGR2HSV)[..., 0]
    red = (hue <= 12) | (hue >= 165)
    m = ((c >= min_chroma) | (red & (c >= min_chroma_red))).astype(np.uint8)
    if not m.any():
        return m.astype(bool)
    h, w = m.shape
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    min_area = max(8, int(h * w * 2e-6))
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area
    return keep[labels]


def describe_marks(img: np.ndarray, mask: np.ndarray) -> dict:
    """Thống kê vùng dấu/chữ ký mực màu để ghi vào nhật ký và báo cho AI."""
    if mask.sum() < 50:
        return {"co_dau_do": False, "co_muc_mau": False, "vung": []}
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hue = hsv[..., 0]
    red = mask & ((hue <= 12) | (hue >= 165))
    blue = mask & (hue >= 90) & (hue <= 140)
    h, w = mask.shape
    big = cv2.dilate(mask.astype(np.uint8), np.ones((25, 25), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(big, connectivity=8)
    regions = []
    for x, y, bw, bh, a in stats[1:]:
        if bw * bh < h * w * 0.0015:
            continue
        sub_r = red[y:y + bh, x:x + bw].sum()
        sub_b = blue[y:y + bh, x:x + bw].sum()
        regions.append({"x": int(x), "y": int(y), "rong": int(bw), "cao": int(bh),
                        "mau": "do" if sub_r >= sub_b else "xanh"})
    min_px = h * w * 1e-4
    return {"co_dau_do": bool(red.sum() > min_px), "co_muc_mau": bool(blue.sum() > min_px / 3), "vung": regions}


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
    """Giảm nhòe: khử nhiễu, làm nét, nhị phân hoá thích nghi, bỏ hạt nhiễu đứng lẻ (ảnh fax)."""
    den = cv2.fastNlMeansDenoising(gray, None, h=12, templateWindowSize=7, searchWindowSize=21)
    blur = cv2.GaussianBlur(den, (0, 0), 2)
    sharp = cv2.addWeighted(den, 1.6, blur, -0.6, 0)
    bw = cv2.adaptiveThreshold(sharp, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 35, 15)
    return 255 - remove_speckles(255 - bw)


def remove_speckles(inv: np.ndarray) -> np.ndarray:
    """Bỏ chấm nhỏ đứng một mình. Chấm nhỏ nằm sát chữ (dấu thanh, dấu chấm) được giữ lại."""
    h, w = inv.shape
    n, labels, stats, cent = cv2.connectedComponentsWithStats(inv, connectivity=8)
    if n <= 1:
        return inv
    unit = max(h, w) / 2339  # 1.0 ở trang A4 300 dpi
    area = stats[:, cv2.CC_STAT_AREA]
    tiny = area < max(4, int(6 * unit * unit))
    small = (area < max(10, int(40 * unit * unit))) & ~tiny
    small[0] = tiny[0] = False
    big = ~(small | tiny); big[0] = False
    near = cv2.dilate(big[labels].astype(np.uint8), np.ones((int(15 * unit) | 1,) * 2, np.uint8))
    cx = np.clip(cent[:, 0].astype(int), 0, w - 1); cy = np.clip(cent[:, 1].astype(int), 0, h - 1)
    isolated = small & (near[cy, cx] == 0)
    drop = tiny | isolated
    out = inv.copy()
    out[drop[labels]] = 0
    return out


def _row_score(bin_inv: np.ndarray, angle: float) -> float:
    h, w = bin_inv.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rot = cv2.warpAffine(bin_inv, m, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    prof = rot.sum(axis=1, dtype=np.float64)
    return float(np.var(prof))


def _small_bin(gray: np.ndarray, side: int = 1000) -> np.ndarray:
    scale = side / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    _, bin_inv = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return bin_inv


def estimate_skew(gray: np.ndarray, max_angle: float = 20.0) -> float:
    """Ước lượng góc nghiêng (độ) bằng phép chiếu hàng: góc đúng làm dòng chữ thẳng hàng nhất."""
    bin_inv = _small_bin(gray)
    candidates = np.arange(-max_angle, max_angle + 1e-6, 1.0)
    best = max(candidates, key=lambda a: _row_score(bin_inv, a))
    for step in (0.2, 0.05):
        candidates = np.arange(best - step * 5, best + step * 5 + 1e-6, step)
        best = max(candidates, key=lambda a: _row_score(bin_inv, a))
    return float(best)


def _horizontalness(bin_inv: np.ndarray) -> float:
    """Nối các ký tự theo chiều ngang: dòng chữ nằm ngang tạo thành vệt dài (tỉ lệ rộng/cao lớn)."""
    k = max(3, bin_inv.shape[1] // 100)
    d = cv2.dilate(bin_inv, np.ones((1, k), np.uint8))
    _, _, st, _ = cv2.connectedComponentsWithStats(d)
    st = st[1:]
    st = st[st[:, 4] > 20]
    if len(st) == 0:
        return 0.0
    w, h = st[:, 2].astype(float), st[:, 3].astype(float)
    return float(np.average(np.log((w + 1) / (h + 1)), weights=st[:, 4]))


def _upright_score(bin_inv: np.ndarray) -> float:
    """> 0 nếu chữ đứng thẳng, < 0 nếu lộn ngược.

    Trong mỗi dòng chữ tiếng Việt, phần trên dải chữ thường (chữ hoa, b d h k l, dấu thanh)
    nhiều mực hơn hẳn phần dưới (chỉ g p q y và dấu nặng).
    """
    prof = bin_inv.sum(axis=1, dtype=np.float64)
    if prof.max() == 0:
        return 0.0
    on = prof > prof.max() * 0.05
    score, idx, n = 0.0, 0, len(prof)
    while idx < n:
        if not on[idx]:
            idx += 1; continue
        j = idx
        while j < n and on[j]:
            j += 1
        seg = prof[idx:j]
        if len(seg) >= 6:
            core = seg >= seg.max() * 0.5
            rows = np.where(core)[0]
            top, bot = rows[0], rows[-1]
            above, below = seg[:top].sum(), seg[bot + 1:].sum()
            score += (above - below) / (seg.sum() + 1e-9)
        idx = j
    return score


def needs_quarter_turn(gray: np.ndarray) -> bool:
    """True nếu dòng chữ đang nằm dọc (trang in ngang bị quét đứng)."""
    b = _small_bin(gray, 1200)
    return _horizontalness(np.ascontiguousarray(np.rot90(b, 1))) > _horizontalness(b)


def is_upside_down(gray: np.ndarray) -> bool:
    """Chỉ đáng tin sau khi đã chỉnh thẳng góc nghiêng."""
    return _upright_score(_small_bin(gray, 1600)) < 0


def detect_orientation(gray: np.ndarray) -> int:
    """Góc (0, 90, 180, 270, ngược chiều kim đồng hồ) cần xoay để trang đứng thẳng."""
    k = 1 if needs_quarter_turn(gray) else 0
    g = rot90k(gray, k * 90)
    g = rotate(g, estimate_skew(g))
    if is_upside_down(g):
        k += 2
    return (k % 4) * 90


def rot90k(img: np.ndarray, deg: int) -> np.ndarray:
    return np.ascontiguousarray(np.rot90(img, deg // 90)) if deg % 360 else img


def rotate(img: np.ndarray, angle: float) -> np.ndarray:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    border = 255 if img.ndim == 2 else (255, 255, 255)
    return cv2.warpAffine(img, m, (nw, nh), flags=cv2.INTER_CUBIC, borderValue=border)


def clean_page_full(img: np.ndarray, binarize: bool = True) -> dict:
    """Toàn bộ quy trình cho một trang.

    Trả về dict:
      - "chu": ảnh xám chỉ còn chữ (để đọc chữ),
      - "giu_dau": ảnh màu = chữ đã làm sạch + dấu đỏ, chữ ký, bút phê giữ nguyên màu,
      - "info": thông tin xử lý (ghi vào nhật ký).
    """
    info: dict = {}
    img, f = upscale_small(img)
    if f != 1.0:
        info["phong_to"] = round(f, 2)
        binarize = False  # nhị phân hoá ảnh phóng to làm nát nét chữ
    quad = find_page_quad(img)
    if quad is not None:
        img = warp_page(img, quad)
        info["nan_phang_anh_chup"] = True
    gray = normalize_background(text_layer(img))
    gray = remove_gray_watermark(gray)

    turn = 90 if needs_quarter_turn(gray) else 0
    if turn:
        gray, img = rot90k(gray, turn), rot90k(img, turn)
    angle = estimate_skew(gray)
    info["goc_nghieng_do"] = round(angle, 2)
    if abs(angle) > 0.1:
        gray, img = rotate(gray, angle), rotate(img, angle)
    if is_upside_down(gray):
        gray, img = rot90k(gray, 180), rot90k(img, 180)
        turn += 180
    if turn:
        info["xoay_huong_do"] = turn
    if binarize:
        gray = restore_ink(gray)

    marks = mark_mask(img)
    info["dau_chu_ky"] = describe_marks(img, marks)
    color = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    color[marks] = img[marks]
    return {"chu": gray, "giu_dau": color, "info": info}


def clean_page(img: np.ndarray, binarize: bool = True) -> tuple[np.ndarray, dict]:
    """Giữ tương thích cũ: trả về (ảnh chữ đã làm sạch, thông tin xử lý)."""
    r = clean_page_full(img, binarize)
    return r["chu"], r["info"]
