"""Read-only APK ZIP composition, entry hashes and exact container accounting.

This inventory is not an Android signature verifier or a Dart AOT attribution
engine. ZIP32 only: unsupported/malformed layouts fail rather than hide bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import zipfile
from collections import Counter
from pathlib import Path
from typing import BinaryIO, Any

UNIVERSAL_ABIS = {"armeabi-v7a", "arm64-v8a", "x86_64"}
MAGIC = b"APK Sig Block 42"
CHUNK = 1024 * 1024


def hash_stream(stream: BinaryIO, length: int | None = None) -> str:
    digest = hashlib.sha256()
    remaining = length
    while remaining is None or remaining > 0:
        block = stream.read(CHUNK if remaining is None else min(CHUNK, remaining))
        if not block:
            if remaining not in (None, 0):
                raise ValueError("Unexpected end of file while hashing region")
            break
        digest.update(block)
        if remaining is not None:
            remaining -= len(block)
    return digest.hexdigest()


def read_at(stream: BinaryIO, offset: int, size: int) -> bytes:
    if offset < 0 or size < 0:
        raise ValueError("Negative ZIP region")
    stream.seek(offset)
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("Truncated ZIP region")
    return data


def region(stream: BinaryIO, offset: int, size: int) -> dict[str, Any]:
    if offset < 0 or size < 0:
        raise ValueError("Overlapping ZIP regions")
    stream.seek(offset)
    return {"offset": offset, "bytes": size, "sha256": hash_stream(stream, size)}


def end_record(stream: BinaryIO, file_size: int) -> dict[str, int]:
    tail_start = max(0, file_size - 22 - 65535)
    tail = read_at(stream, tail_start, file_size - tail_start)
    cursor = len(tail)
    while True:
        cursor = tail.rfind(b"PK\x05\x06", 0, cursor)
        if cursor < 0:
            raise ValueError("ZIP EOCD absent, truncated, or followed by trailing bytes")
        if cursor + 22 <= len(tail):
            fields = struct.unpack_from("<4s4H2IH", tail, cursor)
            if cursor + 22 + fields[7] == len(tail):
                break
    _, disk, central_disk, disk_entries, total, size, offset, comment = fields
    if disk or central_disk or disk_entries != total:
        raise ValueError("Multi-disk ZIP unsupported")
    if total == 0xFFFF or size == 0xFFFFFFFF or offset == 0xFFFFFFFF:
        raise ValueError("ZIP64 unsupported")
    absolute = tail_start + cursor
    if absolute >= 20 and read_at(stream, absolute - 20, 4) == b"PK\x06\x07":
        raise ValueError("ZIP64 unsupported")
    if offset + size != absolute:
        raise ValueError("Central directory must immediately precede EOCD")
    return {"offset": absolute, "bytes": 22 + comment, "entry_count": total,
            "central_offset": offset, "central_bytes": size}


def signing_block(stream: BinaryIO, central: int) -> dict[str, Any]:
    if central < 24 or read_at(stream, central - 16, 16) != MAGIC:
        return {"present": False, "offset": central, "bytes": 0, "items": []}
    size = struct.unpack("<Q", read_at(stream, central - 24, 8))[0]
    start = central - size - 8
    if size < 24 or start < 0:
        raise ValueError("Invalid APK Signing Block size")
    if struct.unpack("<Q", read_at(stream, start, 8))[0] != size:
        raise ValueError("APK Signing Block size fields disagree")
    cursor, items = start + 8, []
    while cursor < central - 24:
        item_size = struct.unpack("<Q", read_at(stream, cursor, 8))[0]
        if item_size < 4 or cursor + 8 + item_size > central - 24:
            raise ValueError("Invalid APK Signing Block item size")
        identifier = struct.unpack("<I", read_at(stream, cursor + 8, 4))[0]
        items.append({"id": f"0x{identifier:08x}",
                      "record_offset": cursor, "record_bytes": item_size + 8,
                      "value": region(stream, cursor + 12, item_size - 4)})
        cursor += 8 + item_size
    if cursor != central - 24:
        raise ValueError("APK Signing Block item boundary mismatch")
    return {"present": True, **region(stream, start, size + 8), "items": items,
            "cryptographic_verification_performed": False}


def category(name: str, is_directory: bool = False) -> str:
    if is_directory:
        return "directory"
    parts = name.split("/")
    if len(parts) == 3 and parts[0] == "lib":
        if parts[2] == "libapp.so":
            return "dart_aot"
        if parts[2] == "libflutter.so":
            return "flutter_engine"
        return "other_native_library"
    if name.startswith("assets/flutter_assets/"):
        return "flutter_assets"
    if name.startswith("assets/"):
        return "other_assets"
    if re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", name):
        return "android_dex"
    if name.startswith("META-INF/"):
        return "meta_inf"
    if name.startswith("kotlin/") or name.endswith(".kotlin_builtins"):
        return "kotlin_metadata"
    if name.startswith("res/"):
        return "android_resources"
    if name in {"AndroidManifest.xml", "resources.arsc"}:
        return "manifest_and_resource_table"
    return "other"


def inspect_apk(path: Path, role: str = "unspecified",
                expected_abis: set[str] | None = None) -> dict[str, Any]:
    path = path.resolve(strict=True)
    original_stat = path.stat()
    entries, totals, gaps = [], {}, []
    with path.open("rb") as stream, zipfile.ZipFile(path) as archive:
        original_hash = hash_stream(stream)
        eocd = end_record(stream, original_stat.st_size)
        signing = signing_block(stream, eocd["central_offset"])
        infos = sorted(archive.infolist(), key=lambda item: item.header_offset)
        if len(infos) != eocd["entry_count"]:
            raise ValueError("ZIP entry count disagrees with EOCD")
        names = [item.filename for item in infos]
        if len(set(names)) != len(names):
            raise ValueError("Duplicate ZIP entry names make composition ambiguous")
        cursor = 0
        for info in infos:
            if info.flag_bits & 1:
                raise ValueError("Encrypted ZIP entry unsupported")
            if info.header_offset < cursor:
                raise ValueError("Overlapping ZIP entry offsets")
            if info.header_offset > cursor:
                gaps.append(region(stream, cursor, info.header_offset - cursor))
            header = read_at(stream, info.header_offset, 30)
            if header[:4] != b"PK\x03\x04":
                raise ValueError("ZIP local header signature absent")
            name_size, extra_size = struct.unpack_from("<HH", header, 26)
            header_size = 30 + name_size + extra_size
            payload_start = info.header_offset + header_size
            cursor = payload_start + info.compress_size
            if cursor > signing["offset"]:
                raise ValueError("ZIP payload overlaps signing block/central directory")
            with archive.open(info) as uncompressed:
                content_hash = hash_stream(uncompressed)
            item_category = category(info.filename, info.is_dir())
            parts = info.filename.split("/")
            abi = parts[1] if len(parts) == 3 and parts[0] == "lib" else None
            entry = {"name": info.filename, "category": item_category, "abi": abi,
                     "is_directory": info.is_dir(), "compression_method": info.compress_type,
                     "flags": info.flag_bits, "crc32": f"{info.CRC:08x}",
                     "zip_timestamp": list(info.date_time),
                     "compressed_bytes": info.compress_size,
                     "uncompressed_bytes": info.file_size, "sha256": content_hash,
                     "local_header": region(stream, info.header_offset, header_size),
                     "compressed_payload": region(stream, payload_start, info.compress_size)}
            entries.append(entry)
            bucket = totals.setdefault(item_category, Counter())
            bucket.update({"entries": 1, "compressed_bytes": info.compress_size,
                           "uncompressed_bytes": info.file_size})
        if cursor > signing["offset"]:
            raise ValueError("ZIP local area overlaps signing block/central directory")
        if cursor < signing["offset"]:
            gaps.append(region(stream, cursor, signing["offset"] - cursor))
        sections = {
            "compressed_payload_bytes": sum(item["compressed_bytes"] for item in entries),
            "local_header_bytes": sum(item["local_header"]["bytes"] for item in entries),
            "unclassified_local_gap_bytes": sum(item["bytes"] for item in gaps),
            "apk_signing_block_bytes": signing["bytes"],
            "central_directory_bytes": eocd["central_bytes"],
            "end_record_and_comment_bytes": eocd["bytes"],
        }
        if sum(sections.values()) != original_stat.st_size:
            raise ValueError("APK container accounting does not sum to file size")
        central = region(stream, eocd["central_offset"], eocd["central_bytes"])
        end = region(stream, eocd["offset"], eocd["bytes"])
        abis = {item["abi"] for item in entries if item["abi"] is not None}
        if expected_abis is not None and abis != expected_abis:
            raise ValueError(f"APK ABI mismatch: observed={sorted(abis)}, expected={sorted(expected_abis)}")
        layout = ("universal_three_abis" if abis == UNIVERSAL_ABIS else
                  "single_abi" if len(abis) == 1 else "multi_abi" if abis else "no_native_abi")
        if role in {"universal_final", "frozen_runtime"} and abis != UNIVERSAL_ABIS:
            raise ValueError("Universal/frozen-runtime role requires the protocol's three ABIs")
        if role == "single_abi_diagnostic" and len(abis) != 1:
            raise ValueError("Single-ABI diagnostic role requires exactly one ABI")
        stream.seek(0)
        current_stat = path.stat()
        if (hash_stream(stream) != original_hash or
                (current_stat.st_size, current_stat.st_mtime_ns, current_stat.st_ino) !=
                (original_stat.st_size, original_stat.st_mtime_ns, original_stat.st_ino)):
            raise ValueError("Input APK changed during the read-only audit")
    return {
        "schema_version": 1, "tool": "audit_apk_composition_v2",
        "apk": {"path": path.as_posix(), "bytes": original_stat.st_size,
                "mb_decimal": original_stat.st_size / 1_000_000, "sha256": original_hash,
                "role": role, "layout": layout, "observed_abis": sorted(abis)},
        "categories": {key: dict(value) for key, value in sorted(totals.items())},
        "entries": entries, "container_sections": sections,
        "accounted_bytes": sum(sections.values()), "unaccounted_bytes": 0,
        "unclassified_local_gaps": gaps, "apk_signing_block": signing,
        "central_directory": central, "end_record": end,
        "limitations": [
            "ZIP composition is not installed size, process memory, or download size.",
            "Uncompressed libapp.so includes all Dart AOT; package attribution requires the separate Flutter analyze-size JSON.",
            "Local gaps can contain ZIP descriptors/alignment. Their bytes and hashes are recorded without guessing their purpose.",
            "APK Signing Block items are inventoried by ID and hash; signatures and signer identity are not cryptographically verified.",
            "The role is supplied by the caller; ABI layout is observed. Build flags require the corresponding build receipt.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--role", choices=("unspecified", "universal_final", "frozen_runtime",
                                         "single_abi_diagnostic"), default="unspecified")
    parser.add_argument("--expected-abi", action="append", default=None)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists; choose a new path to preserve evidence")
    payload = inspect_apk(args.apk, args.role,
                          set(args.expected_abi) if args.expected_abi is not None else None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"output": str(args.output), "apk": payload["apk"],
                      "accounted_bytes": payload["accounted_bytes"],
                      "entries": len(payload["entries"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
