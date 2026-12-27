#!/usr/bin/env python3
"""Minimal pure-Python PS3 PARAM.SFO binary parser."""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Any

SFO_MAGIC = b"\x00PSF"
FMT_UTF8_SPECIAL = 0x0004
FMT_UTF8 = 0x0204
FMT_INT32 = 0x0404

KNOWN_TITLE_IDS = {
    "BLUS30577": {
        "region": "us",
        "region_label": "NTSC-U (USA / Americas)",
        "title": "Bakugan: Defenders of the Core",
    },
    "BLES01036": {
        "region": "eu",
        "region_label": "PAL (Europe / Australia)",
        "title": "Bakugan: Defenders of the Core",
    },
}


def parse_sfo_bytes(data: bytes) -> dict[str, Any]:
    """Parse a PS3 PARAM.SFO payload into a dictionary of key -> value."""
    if len(data) < 20:
        raise ValueError("PARAM.SFO is too small (< 20 bytes)")
    magic, _version, key_table_off, data_table_off, entry_count = struct.unpack_from(
        "<4sIIII", data, 0
    )
    if magic != SFO_MAGIC:
        raise ValueError(f"Invalid PARAM.SFO magic: {magic!r} (expected {SFO_MAGIC!r})")

    result: dict[str, Any] = {}
    for i in range(entry_count):
        entry_off = 20 + i * 16
        if entry_off + 16 > len(data):
            raise ValueError(f"PARAM.SFO entry {i} extends past end of file")
        key_rel, data_fmt, data_len, _data_max, data_rel = struct.unpack_from(
            "<HHIII", data, entry_off
        )

        key_start = key_table_off + key_rel
        key_end = data.find(b"\x00", key_start)
        if key_end < 0:
            raise ValueError(f"Unterminated key string at entry {i}")
        key = data[key_start:key_end].decode("utf-8", errors="replace")

        val_start = data_table_off + data_rel
        val_end = val_start + data_len
        if val_end > len(data):
            raise ValueError(f"Value for key {key!r} extends past end of file")
        raw = data[val_start:val_end]

        if data_fmt in (FMT_UTF8, FMT_UTF8_SPECIAL):
            result[key] = raw.rstrip(b"\x00").decode("utf-8", errors="replace")
        elif data_fmt == FMT_INT32 and len(raw) >= 4:
            result[key] = struct.unpack_from("<I", raw, 0)[0]
        else:
            result[key] = raw.hex()

    return result


def parse_sfo_file(path: str | Path) -> dict[str, Any]:
    return parse_sfo_bytes(Path(path).read_bytes())


def detect_dotc_region(title_id: str | None) -> str:
    """Return 'us', 'eu', or 'auto' for a PS3 TITLE_ID."""
    if not title_id:
        return "auto"
    info = KNOWN_TITLE_IDS.get(title_id.strip().upper())
    return info["region"] if info else "auto"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect a PS3 PARAM.SFO file")
    parser.add_argument("sfo", type=Path, help="Path to PARAM.SFO")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args(argv)

    fields = parse_sfo_file(args.sfo)
    if args.json:
        print(json.dumps(fields, indent=2, ensure_ascii=False))
        return 0

    tid = str(fields.get("TITLE_ID", ""))
    region = detect_dotc_region(tid)
    print(f"TITLE_ID : {tid or '(missing)'} (detected DotC region: {region})")
    for key in ("TITLE", "CATEGORY", "APP_VER", "VERSION", "PS3_SYSTEM_VER"):
        if key in fields:
            print(f"{key:9s}: {fields[key]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
