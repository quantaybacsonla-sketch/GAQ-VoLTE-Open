# Làm việc với GAQ VoLTE Open

Đọc README.md và docs/VALIDATION.md. Đây là triển khai mới mã nguồn mở, chưa có danh sách điện thoại được xác nhận.

- `gaq_open/adb.py`: ADB và cờ cơ bản, chỉ có xác minh đọc lại settings.
- `gaq_open/vendor.py`: bản sao cây Vendor, props/APN.
- `gaq_open/ext4.py`: edit bản sao RAW EXT4, giữ inode metadata/xattr, fsck và readback; chặn AVB/đuôi dữ liệu.
- `gaq_open/nvdata.py`: profile có exact hash, byte assertions, CRC, atomic output/receipt.
- `gaq_open/mtk.py`: adapter upstream; trước ghi có backup, staged input, kiểm kích thước và readback hash.
- `gaq_open/gui.py`: GUI Tkinter, tác vụ nền và nhật ký.

Chạy `python -m unittest discover -s tests -v`. Không thử lệnh điện thoại, format, flash, cài driver hoặc gọi API trả phí để kiểm tra code. Dùng fixture và fake backend; thử phần cứng chỉ theo yêu cầu cụ thể của chủ thiết bị.

Không ghép `.pyd`, khóa ADB, token hoặc bộ gate chỉnh sửa từ mẫu vào dự án. Không bỏ kiểm tra profile/bytes/hash/metadata chỉ để tạo file cho ROM chưa hỗ trợ. Khi thiếu dữ liệu phải báo chưa hỗ trợ, không giả báo đã có VoLTE vĩnh viễn.

Các image, backup, logs, backend và tools nằm ngoài mã theo `.gitignore`. Khi công khai GitHub, chỉ đưa code, tài liệu, dữ liệu tổng hợp và quy trình build. Không xuất mẫu EXE/bytecode phân tích lên repo.
