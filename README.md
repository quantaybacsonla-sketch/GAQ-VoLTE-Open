# GAQ VoLTE Open

Ứng dụng Windows mã nguồn mở cho chẩn đoán Android, chuẩn bị Vendor/NVDATA offline và tích hợp MTKClient. **v0.1.0 alpha**: chưa xác minh trên điện thoại thật, không cam kết bật VoLTE hoặc khả năng boot của ROM sau sửa.

## Chức năng đã có

| Nhóm | Hành vi |
|---|---|
| ADB / IMS | Quét serial, đọc model/Android/platform, xem dịch vụ; ghi cờ VoLTE cơ bản và đọc lại. Không đánh đồng cờ bật với đăng ký IMS. |
| Vendor folder | Tạo bản sao cây Vendor, cập nhật ba thuộc tính VoLTE/VT/WFC và APN IMS; giữ file gốc, chống bản ghi IMS trùng. |
| Vendor RAW EXT4 | Tạo bản sao image, sửa file qua e2fsprogs, giữ UID/GID/mode/xattr, kiểm tra readback và filesystem. Chặn AVB footer, phần đuôi có dữ liệu, sparse và định dạng không nhận diện được. |
| NVDATA | Vá theo profile có SHA-256/kích thước/byte gốc khớp; giữ chiều dài, chặn vùng chồng lấn, hỗ trợ CRC32 được chỉ định rõ. Xuất image mới và biên bản hash. |
| MTK | Adapter CLI tới [MTKClient](https://github.com/bkerler/mtkclient): đọc GPT, dump phân vùng, backup NVRAM/NVDATA, backup trước nạp và đọc lại SHA-256 sau nạp. |

**Chưa có profile NVDATA điện thoại được kiểm chứng trong repository.** Chỉ kèm profile tổng hợp 64 byte để thử engine. Tool không tự đoán offset/modem profile, không có công thức vá NVDATA dùng chung cho mọi máy.

## Chạy từ mã nguồn

Windows x64, Python 3.12 hoặc 3.13 có Tkinter:

```powershell
git clone https://github.com/quantaybacsonla-sketch/GAQ-VoLTE-Open.git
cd GAQ-VoLTE-Open
python -m gaq_open
```

Mã giao diện/lõi chỉ dùng thư viện chuẩn Python. Trong tab **Công cụ / Thiết lập**, chọn ADB, Python của MTKClient, `mtk.py`, `debugfs` và `e2fsck` theo chức năng cần dùng. Các công cụ thực thi và driver được cài riêng; không tự tải/cài driver khi mở ứng dụng.

## Backend MTKClient

Theo hướng dẫn [Windows upstream](https://github.com/bkerler/mtkclient/blob/main/README-WINDOWS.md), tạo môi trường Python riêng và cài dependencies của MTKClient. Chọn Python của môi trường đó và đường dẫn `mtk.py` trong ứng dụng. Driver USB/UsbDk và khả năng DA phụ thuộc thiết bị.

Adapter dùng các lệnh chính thức `printgpt`, `r`, `w`. Mặc định bật `--stock`. Chỉ kết nối một thiết bị MTK mục tiêu trong một phiên. Repo không thay engine bằng `.pyd` từ tool thương mại và không sao chép khóa ADB dùng chung.

Khi nạp image, tool:

1. Tạo phiên backup mới và bản sao image nạp.
2. Dump phân vùng gốc trước khi ghi.
3. Kiểm tra kích thước RAW đầy đủ và hash nguồn trong biên bản build nếu có.
4. Gọi ghi image, sau đó dump lại.
5. Chỉ báo dữ liệu nạp đã xác minh khi SHA-256 đọc lại trùng image đã chọn.

Giữ backup đúng máy. Nạp sai firmware/phân vùng có thể làm thiết bị không khởi động. Xác minh hash phân vùng không chứng minh Android boot hay IMS đăng ký được.

## Vendor

- **Folder**: chọn đúng cây `vendor` có `build.prop` ở gốc. Khi đóng lại image bằng ROM kitchen, giữ bộ `fs_config/file_contexts` gốc. Mode folder không tự tạo một system/super image.
- **RAW EXT4**: cần hai file `/build.prop` và `/etc/apns-conf.xml`, công cụ e2fsprogs phù hợp. Engine chỉ sửa bản sao và xác nhận nội dung/metadata sau ghi. Không xử lý inode hardlink hoặc flag chưa hỗ trợ.
- Bản alpha chặn AVB footer và dữ liệu đuôi ngoài filesystem; **không kiểm tra/tái tạo vbmeta nằm ở phân vùng khác**. Không tự bỏ xác minh boot. Quy trình firmware của thiết bị phải xử lý phần đó hợp lệ.
- Không có EROFS, Super, RRO compiler, thay init script hay modem MBN trong bản đầu. Nền này không tương đương toàn bộ engine của `trong VOL V2.exe`.

## NVDATA và profile

Xem [định dạng profile](docs/NVDATA_PROFILES.md). Profile phải được đối chiếu với đúng image/firmware và byte gốc. Không đăng image NVDATA, thông tin cá nhân hoặc khóa thiết bị lên GitHub. Đặt profile riêng ở `profiles/private/` (đã được bỏ qua bởi Git).

Thử cục bộ bằng dữ liệu tổng hợp:

```powershell
python examples/make_fixture.py
```

File ví dụ chỉ 64 byte, không dùng được cho điện thoại. Biên bản `synthetic=true` bị chặn ở chức năng nạp.

## Kiểm thử và dựng EXE

```powershell
python -m unittest discover -s tests -v
python -m pip install pyinstaller==6.22.3
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Build-Windows.ps1 -Python python
```

EXE nằm trong `dist`. GitHub Actions cũng chạy test và tạo artifact Windows. EXE không kèm firmware, driver, engine đóng hoặc kho profile điện thoại. Đây là bản alpha để kiểm tra có kiểm soát, chưa phải bộ sửa điện thoại đã xác nhận danh sách model.

## Công cụ dịch ngược đã khảo sát

- [pyinstxtractor-ng](https://github.com/pyinstxtractor/pyinstxtractor-ng): tách gói PyInstaller và bytecode.
- [PyLingual](https://github.com/syssec-utd/pylingual): dịch ngược bytecode Python hiện đại; dự án công bố hỗ trợ các bản phát hành từ 3.6 trở lên.
- [Ghidra](https://github.com/NationalSecurityAgency/ghidra): phân tích native `.pyd`/DLL, tạo biểu diễn C tương đương; không tự khôi phục thành Python gốc.
- [pycdc](https://github.com/zrax/pycdc): công cụ đối chiếu C++; hỗ trợ opcode hiện đại phải kiểm chứng trên từng file, không mặc định coi mọi bytecode 3.14 đã dịch đúng.

Chi tiết và giới hạn trong [docs/REVERSE_ENGINEERING.md](docs/REVERSE_ENGINEERING.md). Mã ứng dụng này được viết độc lập; không công khai EXE, bytecode, khóa hoặc logic xác thực đã bị sửa của mẫu phân tích.

## Giấy phép

GPL-3.0-only, xem [LICENSE](LICENSE). Các công cụ độc lập giữ giấy phép và yêu cầu của upstream. Xem [docs/ORIGIN.md](docs/ORIGIN.md) và [docs/VALIDATION.md](docs/VALIDATION.md).
