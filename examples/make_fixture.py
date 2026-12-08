"""Generate a 64-byte synthetic profile and input. Never flash these on a phone."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent
data = bytes(range(64))
patched = data[:4] + b"GAQ!" + data[8:]
spec = {"schema": 1, "kind": "nvdata", "id": "synthetic-64-bytes", "device": "NOT A PHONE",
        "synthetic": True, "input_size": len(data), "input_sha256": hashlib.sha256(data).hexdigest(),
        "output_sha256": hashlib.sha256(patched).hexdigest(),
        "patches": [{"offset": 4, "before": "04050607", "after": "47415121"}]}
(root / "synthetic-original.img").write_bytes(data)
(root / "synthetic-profile.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
print("Created synthetic-original.img and synthetic-profile.json. Do not flash them.")
