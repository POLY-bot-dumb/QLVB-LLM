# QLVB LLM

Số hoá văn bản giấy/ảnh/PDF **bị watermark, nhòe mực, lệch chéo, ố bẩn** thành văn bản **đúng thể thức** (DOCX + PDF), có thể đặt **chữ ký và con dấu** do cơ quan cung cấp.

## Quy trình

1. **Đọc**: ảnh (JPG/PNG/TIFF…) hoặc PDF nhiều trang (300 dpi).
2. **Làm sạch** (`qlvb/preprocess.py`):
   - xoá dấu/watermark màu (lọc theo độ bão hoà), xoá watermark xám nhạt (ngưỡng Otsu trên phần không phải nền);
   - khử ố, bóng sáng (chuẩn hoá nền);
   - tự đo góc lệch (−20°…+20°, sai số ~0,05°) và xoay thẳng;
   - giảm nhòe: khử nhiễu, làm nét, nhị phân thích nghi, bỏ chấm bẩn.
3. **Nhận dạng + tách thể thức** (`qlvb/extract.py`): Claude (đọc ảnh) trả JSON gồm cơ quan, số ký hiệu, địa danh ngày, tên loại, trích yếu, căn cứ, nội dung, quyền hạn/chức vụ/họ tên người ký, nơi nhận; chữ không đọc được ghi `[không rõ]`, không tự bịa. Dự phòng: Tesseract (`vie`).
4. **Trình bày lại** (`qlvb/render.py`) theo `config/the_thuc.json`: A4, Times New Roman, lề 20-20-30-15 mm, quốc hiệu, tiêu ngữ, đường kẻ, ngày tháng (thêm số 0 cho ngày < 10, tháng 1-2), "Điều" in đậm, nơi nhận cỡ 11…
5. **Chữ ký và dấu**: ảnh chữ ký và ảnh dấu (nền trắng tự chuyển trong suốt); dấu trùm khoảng 1/3 chữ ký về bên trái.
6. **Nhật ký** `*_nhatky.json`: người thực hiện, thời gian, SHA-256 của file gốc, chữ ký và dấu, góc nghiêng, độ tin cậy, các chỗ không đọc rõ.

## Cài đặt và chạy

```bash
pip install -r requirements.txt
set ANTHROPIC_API_KEY=...          # Windows (Linux/macOS: export)
python -m qlvb.cli van_ban.pdf anh_chup.jpg -o output --chu-ky chu_ky.png --dau dau.png
```

Đầu ra cho mỗi file: `*_chuan.docx`, `*_chuan.pdf`, `*_sach_trangN.png`, `*_truong.json`, `*_nhatky.json`.
Có thể sửa `*_truong.json` rồi chạy lại với `--truong file.json` để xuất lại mà không cần nhận dạng.

Thử nhanh không cần khoá API:

```bash
python tests/make_samples.py
python -m qlvb.cli examples/van_ban_loi.jpg --truong examples/truong_mau.json --chu-ky examples/chu_ky_mau.png --dau examples/dau_mau.png
python -m pytest -q tests
```

## Lưu ý pháp lý

- Thể thức mặc định theo quy định hiện hành về thể thức văn bản; khi văn bản hướng dẫn **Luật Văn bản quy phạm pháp luật số 32/2026/QH16** quy định khác, chỉ cần sửa `config/the_thuc.json`.
- Ảnh chữ ký và con dấu chỉ được dùng khi **người/cơ quan có thẩm quyền** cho phép. Bản tạo ra là **bản số hoá/bản trình bày lại**, không thay thế bản gốc có chữ ký số hoặc chữ ký tươi; mọi lần đóng dấu đều được ghi vào nhật ký.
- Công cụ không tạo ra mẫu dấu; ảnh dấu trong `examples/` là dấu MẪU ghi rõ "KHÔNG HIỆU LỰC".
