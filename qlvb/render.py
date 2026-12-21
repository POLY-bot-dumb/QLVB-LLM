"""Trình bày lại văn bản theo thể thức chuẩn, xuất DOCX và PDF, đặt chữ ký và dấu."""
from __future__ import annotations

import html
import io
import json
from pathlib import Path

import pymupdf as fitz
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = Path("C:/Windows/Fonts")


def load_config(path: str | Path | None = None) -> dict:
    return json.loads(Path(path or ROOT / "config" / "the_thuc.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- tiện ích
def transparent_png(path: str | Path, white_cut: int = 225) -> bytes:
    """Biến nền trắng của ảnh chữ ký/dấu thành trong suốt."""
    im = Image.open(path).convert("RGBA")
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if r > white_cut and g > white_cut and b > white_cut:
                px[x, y] = (255, 255, 255, 0)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def date_line(d: dict) -> str:
    dd = (d.get("ngay_thang_nam") or "").replace("-", "/").split("/")
    place = d.get("dia_danh") or "......"
    if len(dd) == 3 and all(x.strip() for x in dd):
        day, mon, year = (x.strip() for x in dd)
        # ngày < 10 và tháng 1, 2 thêm số 0 phía trước
        day = day.zfill(2) if int(day) < 10 else day
        mon = mon.zfill(2) if int(mon) < 3 else str(int(mon))
        return f"{place}, ngày {day} tháng {mon} năm {year}"
    return f"{place}, ngày ...... tháng ...... năm ......"


def signer_lines(d: dict) -> list[str]:
    q = (d.get("quyen_han_ky") or "").strip()
    cv = (d.get("chuc_vu_nguoi_ky") or "").strip()
    lines = [q.upper()] if q else []
    if cv and cv.upper() not in q.upper():
        lines.append(cv.upper())
    return lines


# ---------------------------------------------------------------- DOCX
def _font(run, size, bold=False, italic=False, font="Times New Roman"):
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    run.font.size = Pt(size)
    run.bold, run.italic = bold, italic


def _para(container, text, size, align=WD_ALIGN_PARAGRAPH.CENTER, bold=False, italic=False,
          before=0, after=0, upper=False):
    p = container.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    if text:
        _font(p.add_run(text.upper() if upper else text), size, bold, italic)
    return p


def _rule(cell, width_cm):
    """Đường kẻ ngang ngắn ở giữa (dưới tên cơ quan, tiêu ngữ, trích yếu)."""
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    _font(p.add_run("\u2500" * int(width_cm * 2.1)), 7)
    return p


def _no_borders(table):
    tbl = table._tbl
    pr = tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{e}")
        el.set(qn("w:val"), "nil")
        b.append(el)
    pr.append(b)


def _float_picture(run, png: bytes, width_mm: float, dx_mm: float, dy_mm: float):
    """Chèn ảnh nổi (đè lên chữ) – dùng cho con dấu chồng lên chữ ký."""
    run.add_picture(io.BytesIO(png), width=Mm(width_mm))
    inline = run._r.xpath(".//wp:inline")[-1]
    anchor = OxmlElement("wp:anchor")
    for k, v in dict(distT="0", distB="0", distL="0", distR="0", simplePos="0", relativeHeight="251659264",
                     behindDoc="0", locked="0", layoutInCell="1", allowOverlap="1").items():
        anchor.set(k, v)
    sp = OxmlElement("wp:simplePos"); sp.set("x", "0"); sp.set("y", "0"); anchor.append(sp)
    for tag, rel, off in (("wp:positionH", "character", dx_mm), ("wp:positionV", "line", dy_mm)):
        pos = OxmlElement(tag); pos.set("relativeFrom", rel)
        o = OxmlElement("wp:posOffset"); o.text = str(int(Mm(off))); pos.append(o)
        anchor.append(pos)
    anchor.append(inline.find(qn("wp:extent")))
    ee = OxmlElement("wp:effectExtent")
    for k in ("l", "t", "r", "b"):
        ee.set(k, "0")
    anchor.append(ee)
    anchor.append(OxmlElement("wp:wrapNone"))
    for child in list(inline):
        if child.tag in (qn("wp:docPr"), qn("wp:cNvGraphicFramePr"), qn("a:graphic")):
            anchor.append(child)
    inline.getparent().replace(inline, anchor)


def render_docx(d: dict, out: Path, cfg: dict, signature: str | None = None, stamp: str | None = None,
                note: str = "") -> Path:
    fs = cfg["co_chu"]
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    m = cfg["le_mm"]
    sec.top_margin, sec.bottom_margin = Mm(m["tren"]), Mm(m["duoi"])
    sec.left_margin, sec.right_margin = Mm(m["trai"]), Mm(m["phai"])
    doc.core_properties.comments = note
    st = doc.styles["Normal"]
    st.font.name = cfg["font"]
    st.font.size = Pt(fs["noi_dung"])

    # --- Phần đầu: cơ quan ban hành | quốc hiệu, tiêu ngữ
    t = doc.add_table(rows=2, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _no_borders(t)
    t.columns[0].width = t.rows[0].cells[0].width = t.rows[1].cells[0].width = Cm(6.5)
    t.columns[1].width = t.rows[0].cells[1].width = t.rows[1].cells[1].width = Cm(9.5)
    left, right = t.rows[0].cells
    left.paragraphs[0].text = ""
    if d.get("co_quan_chu_quan"):
        p = left.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _font(p.add_run(d["co_quan_chu_quan"].upper()), fs["co_quan_chu_quan"])
        _para(left, d.get("co_quan_ban_hanh", ""), fs["co_quan_ban_hanh"], bold=True, upper=True)
    else:
        p = left.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _font(p.add_run((d.get("co_quan_ban_hanh") or "").upper()), fs["co_quan_ban_hanh"], bold=True)
    _rule(left, 2.5)
    p = right.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(p.add_run(cfg["quoc_hieu"]), fs["quoc_hieu"], bold=True)
    _para(right, cfg["tieu_ngu"], fs["tieu_ngu"], bold=True)
    _rule(right, 5)
    l2, r2 = t.rows[1].cells
    p = l2.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    _font(p.add_run(f"Số: {d.get('so_ky_hieu') or '......'}"), fs["so_ky_hieu"])
    p = r2.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    _font(p.add_run(date_line(d)), fs["dia_danh_ngay"], italic=True)

    # --- Tên loại, trích yếu
    if d.get("ten_loai"):
        _para(doc, d["ten_loai"], fs["ten_loai"], bold=True, upper=True, before=18)
        _para(doc, d.get("trich_yeu", ""), fs["trich_yeu"], bold=True)
        _rule(doc, 3)
    elif d.get("trich_yeu"):  # công văn: trích yếu dưới số ký hiệu
        p = l2.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _font(p.add_run(f"V/v {d['trich_yeu']}"), 12)

    # --- Căn cứ + nội dung
    nd = cfg["noi_dung"]
    def body(text, italic=False, bold=False, center=False):
        p = doc.add_paragraph()
        f = p.paragraph_format
        f.space_before = Pt(nd["cach_doan_pt"]); f.space_after = Pt(0)
        f.line_spacing = nd["gian_dong"]
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            f.first_line_indent = Cm(nd["thut_dau_dong_cm"])
        _font(p.add_run(text), fs["noi_dung"], bold=bold, italic=italic)
    first = True
    for c in d.get("can_cu") or []:
        body(c, italic=True)
        first = False
    for para in d.get("noi_dung") or []:
        s = para.strip()
        is_chuong = s.upper().startswith(("CHƯƠNG", "MỤC ", "PHẦN THỨ"))
        is_dieu = s.startswith("Điều ")
        if is_dieu and "." in s[:12]:
            head, _, rest = s.partition(".")
            p = doc.add_paragraph(); f = p.paragraph_format
            f.space_before = Pt(nd["cach_doan_pt"]); f.line_spacing = nd["gian_dong"]
            f.first_line_indent = Cm(nd["thut_dau_dong_cm"]); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            _font(p.add_run(head + "."), fs["noi_dung"], bold=True)
            _font(p.add_run(rest), fs["noi_dung"])
        else:
            body(s, bold=is_chuong, center=is_chuong)

    # --- Nơi nhận | chữ ký
    t2 = doc.add_table(rows=1, cols=2)
    _no_borders(t2)
    nn, ky = t2.rows[0].cells
    nn.width, ky.width = Cm(7.5), Cm(8.5)
    p = nn.paragraphs[0]; p.paragraph_format.space_before = Pt(12)
    _font(p.add_run("Nơi nhận:"), fs["noi_nhan_tieu_de"], bold=True, italic=True)
    for i, x in enumerate(d.get("noi_nhan") or []):
        end = "." if i == len(d["noi_nhan"]) - 1 else ";"
        _para(nn, f"- {x.rstrip(';.')}{end}", fs["noi_nhan"], align=WD_ALIGN_PARAGRAPH.LEFT)
    lines = signer_lines(d) or [""]
    p = ky.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(12)
    _font(p.add_run(lines[0]), fs["chuc_vu"], bold=True)
    for ln in lines[1:]:
        _para(ky, ln, fs["chuc_vu"], bold=True)
    sig_p = _para(ky, "", fs["chuc_vu"])
    if signature:
        sig_png = transparent_png(signature)
        r = sig_p.add_run()
        r.add_picture(io.BytesIO(sig_png), width=Mm(cfg["chu_ky"]["rong_mm"]))
        if stamp:
            dia = cfg["dau"]["duong_kinh_mm"]
            # dấu trùm lên khoảng 1/3 chữ ký về phía bên trái
            dx = -(cfg["chu_ky"]["rong_mm"] * (1 + cfg["dau"]["de_len_chu_ky_ty_le"]))
            _float_picture(sig_p.add_run(), transparent_png(stamp), dia, dx, -dia * 0.55)
    else:
        for _ in range(3):
            _para(ky, "", fs["chuc_vu"])
    _para(ky, d.get("ho_ten_nguoi_ky", ""), fs["ho_ten"], bold=True)

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return out


# ---------------------------------------------------------------- PDF
CSS_TMPL = """
@font-face {{font-family: TNR; src: url(times.ttf);}}
@font-face {{font-family: TNR; src: url(timesbd.ttf); font-weight: bold;}}
@font-face {{font-family: TNR; src: url(timesi.ttf); font-style: italic;}}
@font-face {{font-family: TNR; src: url(timesbi.ttf); font-weight: bold; font-style: italic;}}
* {{font-family: TNR; margin: 0; padding: 0;}}
p {{font-size: {nd}pt; text-align: justify; text-indent: {indent}cm; margin-top: {sp}pt; line-height: {lh};}}
td {{vertical-align: top; text-align: center;}}
.c {{text-align: center; text-indent: 0;}}
.b {{font-weight: bold;}} .i {{font-style: italic;}}
"""


def _draw_rules(pg, d: dict, cfg: dict):
    """Kẻ đường ngang dưới tên cơ quan (1/3 dòng chữ), dưới tiêu ngữ (bằng dòng chữ), dưới trích yếu."""
    norm = lambda t: " ".join(t.replace("\xa0", " ").replace("\u00ad", "-").replace("\u037e", ";").split())
    lines = []
    for blk in pg.get_text("dict")["blocks"]:
        for ln in blk.get("lines", []):
            lines.append((norm("".join(sp["text"] for sp in ln["spans"])), fitz.Rect(ln["bbox"])))
    targets = [(norm((d.get("co_quan_ban_hanh") or "").upper()), 1 / 3), (norm(cfg["tieu_ngu"]), 1.0)]
    if d.get("ten_loai") and d.get("trich_yeu"):
        targets.append((norm(d["trich_yeu"]), 1 / 3))
    for text, ratio in targets:
        if not text:
            continue
        # dòng cuối cùng thuộc khối chữ (khi tên dài bị xuống dòng thì lấy dòng cuối)
        hits = [r for t, r in lines if t and t in text and text.endswith(t)]
        if not hits:
            continue
        r = hits[0]
        cx, w = (r.x0 + r.x1) / 2, (r.x1 - r.x0) * ratio
        y = r.y1 + 4
        pg.draw_line((cx - w / 2, y), (cx + w / 2, y), color=(0, 0, 0), width=0.7)


def render_pdf(d: dict, out: Path, cfg: dict, signature: str | None = None, stamp: str | None = None) -> Path:
    fs, nd = cfg["co_chu"], cfg["noi_dung"]
    e = html.escape
    rule = lambda w: ""  # đường kẻ được vẽ sau khi dàn trang (xem _draw_rules)
    cqcq = (f'<div style="font-size:{fs["co_quan_chu_quan"]}pt">{e(d["co_quan_chu_quan"].upper())}</div>'
            if d.get("co_quan_chu_quan") else "")
    head = f"""
<table style="width:100%"><tr>
<td style="width:37%">{cqcq}<div class="b" style="font-size:{fs['co_quan_ban_hanh']}pt">{e((d.get('co_quan_ban_hanh') or '').upper())}</div>{rule(2.5)}
<div style="font-size:{fs['so_ky_hieu']}pt;margin-top:6pt">Số: {e(d.get('so_ky_hieu') or '......')}</div>
{'' if d.get('ten_loai') or not d.get('trich_yeu') else f'<div style="font-size:12pt">V/v {e(d["trich_yeu"])}</div>'}</td>
<td style="width:63%"><div class="b" style="font-size:{fs['quoc_hieu']}pt;white-space:nowrap">{e(cfg['quoc_hieu'])}</div>
<div class="b" style="font-size:{fs['tieu_ngu']}pt">{e(cfg['tieu_ngu'])}</div>{rule(5.2)}
<div class="i" style="font-size:{fs['dia_danh_ngay']}pt;margin-top:6pt">{e(date_line(d))}</div></td>
</tr></table>"""
    parts = [head]
    if d.get("ten_loai"):
        parts.append(f'<div class="c b" style="font-size:{fs["ten_loai"]}pt;margin-top:18pt">{e(d["ten_loai"].upper())}</div>')
        parts.append(f'<div class="c b" style="font-size:{fs["trich_yeu"]}pt">{e(d.get("trich_yeu", ""))}</div>{rule(3)}')
    for c in d.get("can_cu") or []:
        parts.append(f'<p class="i">{e(c)}</p>')
    for s in d.get("noi_dung") or []:
        s = s.strip()
        if s.upper().startswith(("CHƯƠNG", "MỤC ", "PHẦN THỨ")):
            parts.append(f'<p class="c b">{e(s)}</p>')
        elif s.startswith("Điều ") and "." in s[:12]:
            h, _, rest = s.partition(".")
            parts.append(f'<p><b>{e(h)}.</b>{e(rest)}</p>')
        else:
            parts.append(f"<p>{e(s)}</p>")
    nn = d.get("noi_nhan") or []
    nn_html = "".join(
        f'<div style="font-size:{fs["noi_nhan"]}pt;text-align:left">- {e(x.rstrip(";."))}{"." if i == len(nn) - 1 else ";"}</div>'
        for i, x in enumerate(nn))
    sig = "".join(f'<div class="b" style="font-size:{fs["chuc_vu"]}pt">{e(x)}</div>' for x in signer_lines(d))
    parts.append(f"""
<table style="width:100%;margin-top:12pt"><tr>
<td style="width:45%;text-align:left"><div class="b i" style="font-size:{fs['noi_nhan_tieu_de']}pt">Nơi nhận:</div>{nn_html}</td>
<td style="width:55%">{sig}<div id="sig" style="height:2.6cm"></div>
<div class="b" style="font-size:{fs['ho_ten']}pt">{e(d.get('ho_ten_nguoi_ky', ''))}</div></td>
</tr></table>""")
    body = "".join(parts)
    css = CSS_TMPL.format(nd=fs["noi_dung"], indent=nd["thut_dau_dong_cm"], sp=nd["cach_doan_pt"],
                          lh=nd["gian_dong"])

    m = cfg["le_mm"]
    mm = 72 / 25.4
    page = fitz.paper_rect("a4")
    where = page + (m["trai"] * mm, m["tren"] * mm, -m["phai"] * mm, -m["duoi"] * mm)
    story = fitz.Story(html=body, user_css=css, archive=fitz.Archive(str(FONT_DIR)))
    sig_pos: dict = {}

    def cb(pos):
        if pos.id == "sig" and pos.open_close & 1:
            sig_pos.update(page=pos.page_num, rect=fitz.Rect(pos.rect))

    tmp = io.BytesIO()
    writer = fitz.DocumentWriter(tmp)
    more, pno = 1, 0
    while more:
        pno += 1
        dev = writer.begin_page(page)
        more, _ = story.place(where)
        story.element_positions(cb, {"page_num": pno})
        story.draw(dev)
        writer.end_page()
    writer.close()

    pdf = fitz.open("pdf", tmp.getvalue())
    _draw_rules(pdf[0], d, cfg)
    if signature and sig_pos:
        pg = pdf[sig_pos["page"] - 1]
        r = sig_pos["rect"]
        cx = (r.x0 + r.x1) / 2
        w = cfg["chu_ky"]["rong_mm"] * mm
        sig_png = transparent_png(signature)
        im = Image.open(io.BytesIO(sig_png))
        h = w * im.height / im.width
        sr = fitz.Rect(cx - w / 2, r.y0 + (r.height - h) / 2, cx + w / 2, r.y0 + (r.height + h) / 2)
        pg.insert_image(sr, stream=sig_png)
        if stamp:
            dia = cfg["dau"]["duong_kinh_mm"] * mm
            overlap = w * cfg["dau"]["de_len_chu_ky_ty_le"]
            x1 = sr.x0 + overlap
            yc = (sr.y0 + sr.y1) / 2
            pg.insert_image(fitz.Rect(x1 - dia, yc - dia / 2, x1, yc + dia / 2), stream=transparent_png(stamp))
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(out, garbage=3, deflate=True)
    return out
