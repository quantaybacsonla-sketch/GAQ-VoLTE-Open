"""Exact-image, profile-driven binary changes; no guessed modem offsets."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import zlib

from .common import OperationError, new_output, sha256, write_receipt


def load_profile(path: Path) -> dict:
    profile = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if profile.get("schema") != 1 or profile.get("kind") != "nvdata":
        raise OperationError("Profile NVDATA phải có schema=1, kind=nvdata.")
    if not profile.get("id") or len(profile.get("input_sha256", "")) != 64:
        raise OperationError("Profile thiếu ID hoặc SHA-256 đầu vào chính xác.")
    if not isinstance(profile.get("input_size"), int) or profile["input_size"] <= 0:
        raise OperationError("Profile thiếu kích thước đầu vào.")
    if not profile.get("patches"):
        raise OperationError("Profile không có bản vá.")
    return profile


def inspect(path: Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise OperationError("Không thấy file NVDATA.")
    return {"bytes": path.stat().st_size, "sha256": sha256(path),
            "status": "Chưa xác nhận modem/firmware; cần profile khớp file."}


def patch(source: Path, output: Path, profile_path: Path) -> dict:
    source = Path(source).resolve()
    profile = load_profile(profile_path)
    output, temp = new_output(source, output)
    before = inspect(source)
    if before["bytes"] != profile["input_size"] or before["sha256"].lower() != profile["input_sha256"].lower():
        raise OperationError("NVDATA không khớp SHA-256/kích thước của profile. Không vá file này.")
    regions = []
    edits = []
    for item in profile["patches"]:
        offset = item.get("offset")
        try:
            old, new = bytes.fromhex(item["before"]), bytes.fromhex(item["after"])
        except (KeyError, ValueError, TypeError) as exc:
            raise OperationError("Profile có dữ liệu hex không hợp lệ.") from exc
        if not isinstance(offset, int) or offset < 0 or not old or len(old) != len(new) or offset + len(old) > before["bytes"]:
            raise OperationError("Offset/độ dài bản vá không hợp lệ.")
        regions.append((offset, offset + len(old)))
        edits.append((offset, old, new))
    checksums = profile.get("checksums", [])
    for c in checksums:
        if c.get("algorithm") != "crc32" or c.get("endian", "little") not in ("little", "big"):
            raise OperationError("Chỉ hỗ trợ CRC32 được mô tả rõ trong profile.")
        start, end, at = c.get("start"), c.get("end"), c.get("offset")
        if not all(isinstance(x, int) for x in (start, end, at)) or not 0 <= start < end <= before["bytes"] or not 0 <= at <= before["bytes"] - 4:
            raise OperationError("Vùng CRC32 không hợp lệ.")
        if max(start, at) < min(end, at + 4):
            raise OperationError("Trường CRC32 phải nằm ngoài vùng tính CRC.")
        regions.append((at, at + 4))
    ordered = sorted(regions)
    if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:])):
        raise OperationError("Các vùng ghi trong profile bị chồng lấn.")
    with source.open("rb") as f:
        for offset, old, new in edits:
            f.seek(offset)
            if f.read(len(old)) != old:
                raise OperationError("Byte gốc tại offset không khớp; dừng vá.")
    receipt = output.with_name(output.name + ".gaq.json")
    if receipt.exists():
        raise OperationError("Biên bản đích đã tồn tại.")
    try:
        shutil.copyfile(source, temp)
        if sha256(temp) != before["sha256"]:
            raise OperationError("File gốc thay đổi trong lúc sao chép; dừng vá.")
        with temp.open("r+b") as f:
            for offset, old, new in edits:
                f.seek(offset)
                f.write(new)
            for c in checksums:
                f.seek(c["start"])
                remaining, crc = c["end"] - c["start"], 0
                while remaining:
                    block = f.read(min(1024 * 1024, remaining))
                    if not block:
                        raise OperationError("Không đọc đủ vùng CRC.")
                    crc = zlib.crc32(block, crc)
                    remaining -= len(block)
                f.seek(c["offset"])
                f.write(struct.pack("<I" if c.get("endian", "little") == "little" else ">I", crc & 0xffffffff))
            f.flush()
            os.fsync(f.fileno())
        after = sha256(temp)
        if profile.get("output_sha256") and profile["output_sha256"].lower() != after:
            raise OperationError("SHA-256 đầu ra khác profile; không xuất file.")
        os.replace(temp, output)
        result = {"kind": "nvdata", "profile": profile["id"], "input_sha256": before["sha256"],
                  "output_sha256": after, "bytes": before["bytes"], "patch_count": len(edits),
                  "phone_tested": False, "profile_device": profile.get("device", "unspecified"),
                  "synthetic": bool(profile.get("synthetic", False))}
        try:
            write_receipt(output, result)
        except Exception:
            output.unlink(missing_ok=True)
            raise
        return result
    finally:
        temp.unlink(missing_ok=True)
