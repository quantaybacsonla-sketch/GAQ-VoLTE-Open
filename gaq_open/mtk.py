"""Adapter for upstream MTKClient, not a redistributed proprietary engine."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import time
import uuid

from .common import OperationError, Runner, sha256


class MtkClient:
    def __init__(self, python: str, script: Path, runner: Runner | None = None, stock=True):
        self.python, self.script = str(python), Path(script).resolve()
        self.runner, self.stock = runner or Runner(), stock
        if not self.script.is_file():
            raise OperationError("Chọn mtk.py từ repository MTKClient nguồn mở đã cài dependencies.")

    @staticmethod
    def partition(name: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", name):
            raise OperationError("Tên phân vùng không hợp lệ; chọn đúng một phân vùng.")
        return name

    def run(self, *args: str, timeout=3600):
        flags = ["--stock"] if self.stock else []
        return self.runner.run([self.python, str(self.script), *map(str, args), *flags],
                               cwd=self.script.parent, timeout=timeout)

    def gpt(self) -> str:
        return self.run("printgpt").text

    def read(self, partition: str, destination: Path) -> dict:
        partition = self.partition(partition)
        destination = Path(destination).resolve()
        if destination.exists():
            raise OperationError("File backup đã tồn tại; chọn file mới.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.run("r", partition, destination)
        if not destination.is_file() or destination.stat().st_size == 0:
            raise OperationError("MTKClient chưa tạo được image. Giữ log để kiểm tra.")
        return {"partition": partition, "bytes": destination.stat().st_size, "sha256": sha256(destination)}

    def flash_verified(self, partition: str, image: Path, sessions: Path, confirmation: str) -> dict:
        partition = self.partition(partition)
        if confirmation != partition:
            raise OperationError("Cần gõ lại đúng tên phân vùng để xác nhận thao tác nạp.")
        image = Path(image).resolve()
        if not image.is_file() or image.stat().st_size == 0:
            raise OperationError("Không thấy image cần nạp.")
        with image.open("rb") as f:
            if f.read(4) == bytes.fromhex("3aff26ed"):
                raise OperationError("Bản alpha chỉ nạp RAW đầy đủ; chuyển sparse sang raw bằng công cụ nguồn mở trước.")
        receipt_file = image.with_name(image.name + ".gaq.json")
        expected_base = None
        if receipt_file.exists():
            receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
            if receipt.get("synthetic"):
                raise OperationError("Image từ profile tổng hợp chỉ dùng kiểm thử, không nạp điện thoại.")
            if receipt.get("output_sha256") != sha256(image):
                raise OperationError("Image không còn khớp biên bản build.")
            expected_base = receipt.get("input_sha256")
        session = Path(sessions).resolve() / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        session.mkdir(parents=True, exist_ok=False)
        record = {"partition": partition, "image_sha256": sha256(image), "state": "backing-up",
                  "stock_mode": self.stock, "upstream": "https://github.com/bkerler/mtkclient"}
        record_file = session / "session.json"
        def save():
            record_file.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        save()
        try:
            if shutil.disk_usage(session).free < image.stat().st_size * 3 + 64 * 1024 * 1024:
                raise OperationError("Không đủ dung lượng cho image nạp, backup và đọc lại.")
            staged_image = session / "selected-input.img"
            shutil.copyfile(image, staged_image)
            if sha256(staged_image) != record["image_sha256"]:
                raise OperationError("Image thay đổi trong lúc sao chép; chưa ghi điện thoại.")
            backup = session / (partition + ".original.img")
            record["backup"] = self.read(partition, backup)
            if backup.stat().st_size != staged_image.stat().st_size:
                raise OperationError("RAW image phải có kích thước đúng bằng bản dump phân vùng. Chưa nạp.")
            if expected_base and record["backup"]["sha256"] != expected_base:
                raise OperationError("Phân vùng trên máy khác file gốc của bản build. Chưa nạp.")
            record["state"] = "writing"
            save()
            self.run("w", partition, staged_image)
            record["state"] = "reading-back"
            save()
            verify = session / (partition + ".readback.img")
            record["readback"] = self.read(partition, verify)
            if record["readback"]["sha256"] != record["image_sha256"]:
                raise OperationError("Đọc lại không khớp image đã chọn. Giữ nguyên backup; chưa xác nhận nạp thành công.")
            record["state"] = "verified"
            save()
            return {**record, "session": str(session), "status": "Đã đối chiếu SHA-256 phân vùng. Chưa xác nhận điện thoại boot/IMS."}
        except Exception as exc:
            record["state"] = "failed"
            record["error"] = str(exc)
            save()
            raise
