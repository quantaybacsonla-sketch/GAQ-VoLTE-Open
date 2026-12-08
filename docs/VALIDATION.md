# Phạm vi kiểm tra v0.1.0 alpha

- 43 kiểm thử tự động trên file tổng hợp và backend MTK giả: bản gốc không đổi; chặn sai firmware/byte/offset; CRC32; đầu ra không đè; APN không lặp; xác nhận phân vùng; backup trước ghi; nonzero không thành công; đọc lại hash; chặn profile tổng hợp; command không qua shell; timeout; AVB/verity/truncated image.
- Kiểm tra thực với e2fsprogs trên một filesystem EXT4 tổng hợp 32 MiB: thay hai file, giữ UID 1000/GID 2000 ở file thử, mode và security.selinux xattr; e2fsck/readback đạt; ảnh gốc giữ nguyên hash.
- Giao diện: 5 tab truy cập được ở cửa sổ 1050×740, 1000×580 và 850×570 với hai mức Tk scaling; có thanh cuộn để truy cập phần vượt khung. Đây là phép thử bố cục Tk, chưa thay thế kiểm thử mọi thiết lập DPI/màn hình Windows thực.
- EXE Windows x64 được dựng bằng Python 3.13 / PyInstaller 6.22.3; đã mở cửa sổ, phản hồi và đóng bình thường. Khi thử khởi động không gọi backend ADB/MTK.
- Backend MTK trong tests là script giả lập, không phải điện thoại. Chưa thử BROM/DA thật, reboot, cuộc gọi IMS, thiết bị cụ thể, firmware thực, hay triển khai helper Android.
- Không có profile NVDATA điện thoại đã đối chiếu trong kho này; không hỗ trợ kết luận generic “mọi modem/chip đều vá được”.
- Hỗ trợ Vendor đầu tiên là build.prop/APN; không có đầy đủ RRO/ARSC, init, AVB tái ký hoặc Super/EROFS.

Khi đóng góp profile thật, cần ghi rõ nguồn bằng chứng, phiên bản firmware, checksum, cách khôi phục và phạm vi xác minh; không đưa dữ liệu cá nhân của thiết bị vào kho công khai.
