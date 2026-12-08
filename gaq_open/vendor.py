"""Prepare an output copy of an extracted vendor tree and preserve original files."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

from .common import OperationError, sha256

PROPERTIES = {"persist.dbg.volte_avail_ovr": "1", "persist.dbg.vt_avail_ovr": "1",
              "persist.dbg.wfc_avail_ovr": "1"}


def properties(data: bytes, extra: dict | None = None) -> bytes:
    values = {**PROPERTIES, **(extra or {})}
    text = data.decode("utf-8-sig")
    lines, seen = [], set()
    for line in text.splitlines():
        key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key in values:
            if key not in seen:
                lines.append(key + "=" + str(values[key]))
                seen.add(key)
        else:
            lines.append(line)
    lines.extend(k + "=" + str(v) for k, v in values.items() if k not in seen)
    return ("\n".join(lines) + "\n").encode("utf-8")


def apns(data: bytes, mcc: str, mnc: str, protocol: str) -> bytes:
    if not (mcc.isdigit() and len(mcc) == 3 and mnc.isdigit() and len(mnc) in (2, 3)):
        raise OperationError("MCC phải 3 chữ số; MNC phải 2 hoặc 3 chữ số.")
    if protocol not in ("IP", "IPV6", "IPV4V6"):
        raise OperationError("Protocol APN không hợp lệ.")
    if len(data) > 8 * 1024 * 1024 or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise OperationError("XML APN quá lớn hoặc có khai báo entity/DOCTYPE.")
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    try:
        tree = ET.fromstring(data, parser=parser)
    except ET.ParseError as exc:
        raise OperationError("XML APN không hợp lệ.") from exc
    if tree.tag != "apns":
        raise OperationError("XML không có root apns.")
    found = None
    for node in tree.findall("apn"):
        if node.get("mcc") == mcc and node.get("mnc") == mnc and node.get("apn", "").lower() == "ims" and node.get("type", "").lower() == "ims":
            if found is None:
                found = node
            else:
                tree.remove(node)
    if found is None:
        found = ET.SubElement(tree, "apn")
    found.attrib.update({"carrier": "GAQ IMS", "mcc": mcc, "mnc": mnc, "apn": "ims", "type": "ims",
                         "protocol": protocol, "roaming_protocol": "IPV4V6", "carrier_enabled": "true"})
    return ET.tostring(tree, encoding="utf-8", xml_declaration=True)


def prepare_folder(source: Path, output: Path, mcc="452", mnc="04", protocol="IP", create_apn=False) -> dict:
    source, output = Path(source).resolve(), Path(output).resolve()
    if not source.is_dir() or output == source or source in output.parents or output.exists():
        raise OperationError("Chọn cây vendor và thư mục đầu ra mới nằm ngoài cây gốc.")
    for p in source.rglob("*"):
        if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
            raise OperationError("Cây vendor có liên kết/junction; cần giải nén thành file thật trước.")
    prop = source / "build.prop"
    if not prop.is_file():
        raise OperationError("Chọn đúng thư mục vendor có build.prop ở gốc.")
    apn = source / "etc" / "apns-conf.xml"
    if not apn.is_file() and not create_apn:
        raise OperationError("Không có etc/apns-conf.xml. Bật tùy chọn tạo file chỉ khi đã biết đường dẫn ROM sử dụng.")
    updates = {"build.prop": properties(prop.read_bytes()),
               "etc/apns-conf.xml": apns(apn.read_bytes() if apn.exists() else b'<apns version="8"/>', mcc, mnc, protocol)}
    required = sum(p.stat().st_size for p in source.rglob("*") if p.is_file())
    output.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output.parent).free < required + 64 * 1024 * 1024:
        raise OperationError("Thư mục đích không đủ dung lượng.")
    work = Path(tempfile.mkdtemp(prefix=".gaq-vendor-", dir=output.parent))
    staged = work / "vendor"
    try:
        shutil.copytree(source, staged)
        changed = []
        for rel, data in updates.items():
            target = staged / rel
            old_sha = sha256(source / rel) if (source / rel).exists() else None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            changed.append({"path": rel, "before_sha256": old_sha, "after_sha256": sha256(target)})
        result = {"kind": "vendor-folder", "changes": changed, "mcc": mcc, "mnc": mnc, "protocol": protocol,
                  "status": "Đã chuẩn bị file cấu hình; chưa xác nhận IMS hoặc khả năng boot của ROM.",
                  "phone_tested": False, "output_format": "extracted-folder; preserve original kitchen fs_config/file_contexts when rebuilding"}
        (staged / "GAQ_BUILD_REPORT.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(staged, output)
        return result
    finally:
        shutil.rmtree(work)
