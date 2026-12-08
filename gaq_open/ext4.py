"""RAW EXT4 copy editing through open e2fsprogs tools; never edits the input."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
import uuid

from .common import OperationError, Runner, new_output, sha256, write_receipt
from .vendor import properties, apns


def quote(value: str | Path) -> str:
    text = str(value).replace("\\", "/")
    if any(c in text for c in "\r\n\0"):
        raise OperationError("Đường dẫn không hợp lệ cho debugfs.")
    return '"' + text.replace('"', '\\"') + '"'


def inspect_raw_image(source: Path) -> dict:
    size = source.stat().st_size
    with source.open("rb") as f:
        if f.read(4) == bytes.fromhex("3aff26ed"):
            raise OperationError("Đầu vào là Android sparse. Cần chuyển sang RAW trước.")
        if size >= 64:
            f.seek(-64, 2)
            if f.read(4) == b"AVBf":
                raise OperationError("Image có AVB footer. Bản alpha chưa tái tạo chữ ký/hashtree; không vá image này.")
        f.seek(1024)
        sb = f.read(1024)
        if len(sb) != 1024 or sb[56:58] != b"\x53\xef":
            raise OperationError("Chỉ nhận filesystem EXT4 RAW; không xử lý EROFS/Super.")
        log_block = struct.unpack_from("<I", sb, 24)[0]
        if log_block > 6:
            raise OperationError("Kích thước block filesystem không hợp lệ.")
        blocks = struct.unpack_from("<I", sb, 4)[0]
        if struct.unpack_from("<I", sb, 96)[0] & 0x80:
            blocks |= struct.unpack_from("<I", sb, 336)[0] << 32
        filesystem_bytes = blocks * (1024 << log_block)
        if filesystem_bytes < 2048 or filesystem_bytes > size:
            raise OperationError("Image bị thiếu hoặc kích thước filesystem không hợp lệ.")
        f.seek(filesystem_bytes)
        while chunk := f.read(1024 * 1024):
            if any(chunk):
                raise OperationError("Có dữ liệu ngoài filesystem, có thể là verity/metadata. Chưa có profile xử lý phần đuôi này.")
    return {"bytes": size, "filesystem_bytes": filesystem_bytes, "avb_footer": False,
            "external_vbmeta_checked": False}


class Ext4Vendor:
    def __init__(self, debugfs: str, e2fsck: str, runner: Runner | None = None):
        self.debugfs, self.e2fsck = debugfs, e2fsck
        self.runner = runner or Runner()

    def command(self, image: Path, command: str, write=False, missing=False):
        # Command files avoid Windows/Cygwin re-parsing embedded quotes in -R.
        script = image.parent / (".debugfs-" + uuid.uuid4().hex + ".txt")
        script.write_text(command + "\n", encoding="utf-8")
        argv = [self.debugfs] + (["-w"] if write else []) + ["-f", str(script), str(image)]
        try:
            result = self.runner.run(argv)
        finally:
            script.unlink(missing_ok=True)
        bad = re.search(r"File not found|not found by ext2_lookup|No such file|Usage:|Command not found|Filesystem not open|while opening|Could not allocate|Permission denied", result.text, re.I)
        if bad and not missing:
            raise OperationError("debugfs chưa thực hiện được lệnh: " + result.text[-2000:])
        return result.text

    def metadata(self, image: Path, file: str, work: Path):
        text = self.command(image, "stat " + quote(file), missing=True)
        if not re.search(r"Type:\s*regular", text):
            return None
        mode = re.search(r"Mode:\s*0?([0-7]{3,6})", text)
        owner = re.search(r"User:\s*(\d+)\s+Group:\s*(\d+)", text)
        links = re.search(r"Links:\s*(\d+)", text)
        flags = re.search(r"Flags:\s*(0x[0-9a-f]+)", text, re.I)
        if not mode or not owner or (links and int(links[1]) != 1) or (flags and int(flags[1], 16) not in (0, 0x80000)):
            raise OperationError("Metadata inode có đặc tính chưa hỗ trợ: " + file)
        attrs = self.command(image, "ea_list " + quote(file))
        xattrs = {}
        for name in re.findall(r"^\s+([A-Za-z0-9_.-]+)\s+\(\d+\)", attrs, re.M):
            host = work / (str(len(list(work.iterdir()))) + ".xattr")
            self.command(image, "ea_get -f " + quote(host) + " " + quote(file) + " " + name)
            if not host.is_file():
                raise OperationError("Không lưu được xattr " + name)
            xattrs[name] = host.read_bytes()
        return {"mode": int(mode[1], 8) & 0o7777, "uid": int(owner[1]), "gid": int(owner[2]), "xattrs": xattrs}

    def extract(self, image: Path, file: str, host: Path):
        self.command(image, "dump " + quote(file) + " " + quote(host))
        if not host.is_file():
            raise OperationError("Không trích được " + file)

    def replace(self, image: Path, file: str, host: Path, metadata: dict, work: Path):
        self.command(image, "rm " + quote(file), write=True)
        parent, name = file.rsplit("/", 1)
        # Some Windows ports treat an absolute write destination as a literal
        # directory-entry name. cd + basename is valid on both Linux and Windows.
        self.command(image, "cd " + quote(parent or "/") + "\nwrite " + quote(host) + " " + quote(name), write=True)
        for field, value in (("uid", metadata["uid"]), ("gid", metadata["gid"]),
                             ("mode", "0" + format(0o100000 | metadata["mode"], "o"))):
            self.command(image, "set_inode_field " + quote(file) + " " + field + " " + str(value), write=True)
        for name, value in metadata["xattrs"].items():
            attr = work / ("write-" + name + ".bin")
            attr.write_bytes(value)
            self.command(image, "ea_set -f " + quote(attr) + " " + quote(file) + " " + name, write=True)
        readback = work / (host.name + ".readback")
        self.extract(image, file, readback)
        after_meta = self.metadata(image, file, work)
        if sha256(host) != sha256(readback) or after_meta != metadata:
            raise OperationError("Đọc lại nội dung/metadata không khớp: " + file)

    def prepare(self, source: Path, output: Path, mcc="452", mnc="04", protocol="IP") -> dict:
        source = Path(source).resolve()
        output, unused = new_output(source, output)
        image_info = inspect_raw_image(source)
        if shutil.disk_usage(output.parent).free < source.stat().st_size * 2 + 256 * 1024 * 1024:
            raise OperationError("Không đủ dung lượng cho bản sao image và file kiểm tra.")
        if output.with_name(output.name + ".gaq.json").exists():
            raise OperationError("Biên bản đầu ra đã tồn tại.")
        work = Path(tempfile.mkdtemp(prefix=".gaq-ext4-", dir=output.parent))
        image = work / "vendor.img"
        try:
            before_hash = sha256(source)
            shutil.copyfile(source, image)
            # Repairs, when needed, occur only in this output copy.
            self.runner.run([self.e2fsck, "-f", "-y", str(image)], accepted=(0, 1))
            plans = []
            for file in ("/build.prop", "/etc/apns-conf.xml"):
                meta = self.metadata(image, file, work)
                if meta is None:
                    raise OperationError("Không tìm thấy file thường trong vendor RAW: " + file)
                host = work / Path(file).name
                self.extract(image, file, host)
                original = host.read_bytes()
                data = properties(original) if file.endswith("build.prop") else apns(original, mcc, mnc, protocol)
                host.write_bytes(data)
                plans.append((file, host, meta))
            for file, host, meta in plans:
                self.replace(image, file, host, meta, work)
            self.runner.run([self.e2fsck, "-f", "-n", str(image)], accepted=(0,))
            result = {"kind": "vendor-ext4", "input_sha256": before_hash, "output_sha256": sha256(image),
                      "bytes": image.stat().st_size, "files": [p[0] for p in plans],
                      "metadata_preserved": ["uid", "gid", "mode", "extended attributes"],
                      "input_image": image_info,
                      "phone_tested": False, "status": "EXT4 và readback đạt; chưa xác nhận khả năng boot/IMS."}
            os.replace(image, output)
            try:
                write_receipt(output, result)
            except Exception:
                output.unlink(missing_ok=True)
                raise
            return result
        finally:
            shutil.rmtree(work, ignore_errors=True)
