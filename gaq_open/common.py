from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Callable


class OperationError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def new_output(source: Path, output: Path) -> tuple[Path, Path]:
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output or (output.exists() and os.path.samefile(source, output)):
        raise OperationError("Đầu ra phải khác file gốc.")
    if output.exists():
        raise OperationError("Đầu ra đã tồn tại. Chọn tên mới để giữ bản trước.")
    output.parent.mkdir(parents=True, exist_ok=True)
    return output, output.with_name(output.name + "." + uuid.uuid4().hex + ".tmp")


def write_receipt(output: Path, data: dict) -> Path:
    receipt = output.with_name(output.name + ".gaq.json")
    if receipt.exists():
        raise OperationError("Biên bản đầu ra đã tồn tại.")
    receipt.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return receipt


@dataclass(frozen=True)
class CommandResult:
    code: int
    text: str


class Runner:
    """No shell command expansion. Child output is drained while the process runs."""

    def __init__(self, log: Callable[[str], None] | None = None):
        self.log = log or (lambda message: None)

    def run(self, argv: list[str], timeout: float = 120, cwd: Path | None = None,
            accepted: tuple[int, ...] = (0,)) -> CommandResult:
        argv = [str(x) for x in argv]
        lines: deque[str] = deque(maxlen=5000)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            process = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, encoding="utf-8", errors="replace", creationflags=flags)
        except OSError as exc:
            raise OperationError(f"Không chạy được công cụ: {argv[0]}: {exc}") from exc
        def read():
            assert process.stdout is not None
            with process.stdout as stream:
                for line in stream:
                    line = line.rstrip()
                    lines.append(line)
                    try:
                        self.log(line)
                    except Exception:
                        # A UI/log sink must not stop draining a child pipe.
                        pass
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.wait()
            reader.join(timeout=5)
            raise OperationError("Công cụ hết thời gian chờ; tác vụ chưa được xác nhận thành công.") from exc
        reader.join(timeout=5)
        result = CommandResult(code, "\n".join(lines))
        if code not in accepted:
            raise OperationError(f"Công cụ trả mã {code}: {result.text[-3000:]}")
        return result
