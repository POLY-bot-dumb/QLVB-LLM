# QLVB LLM

Số hoá văn bản giấy/ảnh/PDF **bị watermark, nhòe mực, lệch chéo, ố bẩn** thành văn bản **đúng thể thức** (DOCX + PDF), có thể đặt **chữ ký và con dấu** do cơ quan cung cấp.

## Quy trình

1. **Đọc**: ảnh (JPG/PNG/TIFF…) hoặc PDF nhiều trang (300 dpi).
2. **Làm sạch** (`qlvb/preprocess.py`):
   - ảnh nhỏ (< 1500 px) được phóng lên khoảng 2000 px và không nhị phân hoá, để chữ không bị nát;
   - ảnh chụp điện thoại: tìm 4 góc tờ giấy, nắn phẳng, bỏ nền bàn;
   - tách lớp chữ bằng kênh sáng nhất: watermark màu, dấu đỏ, mực xanh thành nhạt, còn chữ đen nằm dưới watermark được giữ nguyên (không thủng chữ); xoá watermark xám nhạt (ngưỡng Otsu);
   - khử ố, bóng sáng (chuẩn hoá nền);
   - tự nhận trang in ngang/lộn ngược (0/90/180/270°), đo góc lệch (−20°…+20°) và xoay thẳng;
   - giảm nhòe: khử nhiễu, làm nét, nhị phân thích nghi, bỏ hạt nhiễu đứng lẻ (ảnh fax) nhưng giữ dấu thanh;
   - **giữ dấu đỏ, chữ ký, bút phê mực màu**: ghép lại đúng màu lên bản đã làm sạch (`*_giu_dau_trang*.png`), ghi vào nhật ký có dấu/chữ ký hay không.
   - chấm điểm trên bộ test: `python tools/eval_bo_test.py <thu_muc_bo_test> <thu_muc_ket_qua>`.
3. **Nhận dạng chữ** (`qlvb/extract.py`): Tesseract OCR tiếng Việt (`vie`), chạy hoàn toàn offline, không cần khoá API. Tesseract chỉ ra văn bản thô (dồn vào phần nội dung, độ tin cậy `thap`); các trường thể thức (cơ quan, số ký hiệu, ngày, người ký, nơi nhận…) điền/soát trong `*_truong.json` rồi xuất lại bằng `--truong`.
4. **Trình bày lại** (`qlvb/render.py`) theo `config/the_thuc.json`: A4, Times New Roman, lề 20-20-30-15 mm, quốc hiệu, tiêu ngữ, đường kẻ, ngày tháng (thêm số 0 cho ngày < 10, tháng 1-2), "Điều" in đậm, nơi nhận cỡ 11…
5. **Chữ ký và dấu**: ảnh chữ ký và ảnh dấu (nền trắng tự chuyển trong suốt); dấu trùm khoảng 1/3 chữ ký về bên trái.
6. **Nhật ký** `*_nhatky.json`: người thực hiện, thời gian, SHA-256 của file gốc, chữ ký và dấu, góc nghiêng, độ tin cậy, các chỗ không đọc rõ.

## Cài đặt và chạy

```bash
pip install -r requirements.txt
# cần chương trình Tesseract OCR + gói tiếng Việt vie.traineddata trong thư mục tessdata.
# Tự tìm theo: biến TESSERACT_CMD, PATH, %LOCALAPPDATA%\Programs\Tesseract-OCR, %ProgramFiles%\Tesseract-OCR
python -m qlvb.cli van_ban.pdf anh_chup.jpg -o output --chu-ky chu_ky.png --dau dau.png
```

Đầu ra cho mỗi file: `*_chuan.docx`, `*_chuan.pdf`, `*_sach_trangN.png`, `*_truong.json`, `*_nhatky.json`.
Có thể sửa `*_truong.json` rồi chạy lại với `--truong file.json` để xuất lại mà không cần nhận dạng.

Thử nhanh không cần OCR:

```bash
python tests/make_samples.py
python -m qlvb.cli examples/van_ban_loi.jpg --truong examples/truong_mau.json --chu-ky examples/chu_ky_mau.png --dau examples/dau_mau.png
python -m pytest -q tests
```

## Lưu ý pháp lý

- Thể thức mặc định theo quy định hiện hành về thể thức văn bản; khi văn bản hướng dẫn **Luật Văn bản quy phạm pháp luật số 32/2026/QH16** quy định khác, chỉ cần sửa `config/the_thuc.json`.
- Ảnh chữ ký và con dấu chỉ được dùng khi **người/cơ quan có thẩm quyền** cho phép. Bản tạo ra là **bản số hoá/bản trình bày lại**, không thay thế bản gốc có chữ ký số hoặc chữ ký tươi; mọi lần đóng dấu đều được ghi vào nhật ký.
- Công cụ không tạo ra mẫu dấu; ảnh dấu trong `examples/` là dấu MẪU ghi rõ "KHÔNG HIỆU LỰC".
