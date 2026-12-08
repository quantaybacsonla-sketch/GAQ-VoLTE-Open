from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from .common import OperationError, Runner


@dataclass(frozen=True)
class Device:
    serial: str
    state: str


class Adb:
    def __init__(self, executable: str, runner: Runner | None = None):
        self.executable, self.runner = executable, runner or Runner()

    def devices(self) -> list[Device]:
        text = self.runner.run([self.executable, "devices"], timeout=15).text
        devices = []
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1] in {"device", "offline", "unauthorized", "recovery", "sideload"}:
                devices.append(Device(parts[0], parts[1]))
        return devices

    def shell(self, serial: str, *args: str) -> str:
        if not serial or any(c in serial for c in "\r\n\0"):
            raise OperationError("Chọn đúng một serial ADB.")
        result = self.runner.run([self.executable, "-s", serial, "shell", *args], timeout=40)
        if re.search(r"Permission denied|SecurityException|not allowed|Unknown command", result.text, re.I):
            raise OperationError(result.text)
        return result.text.strip()

    def info(self, serial: str) -> dict:
        fields = {"brand": "ro.product.brand", "model": "ro.product.model", "android": "ro.build.version.release",
                  "sdk": "ro.build.version.sdk", "platform": "ro.board.platform", "fingerprint": "ro.build.fingerprint"}
        result = {name: self.shell(serial, "getprop", key) for name, key in fields.items()}
        result["services"] = self.shell(serial, "dumpsys", "-l")
        result["ims_registration"] = "Chưa xác minh. Có dịch vụ IMS không đồng nghĩa đã đăng ký IMS."
        return result

    def configure_basic(self, serial: str, family="generic") -> dict:
        settings = [("global", "volte_vt_enabled", "1"), ("global", "enhanced_4g_mode_enabled", "1")]
        if family == "mtk":
            settings.append(("global", "mtk_volte_support", "1"))
        elif family == "samsung":
            settings += [("system", "voicecall_type", "0"), ("system", "voicecall_type2", "0")]
        elif family not in {"generic", "vivo"}:
            raise OperationError("Nhóm cấu hình không hợp lệ.")
        before, after = {}, {}
        for scope, key, value in settings:
            name = scope + "/" + key
            before[name] = self.shell(serial, "settings", "get", scope, key)
            self.shell(serial, "settings", "put", scope, key, value)
            after[name] = self.shell(serial, "settings", "get", scope, key)
            if after[name] != value:
                raise OperationError(f"Không đọc lại được cờ {key} sau khi ghi.")
        return {"before": before, "after": after, "status": "Đã ghi và đọc lại cờ. Chưa xác nhận VoLTE/IMS hoặc khả năng giữ sau reboot."}

    def open_apn(self, serial: str):
        return self.shell(serial, "am", "start", "-a", "android.settings.APN_SETTINGS")
