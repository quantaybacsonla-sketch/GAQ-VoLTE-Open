# Profile NVDATA

Engine nhận một JSON mô tả thay đổi trên **một đầu vào xác định bằng SHA-256**. Đây không phải engine suy luận cấu hình modem từ tên file hoặc dòng chip.

```json
{
  "schema": 1,
  "kind": "nvdata",
  "id": "profile-id",
  "device": "Mã máy / firmware đã đối chiếu",
  "input_size": 64,
  "input_sha256": "SHA256_64_HEX_OF_EXACT_ORIGINAL",
  "output_sha256": "OPTIONAL_SHA256_OF_VALIDATED_OUTPUT",
  "patches": [
    {"offset": 4, "before": "04050607", "after": "47415121"}
  ],
  "checksums": []
}
```

Ví dụ cấu trúc trên chưa phải profile hợp lệ: các chuỗi SHA là placeholder. Chạy `examples/make_fixture.py` để tạo một profile hợp lệ trên dữ liệu tổng hợp riêng.

- Offset tính bằng byte, không âm, nằm trong file.
- `before` và `after` phải có cùng độ dài; các vùng ghi không được chồng nhau.
- Engine xác nhận hash/kích thước toàn file và byte gốc trước khi tạo bản vá; sau sao chép lại kiểm tra hash để phát hiện nguồn đang thay đổi.
- CRC tùy chọn: `{"algorithm":"crc32","start":0,"end":60,"offset":60,"endian":"little"}`. `end` là vị trí loại trừ. Trường lưu CRC phải ngoài vùng tính. Profile phải mô tả đúng thuật toán firmware; không tự thêm CRC vào ROM chưa biết.
- Nếu có `output_sha256`, đầu ra khác hash sẽ không được xuất.
- `synthetic=true` chỉ dành cho thử nghiệm; chức năng MTK không nạp image có biên bản này.

Sau build có `<output>.gaq.json`. Không sửa hoặc xóa biên bản để vượt kiểm tra nguồn khi nạp. Một profile có thể khớp ảnh gốc của một thiết bị cụ thể; không suy ra sẽ khớp mọi máy cùng model. Repo chưa cung cấp profile đã thử trên điện thoại.
