"""Synthetic containers exercise accounting, ABI separation and corruption gates."""
import hashlib
import io
import struct
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from audit_apk_composition_v2 import MAGIC, UNIVERSAL_ABIS, inspect_apk


class NonSeekable(io.BytesIO):
    def seekable(self):
        return False

    def seek(self, *args):
        raise OSError("Streaming ZIP fixture")


def zip_bytes(entries, streaming=False):
    output = NonSeekable() if streaming else io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.comment = b"Synthetic fixture; not an installable APK"
            for name, content in entries:
                archive.writestr(name, content)
    return output.getvalue()


def add_signing_block(data, value=b"not a real signature"):
    eocd = data.rfind(b"PK\x05\x06")
    central = struct.unpack_from("<I", data, eocd + 16)[0]
    pair = struct.pack("<QI", len(value) + 4, 0x7109871A) + value
    size = len(pair) + 24
    block = struct.pack("<Q", size) + pair + struct.pack("<Q", size) + MAGIC
    changed = bytearray(data[:central] + block + data[central:])
    struct.pack_into("<I", changed, eocd + len(block) + 16, central + len(block))
    return bytes(changed), central, block


class ApkCompositionTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.apk = Path(self.folder.name) / "fixture.apk"

    def write(self, data):
        self.apk.write_bytes(data)

    def test_should_reconcile_signed_universal_and_hash_all_abi_payloads(self):
        content = [(f"lib/{abi}/libapp.so", b"AOT " + abi.encode())
                   for abi in sorted(UNIVERSAL_ABIS)]
        content += [("lib/arm64-v8a/libflutter.so", b"engine"),
                    ("assets/flutter_assets/images/a.png", b"image"),
                    ("classes2.dex", b"dex"), ("META-INF/CERT.SF", b"metadata")]
        data, _, block = add_signing_block(zip_bytes(content))
        self.write(data)
        result = inspect_apk(self.apk, "universal_final", UNIVERSAL_ABIS)
        self.assertEqual(result["apk"]["layout"], "universal_three_abis")
        self.assertEqual(result["accounted_bytes"], len(data))
        self.assertEqual(result["apk"]["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(result["container_sections"]["apk_signing_block_bytes"], len(block))
        self.assertEqual(result["categories"]["dart_aot"]["entries"], 3)
        self.assertEqual(result["categories"]["android_dex"]["entries"], 1)
        for entry, (_, original) in zip(result["entries"], content):
            self.assertEqual(entry["sha256"], hashlib.sha256(original).hexdigest())
        self.assertFalse(result["apk_signing_block"]["cryptographic_verification_performed"])
        self.assertEqual(self.apk.read_bytes(), data)

    def test_should_keep_streaming_descriptors_as_explicit_gap_bytes(self):
        self.write(zip_bytes([("lib/arm64-v8a/libapp.so", b"AOT"),
                              ("assets/data.json", b"{}")] , streaming=True))
        result = inspect_apk(self.apk, "single_abi_diagnostic", {"arm64-v8a"})
        self.assertEqual(result["apk"]["layout"], "single_abi")
        self.assertEqual(result["container_sections"]["unclassified_local_gap_bytes"], 32)
        self.assertEqual(result["accounted_bytes"], self.apk.stat().st_size)
        self.assertFalse(result["apk_signing_block"]["present"])

    def test_should_reject_single_abi_as_universal_and_mismatched_expected_abi(self):
        self.write(zip_bytes([("lib/arm64-v8a/libapp.so", b"AOT")]))
        with self.assertRaisesRegex(ValueError, "three ABIs"):
            inspect_apk(self.apk, "universal_final")
        with self.assertRaisesRegex(ValueError, "ABI mismatch"):
            inspect_apk(self.apk, expected_abis={"x86_64"})

    def test_should_reject_duplicate_names_instead_of_overwriting_inventory(self):
        self.write(zip_bytes([("classes.dex", b"first"), ("classes.dex", b"second")]))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            inspect_apk(self.apk)

    def test_should_reject_malformed_signing_block(self):
        data, start, _ = add_signing_block(zip_bytes([("classes.dex", b"DEX")]))
        changed = bytearray(data)
        struct.pack_into("<Q", changed, start, 24)
        self.write(changed)
        with self.assertRaisesRegex(ValueError, "size fields disagree"):
            inspect_apk(self.apk)

    def test_should_fail_on_corrupt_payload_without_emitting_success(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("classes.dex", b"original bytes")
        changed = bytearray(output.getvalue())
        changed[30 + len("classes.dex")] ^= 1
        self.write(changed)
        with self.assertRaises(zipfile.BadZipFile):
            inspect_apk(self.apk)

    def test_should_reject_unaccounted_trailing_bytes(self):
        self.write(zip_bytes([("classes.dex", b"DEX")]) + b"trailer")
        with self.assertRaisesRegex(ValueError, "trailing bytes"):
            inspect_apk(self.apk)


if __name__ == "__main__":
    unittest.main()
