"""Chấm bước làm sạch trên bộ test của Trứng (qlvb-testset/bo_test).

python tests/eval_bo_test.py <thu_muc_bo_test> <thu_muc_ket_qua>
"""
import json, sys, time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from qlvb.preprocess import clean_page_full, load_pages  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
B, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)


def run(rel):
    img = load_pages(B / rel)[0]
    t = time.time()
    r = clean_page_full(img)
    r["giay"] = round(time.time() - t, 2)
    stem = Path(rel).stem
    cv2.imencode(".png", r["chu"])[1].tofile(str(OUT / f"{stem}__chu.png"))
    cv2.imencode(".png", r["giu_dau"])[1].tofile(str(OUT / f"{stem}__giu_dau.png"))
    return r


def ink_recall(ref, test):
    """Tỉ lệ nét chữ của bản gốc sạch còn lại ở bản thử (cho phép lệch 2 px)."""
    if ref.shape != test.shape:
        test = cv2.resize(test, (ref.shape[1], ref.shape[0]))
    a = ref < 128
    b = cv2.dilate((test < 128).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    return float((a & b).sum() / max(1, a.sum()))


def speckles(bw):
    inv = (bw < 128).astype(np.uint8)
    _, _, st, _ = cv2.connectedComponentsWithStats(inv)
    return int((st[1:, 4] <= 6).sum())


res, ref = {}, {}
for f in sorted((B / "that").glob("*.png")) + sorted((B / "vi_du_nguoi_dung").glob("*.png")):
    rel = f.relative_to(B).as_posix()
    r = run(rel); ref[rel] = r
    res[rel] = r["info"] | {"giay": r["giay"]}
man = json.loads((B / "manifest_bien_doi.json").read_text(encoding="utf-8"))
for m in man:
    r = run(m["file"])
    row = r["info"] | {"giay": r["giay"], "bien_doi": m["bien_doi"]}
    g = ref[m["goc_that"]]
    if "goc_xoay_do" in m:
        row["sai_goc"] = round(abs(abs(r["info"]["goc_nghieng_do"]) - abs(m["goc_xoay_do"])), 2)
    if m["bien_doi"] in ("watermark_mau", "watermark_xam", "nhoe_muc", "o_phai"):
        row["giu_net_chu"] = round(ink_recall(g["chu"], r["chu"]), 3)
    if m["bien_doi"] == "fax":
        row["hat_nhieu"] = speckles(r["chu"])
    row["giu_dau_do"] = r["info"]["dau_chu_ky"]["co_dau_do"] == g["info"]["dau_chu_ky"]["co_dau_do"] or m["bien_doi"] == "fax"
    res[m["file"]] = row

(OUT / "ket_qua.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

def summ(kind, key, fn=np.mean):
    v = [r[key] for r in res.values() if r.get("bien_doi") == kind and key in r]
    return (round(float(fn(v)), 3), len(v)) if v else None

for k in ("lech", "tong_hop"):
    print(k, "sai góc TB/max:", summ(k, "sai_goc"), summ(k, "sai_goc", np.max))
for k in ("watermark_mau", "watermark_xam", "nhoe_muc", "o_phai"):
    print(k, "giữ nét chữ TB/min:", summ(k, "giu_net_chu"), summ(k, "giu_net_chu", np.min))
print("fax hạt nhiễu TB:", summ("fax", "hat_nhieu"))
for k in ("chup_dt", "tong_hop"):
    print(k, "nắn phẳng:", sum(1 for r in res.values() if r.get("bien_doi") == k and r.get("nan_phang_anh_chup")), "/ 8")
print("dấu đỏ giữ đúng như bản gốc:", sum(r["giu_dau_do"] for r in res.values() if "bien_doi" in r), "/", len(man))
print("trang thật có dấu đỏ:", sum(1 for k, r in res.items() if "bien_doi" not in r and r["dau_chu_ky"]["co_dau_do"]), "/", len(ref))
print("xoay hướng:", {k: r["xoay_huong_do"] for k, r in res.items() if "xoay_huong_do" in r})
print("nắn phẳng nhầm ở bản scan:", [k for k, r in res.items() if r.get("nan_phang_anh_chup") and r.get("bien_doi") not in ("chup_dt", "tong_hop")])
print("giây/trang TB:", round(np.mean([r["giay"] for r in res.values()]), 2))
