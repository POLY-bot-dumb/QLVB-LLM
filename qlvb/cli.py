"""Dòng lệnh: python -m qlvb.cli <file vào> [tuỳ chọn]."""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import hashlib
import json
import sys
from pathlib import Path

import cv2

from . import __version__
from .extract import OcrError, check_ocr, extract
from .preprocess import clean_page_full, load_pages
from .render import load_config, render_docx, render_pdf


def sha256(p: str | Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def process(src: str, out_dir: str = "output", signature: str | None = None, stamp: str | None = None,
            engine: str = "tesseract", fields_json: str | None = None, config: str | None = None,
            save_clean: bool = True) -> dict:
    cfg = load_config(config)
    src_p = Path(src)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    stem = src_p.stem

    pages = load_pages(src_p)
    cleaned, infos = [], []
    for i, pg in enumerate(pages, 1):
        r = clean_page_full(pg)
        # AI đọc bản giữ dấu: chữ đã làm sạch + dấu đỏ, chữ ký, bút phê còn nguyên màu
        cleaned.append(r["giu_dau"]); infos.append(r["info"])
        if save_clean:
            cv2.imencode(".png", r["chu"])[1].tofile(str(out / f"{stem}_sach_trang{i}.png"))
            cv2.imencode(".png", r["giu_dau"])[1].tofile(str(out / f"{stem}_giu_dau_trang{i}.png"))

    if fields_json:
        data = json.loads(Path(fields_json).read_text(encoding="utf-8"))
    else:
        data = extract(cleaned, engine=engine)
    (out / f"{stem}_truong.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    note = f"Bản số hoá bằng QLVB LLM {__version__} từ '{src_p.name}' lúc {dt.datetime.now():%d/%m/%Y %H:%M}"
    docx = render_docx(data, out / f"{stem}_chuan.docx", cfg, signature, stamp, note)
    pdf = render_pdf(data, out / f"{stem}_chuan.pdf", cfg, signature, stamp)

    log = {
        "phien_ban": __version__,
        "thoi_gian": dt.datetime.now().isoformat(timespec="seconds"),
        "nguoi_thuc_hien": getpass.getuser(),
        "nguon": {"file": str(src_p), "sha256": sha256(src_p), "so_trang": len(pages)},
        "tien_xu_ly": infos,
        "chu_ky": {"file": signature, "sha256": sha256(signature)} if signature else None,
        "dau": {"file": stamp, "sha256": sha256(stamp)} if stamp else None,
        "do_tin_cay": data.get("do_tin_cay"),
        "cho_khong_doc_duoc": data.get("cho_khong_doc_duoc", []),
        "ket_qua": {"docx": str(docx), "pdf": str(pdf)},
    }
    (out / f"{stem}_nhatky.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return log


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chuyển ảnh/PDF văn bản (watermark, nhòe, lệch) thành văn bản đúng thể thức.")
    ap.add_argument("inputs", nargs="+", help="file ảnh hoặc PDF (nhiều file được)")
    ap.add_argument("-o", "--out", default="output")
    ap.add_argument("--chu-ky", help="ảnh chữ ký (PNG/JPG) của người có thẩm quyền ký")
    ap.add_argument("--dau", help="ảnh con dấu (PNG) của cơ quan")
    # "auto" giữ lại để tương thích lệnh cũ, đều dùng Tesseract
    ap.add_argument("--engine", choices=["tesseract", "auto"], default="tesseract",
                    help="bộ nhận dạng chữ (offline): tesseract")
    ap.add_argument("--truong", help="file JSON các trường đã có sẵn (bỏ qua bước nhận dạng)")
    ap.add_argument("--config", help="file thể thức JSON khác")
    for st in (sys.stdout, sys.stderr):  # console Windows CP1252 không in được tiếng Việt
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    a = ap.parse_args(argv)
    if a.dau and not a.chu_ky:
        ap.error("Chỉ đóng dấu khi có chữ ký (--chu-ky).")
    if not a.truong:
        try:
            check_ocr()
        except OcrError as e:
            ap.exit(2, f"Lỗi: {e}\n")
    for f in a.inputs:
        log = process(f, a.out, a.chu_ky, a.dau, a.engine, a.truong, a.config)
        print(f"✔ {f} → {log['ket_qua']['docx']} | {log['ket_qua']['pdf']} | nghiêng {[i['goc_nghieng_do'] for i in log['tien_xu_ly']]}°")


if __name__ == "__main__":
    main()
