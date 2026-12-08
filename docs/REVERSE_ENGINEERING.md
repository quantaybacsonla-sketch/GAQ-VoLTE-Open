# Công cụ dịch ngược và phạm vi áp dụng

Khảo sát từ repository chính chủ ngày 08/12/2026:

| Công cụ | Repository | Dùng cho | Giới hạn |
|---|---|---|---|
| pyinstxtractor-ng | https://github.com/pyinstxtractor/pyinstxtractor-ng | Tách EXE PyInstaller thành tài nguyên/bytecode | Không biến engine native thành mã Python |
| PyLingual | https://github.com/syssec-utd/pylingual | Khôi phục mã từ Python bytecode; README hiện hỗ trợ các bản Python phát hành từ 3.6 | Cần môi trường/model; tác giả lưu ý có thể sai control flow. Phải đối chiếu kết quả |
| Ghidra | https://github.com/NationalSecurityAgency/ghidra | Phân tích PE/native extension `.pyd` | C-like decompilation, thiếu tên/kiểu/thông tin nguồn đã mất; không bảo đảm khôi phục nguồn Cython/Python |
| pycdc / pycdas | https://github.com/zrax/pycdc | Đối chiếu disassembly/decompilation Python | Hỗ trợ opcode 3.14 có các thay đổi/PR đang phát triển; không coi là mặc định khôi phục đủ |

PyLingual có cách chạy cục bộ từ README upstream:

```powershell
git clone https://github.com/syssec-utd/pylingual
uv tool install ./pylingual
pylingual -v 3.14 -o recovered path/to/module.pyc
```

pyinstxtractor-ng cung cấp `--info` để xem cấu trúc và chế độ trích gói. Ghidra bản hiện khảo sát cần JDK 25. Cài theo README/release chính chủ; không gửi tài liệu/khóa riêng lên dịch vụ online chỉ để dịch ngược.

Trong lượt tạo dự án này đã dùng kết quả phân tích tĩnh trước đó bằng Python `dis`/parser gói làm tham khảo hành vi. **Chưa chạy và chưa đánh giá độ chính xác của PyLingual/Ghidra trên toàn bộ mẫu**, chưa khôi phục mã gốc của các engine `.pyd`. Dự án GAQ mới dùng triển khai riêng và MTKClient upstream, không phải bản sao engine cũ.

Phân tích gợi ý chức năng; nó không thay thế kiểm thử firmware, checksum, AVB và thiết bị. Không đưa logic gate đã bị sửa hay khóa nhúng của chương trình khác vào dự án mới.
