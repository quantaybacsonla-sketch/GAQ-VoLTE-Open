# Nguồn gốc thành phần

Mã Python trong `gaq_open/`, tests và GUI được viết mới cho dự án này. Không chép Cython extension, bytecode, APK helper, token, key hoặc bộ kiểm tra điều kiện đã bị sửa từ EXE phân tích.

Các hành vi Android chuẩn (ADB settings/getprop, APN XML, thuộc tính build.prop), định dạng EXT4 và quy trình đọc/ghi bằng MTKClient là các điểm tích hợp. Tham khảo upstream:

- MTKClient: https://github.com/bkerler/mtkclient — GPL-3.0, được cài và chạy riêng. Adapter tham khảo README-USAGE cho `printgpt`, `r`, `w`, `--stock`.
- e2fsprogs: https://git.kernel.org/pub/scm/fs/ext2/e2fsprogs.git — cung cấp debugfs/e2fsck. Không đóng các binary từ mẫu vào repository.
- Android Platform Tools: https://developer.android.com/tools/releases/platform-tools — ADB cài riêng.
- Android Verified Boot: https://android.googlesource.com/platform/external/avb/ — chưa triển khai ký lại/hashtree hoặc chuỗi vbmeta ngoài.

Giấy phép mã dự án: GPL-3.0-only. Giữ giấy phép upstream khi phân phối công cụ đi kèm. Profile trong `examples` là dữ liệu tổng hợp của dự án, không phải ảnh modem hoặc công thức của hãng.
