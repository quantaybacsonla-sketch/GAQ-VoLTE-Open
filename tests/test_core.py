import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib

from gaq_open import nvdata, vendor
from gaq_open.adb import Adb
from gaq_open.common import CommandResult, OperationError, Runner, sha256
from gaq_open.ext4 import Ext4Vendor, quote, inspect_raw_image
from gaq_open.mtk import MtkClient


class Files(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()


class NvdataTests(Files):
    def setUp(self):
        super().setUp()
        self.source = self.root / "nvdata.img"
        self.data = bytes(range(64))
        self.source.write_bytes(self.data)
        self.output = self.root / "new.img"
        self.profile = self.root / "profile.json"
        self.spec = {"schema": 1, "kind": "nvdata", "id": "unit-fixture", "input_size": 64,
                     "input_sha256": sha256(self.source), "patches": [{"offset": 4, "before": "04050607", "after": "47415121"}]}
        self.save()

    def save(self):
        self.profile.write_text(json.dumps(self.spec), encoding="utf-8")

    def test_changes_only_requested_bytes_and_keeps_source(self):
        result = nvdata.patch(self.source, self.output, self.profile)
        self.assertEqual(self.source.read_bytes(), self.data)
        self.assertEqual(self.output.read_bytes(), self.data[:4] + b"GAQ!" + self.data[8:])
        self.assertEqual(result["output_sha256"], sha256(self.output))
        self.assertTrue(self.output.with_name("new.img.gaq.json").is_file())

    def test_same_size_wrong_firmware_rejected(self):
        self.source.write_bytes(b"x" * 64)
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)
        self.assertFalse(self.output.exists())

    def test_wrong_old_bytes_rejected(self):
        self.spec["patches"][0]["before"] = "ffffffff"
        self.save()
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)

    def test_overlap_rejected_before_output(self):
        self.spec["patches"].append({"offset": 6, "before": "0607", "after": "aaaa"})
        self.save()
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)
        self.assertFalse(self.output.exists())

    def test_size_changing_patch_rejected(self):
        self.spec["patches"][0]["after"] = "aa"
        self.save()
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)

    def test_out_of_bounds_patch_rejected(self):
        self.spec["patches"][0]["offset"] = 63
        self.save()
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)

    def test_crc32_and_expected_output_hash(self):
        self.spec["checksums"] = [{"algorithm": "crc32", "start": 0, "end": 60, "offset": 60, "endian": "little"}]
        expected = self.data[:4] + b"GAQ!" + self.data[8:60]
        expected += struct.pack("<I", zlib.crc32(expected))
        self.spec["output_sha256"] = hashlib.sha256(expected).hexdigest()
        self.save()
        nvdata.patch(self.source, self.output, self.profile)
        self.assertEqual(self.output.read_bytes(), expected)

    def test_invalid_expected_output_is_not_published(self):
        self.spec["output_sha256"] = "0" * 64
        self.save()
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_crc_overlap_rejected(self):
        self.spec["checksums"] = [{"algorithm": "crc32", "start": 0, "end": 60, "offset": 4}]
        self.save()
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)

    def test_does_not_overwrite_existing_output(self):
        self.output.write_bytes(b"previous")
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.output, self.profile)
        self.assertEqual(self.output.read_bytes(), b"previous")

    def test_reject_source_as_output(self):
        with self.assertRaises(OperationError):
            nvdata.patch(self.source, self.source, self.profile)

    def test_synthetic_flag_recorded(self):
        self.spec["synthetic"] = True
        self.save()
        self.assertTrue(nvdata.patch(self.source, self.output, self.profile)["synthetic"])


class VendorTests(Files):
    def setUp(self):
        super().setUp()
        self.source = self.root / "vendor"
        (self.source / "etc").mkdir(parents=True)
        (self.source / "build.prop").write_text("# OEM\nro.vendor.product.model=Example\npersist.dbg.volte_avail_ovr=0\n", encoding="utf-8")
        (self.source / "etc/apns-conf.xml").write_text('<apns version="8"><!-- preserve --><apn carrier="Internet" mcc="452" mnc="04" apn="internet" type="default"/></apns>')
        (self.source / "original.bin").write_bytes(bytes(range(200)))
        self.output = self.root / "vendor-new"

    def test_keeps_original_and_unrelated_files(self):
        before = sha256(self.source / "build.prop")
        vendor.prepare_folder(self.source, self.output)
        self.assertEqual(sha256(self.source / "build.prop"), before)
        self.assertEqual(sha256(self.output / "original.bin"), sha256(self.source / "original.bin"))
        tree = ET.fromstring((self.output / "etc/apns-conf.xml").read_bytes())
        ims = [n for n in tree.findall("apn") if n.get("type") == "ims"]
        self.assertEqual(len(ims), 1)
        self.assertEqual(ims[0].get("protocol"), "IP")
        self.assertEqual(ims[0].get("roaming_protocol"), "IPV4V6")
        self.assertEqual(len([n for n in tree.findall("apn") if n.get("apn") == "internet"]), 1)
        self.assertIn(b"preserve", (self.output / "etc/apns-conf.xml").read_bytes())

    def test_apn_patch_is_idempotent(self):
        original = (self.source / "etc/apns-conf.xml").read_bytes()
        first = vendor.apns(original, "452", "04", "IP")
        self.assertEqual(first, vendor.apns(first, "452", "04", "IP"))

    def test_apn_does_not_merge_ia_ims_entry(self):
        raw = b'<apns><apn mcc="452" mnc="04" apn="ims" type="ia,ims"/></apns>'
        tree = ET.fromstring(vendor.apns(raw, "452", "04", "IP"))
        self.assertEqual(sorted(n.get("type") for n in tree.findall("apn")), ["ia,ims", "ims"])

    def test_property_update_deduplicates_without_losing_oem(self):
        result = vendor.properties(b"# note\nro.vendor.model=OEM\npersist.dbg.volte_avail_ovr=0\npersist.dbg.volte_avail_ovr=0\n")
        self.assertEqual(result.count(b"persist.dbg.volte_avail_ovr="), 1)
        self.assertIn(b"ro.vendor.model=OEM", result)
        self.assertEqual(result, vendor.properties(result))

    def test_bad_network_rejected(self):
        for mcc, mnc, protocol in (("45", "04", "IP"), ("452", "x4", "IP"), ("452", "04", "shell")):
            with self.subTest(mcc=mcc, mnc=mnc, protocol=protocol), self.assertRaises(OperationError):
                vendor.apns(b"<apns/>", mcc, mnc, protocol)

    def test_entities_rejected(self):
        with self.assertRaises(OperationError):
            vendor.apns(b'<!DOCTYPE apns [<!ENTITY e "test">]><apns/>', "452", "04", "IP")

    def test_output_inside_input_rejected(self):
        with self.assertRaises(OperationError):
            vendor.prepare_folder(self.source, self.source / "output")

    def test_missing_apn_requires_explicit_choice(self):
        (self.source / "etc/apns-conf.xml").unlink()
        with self.assertRaises(OperationError):
            vendor.prepare_folder(self.source, self.output)
        self.assertFalse(self.output.exists())
        vendor.prepare_folder(self.source, self.output, create_apn=True)
        self.assertTrue((self.output / "etc/apns-conf.xml").exists())

    def test_existing_output_rejected(self):
        self.output.mkdir()
        with self.assertRaises(OperationError):
            vendor.prepare_folder(self.source, self.output)


BACKEND = '''import sys,json
from pathlib import Path
root=Path(__file__).parent
a=[x for x in sys.argv[1:] if x!='--stock']
with (root/'calls.log').open('a') as f:f.write(json.dumps(a)+'\\n')
if (root/'fail').exists():
 print('SUCCESS printed by a broken backend');sys.exit(3)
if a[0]=='printgpt':print('vendor 64 bytes; nvdata 64 bytes')
if a[0]=='r':Path(a[2]).write_bytes((root/'state.bin').read_bytes())
if a[0]=='w' and not (root/'skip-write').exists():(root/'state.bin').write_bytes(Path(a[2]).read_bytes())
'''


class MtkTests(Files):
    def setUp(self):
        super().setUp()
        self.script = self.root / "mtk.py"
        self.script.write_text(BACKEND)
        self.original = b"O" * 64
        (self.root / "state.bin").write_bytes(self.original)
        self.image = self.root / "patched.img"
        self.image.write_bytes(b"N" * 64)
        self.backend = MtkClient(sys.executable, self.script)
        self.sessions = self.root / "sessions"

    def test_flash_has_backup_and_verified_readback(self):
        result = self.backend.flash_verified("vendor", self.image, self.sessions, "vendor")
        self.assertEqual(result["state"], "verified")
        session = Path(result["session"])
        self.assertEqual((session / "vendor.original.img").read_bytes(), self.original)
        calls = [json.loads(x)[0] for x in (self.root / "calls.log").read_text().splitlines()]
        self.assertEqual(calls, ["r", "w", "r"])

    def test_backend_nonzero_cannot_claim_success(self):
        (self.root / "fail").touch()
        with self.assertRaises(OperationError):
            self.backend.flash_verified("vendor", self.image, self.sessions, "vendor")
        self.assertEqual((self.root / "state.bin").read_bytes(), self.original)

    def test_zero_exit_without_write_fails_hash_verification(self):
        (self.root / "skip-write").touch()
        with self.assertRaises(OperationError):
            self.backend.flash_verified("vendor", self.image, self.sessions, "vendor")
        report = json.loads(next(self.sessions.rglob("session.json")).read_text(encoding="utf-8"))
        self.assertEqual(report["state"], "failed")
        self.assertTrue(next(self.sessions.rglob("vendor.original.img")).is_file())

    def test_wrong_confirmation_never_calls_backend(self):
        with self.assertRaises(OperationError):
            self.backend.flash_verified("vendor", self.image, self.sessions, "nvdata")
        self.assertFalse((self.root / "calls.log").exists())

    def test_size_mismatch_stops_before_write(self):
        self.image.write_bytes(b"short")
        with self.assertRaises(OperationError):
            self.backend.flash_verified("vendor", self.image, self.sessions, "vendor")
        self.assertEqual((self.root / "state.bin").read_bytes(), self.original)

    def test_receipt_base_hash_stops_cross_firmware_write(self):
        self.image.with_name("patched.img.gaq.json").write_text(json.dumps({"output_sha256": sha256(self.image), "input_sha256": "0"*64}))
        with self.assertRaises(OperationError):
            self.backend.flash_verified("vendor", self.image, self.sessions, "vendor")
        self.assertEqual((self.root / "state.bin").read_bytes(), self.original)

    def test_synthetic_profile_cannot_flash(self):
        self.image.with_name("patched.img.gaq.json").write_text(json.dumps({"synthetic": True}))
        with self.assertRaises(OperationError):
            self.backend.flash_verified("nvdata", self.image, self.sessions, "nvdata")
        self.assertFalse((self.root / "calls.log").exists())

    def test_partition_injection_rejected(self):
        for name in ("vendor; reboot", "vendor,nvdata", "../boot", "vendor\n"):
            with self.subTest(name=name), self.assertRaises(OperationError):
                self.backend.read(name, self.root / "backup.img")

    def test_sparse_input_rejected_before_backup(self):
        self.image.write_bytes(bytes.fromhex("3aff26ed") + b"S"*60)
        with self.assertRaises(OperationError):
            self.backend.flash_verified("vendor", self.image, self.sessions, "vendor")
        self.assertFalse((self.root / "calls.log").exists())


class AdbFake:
    def __init__(self):
        self.values, self.calls = {}, []

    def run(self, argv, **kwargs):
        self.calls.append(argv)
        if argv[-1] == "devices":
            return CommandResult(0, "List of devices attached\nA\tdevice\nB\tunauthorized\n")
        if "put" in argv:
            self.values[argv[-2]] = argv[-1]
        return CommandResult(0, self.values.get(argv[-1], "null"))


class AdbTests(unittest.TestCase):
    def test_device_states_preserved(self):
        devices = Adb("adb", AdbFake()).devices()
        self.assertEqual([(d.serial,d.state) for d in devices], [("A","device"),("B","unauthorized")])

    def test_config_write_reads_back(self):
        fake = AdbFake()
        result = Adb("adb", fake).configure_basic("A", "mtk")
        self.assertEqual(result["after"]["global/mtk_volte_support"], "1")
        self.assertTrue(all(a[1:3] == ["-s", "A"] for a in fake.calls))

    def test_empty_serial_rejected(self):
        with self.assertRaises(OperationError):
            Adb("adb", AdbFake()).info("")

    def test_permission_error_rejected_even_exit_zero(self):
        class Denied:
            def run(self, *a, **kw):return CommandResult(0,"SecurityException: permission denied")
        with self.assertRaises(OperationError):
            Adb("adb", Denied()).open_apn("A")


class RunnerTests(Files):
    def test_failure_exit_is_not_success(self):
        with self.assertRaises(OperationError):
            Runner().run([sys.executable, "-c", "print('success');raise SystemExit(7)"])

    def test_timeout_does_not_hang(self):
        with self.assertRaises(OperationError):
            Runner().run([sys.executable, "-c", "import time;print('start',flush=True);time.sleep(5)"], timeout=.1)

    def test_arguments_are_passed_without_shell_interpretation(self):
        marker = self.root / "unexpected"
        arg = 'value & echo nope > "' + str(marker) + '"'
        result = Runner().run([sys.executable, "-c", "import sys;print(sys.argv[1])", arg])
        self.assertEqual(result.text, arg)
        self.assertFalse(marker.exists())


class Ext4Tests(Files):
    def image_header(self):
        image = bytearray(4096)
        struct.pack_into("<I", image, 1024+4, 4)
        image[1024+56:1024+58] = b"\x53\xef"
        return image

    def test_avb_footer_is_blocked(self):
        image = self.image_header() + bytearray(64)
        image[-64:-60] = b"AVBf"
        path = self.root / "avb.img"
        path.write_bytes(image)
        with self.assertRaisesRegex(OperationError, "AVB"):
            inspect_raw_image(path)

    def test_nonzero_verity_tail_is_blocked(self):
        path = self.root / "verity.img"
        path.write_bytes(self.image_header() + b"VERITY")
        with self.assertRaises(OperationError):
            inspect_raw_image(path)

    def test_zero_padding_is_allowed(self):
        path = self.root / "padded.img"
        path.write_bytes(self.image_header() + b"\0" * 128)
        self.assertEqual(inspect_raw_image(path)["filesystem_bytes"], 4096)

    def test_truncated_filesystem_is_blocked(self):
        image = self.image_header()
        struct.pack_into("<I", image, 1024+4, 20)
        path = self.root / "truncated.img"
        path.write_bytes(image)
        with self.assertRaises(OperationError):
            inspect_raw_image(path)

    def test_unsupported_image_not_modified(self):
        source = self.root / "image.img"
        source.write_bytes(b"not ext4")
        before = sha256(source)
        with self.assertRaises(OperationError):
            Ext4Vendor("unused", "unused").prepare(source, self.root / "new.img")
        self.assertEqual(sha256(source), before)
        self.assertFalse((self.root / "new.img").exists())

    def test_debugfs_command_newline_is_rejected(self):
        with self.assertRaises(OperationError):
            quote("/file\nrm /other")


if __name__ == "__main__":
    unittest.main()
