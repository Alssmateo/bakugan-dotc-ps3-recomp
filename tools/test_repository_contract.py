#!/usr/bin/env python3
"""Repository contract & hygiene checks (requires no copyrighted PS3 disc)."""

from __future__ import annotations

import json
import py_compile
import re
import struct
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from sfo import SFO_MAGIC, detect_dotc_region, parse_sfo_bytes  # noqa: E402


def build_synthetic_sfo(entries: dict[str, str | int]) -> bytes:
    """Build a valid minimal PS3 PARAM.SFO binary payload for unit testing."""
    items = sorted(entries.items())
    key_table = bytearray()
    data_table = bytearray()
    index_rows = bytearray()

    for key, val in items:
        key_off = len(key_table)
        key_table.extend(key.encode("utf-8") + b"\x00")

        while len(data_table) % 4 != 0:
            data_table.append(0)
        data_off = len(data_table)

        if isinstance(val, int):
            raw = struct.pack("<I", val)
            fmt = 0x0404
            data_len = 4
            data_max = 4
        else:
            raw = val.encode("utf-8") + b"\x00"
            fmt = 0x0204
            data_len = len(raw)
            data_max = ((data_len + 3) // 4) * 4
            raw = raw.ljust(data_max, b"\x00")

        data_table.extend(raw)
        index_rows.extend(struct.pack("<HHIII", key_off, fmt, data_len, data_max, data_off))

    while len(key_table) % 4 != 0:
        key_table.append(0)

    key_table_start = 20 + len(index_rows)
    data_table_start = key_table_start + len(key_table)
    header = struct.pack("<4sIIII", SFO_MAGIC, 0x00000101, key_table_start, data_table_start, len(items))
    return bytes(header + index_rows + key_table + data_table)


def test_sfo_parser() -> None:
    us_sfo = build_synthetic_sfo({"TITLE_ID": "BLUS30577", "TITLE": "Bakugan: Defenders of the Core", "CATEGORY": "DG", "BOOTABLE": 1})
    eu_sfo = build_synthetic_sfo({"TITLE_ID": "BLES01036", "TITLE": "Bakugan: Defenders of the Core", "CATEGORY": "DG"})

    parsed_us = parse_sfo_bytes(us_sfo)
    assert parsed_us["TITLE_ID"] == "BLUS30577"
    assert parsed_us["CATEGORY"] == "DG"
    assert parsed_us["BOOTABLE"] == 1
    assert detect_dotc_region(parsed_us["TITLE_ID"]) == "us"

    parsed_eu = parse_sfo_bytes(eu_sfo)
    assert parsed_eu["TITLE_ID"] == "BLES01036"
    assert detect_dotc_region(parsed_eu["TITLE_ID"]) == "eu"
    assert detect_dotc_region("UNKNOWN99") == "auto"
    print("  [PASS] sfo.py binary parser & region detection")


def test_sdk_pins() -> None:
    doc = json.loads((ROOT / "sdk-pins.json").read_text(encoding="utf-8"))
    assert doc["format"] == 1
    assert "sp00nznet/ps3recomp" in doc["repository"]
    sdk = doc["pins"]["sdk"]
    assert re.match(r"^[0-9a-f]{40}$", sdk["commit"])
    assert sdk["path"] == "third_party/ps3recomp"
    print("  [PASS] sdk-pins.json format & pinned SHA-1")


def test_config_toml() -> None:
    cfg = tomllib.loads((ROOT / "recomp" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["game"]["title_id_us"] == "BLUS30577"
    assert cfg["game"]["title_id_eu"] == "BLES01036"
    assert cfg["game"]["category"] == "DG"
    print("  [PASS] recomp/config.toml schema & Title IDs")


def test_python_syntax() -> None:
    py_files = sorted((ROOT / "tools").glob("*.py"))
    assert py_files, "No Python files found under tools/"
    for f in py_files:
        py_compile.compile(str(f), doraise=True)
    print(f"  [PASS] Python syntax check ({len(py_files)} files)")


def test_public_tree_hygiene() -> None:
    checker = ROOT / "third_party" / "ps3recomp" / "tools" / "check_public_tree.py"
    if not checker.exists() or not (ROOT / ".git").exists():
        print("  [SKIP] check_public_tree.py (SDK or .git not initialized yet)")
        return
    res = subprocess.run(
        [sys.executable, str(checker), "--root", str(ROOT)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise AssertionError(f"check_public_tree.py failed:\n{res.stdout}\n{res.stderr}")
    print("  [PASS] ps3recomp check_public_tree.py clean-room hygiene")


def main() -> int:
    print("=== Repository Contract Tests ===")
    test_sfo_parser()
    test_sdk_pins()
    test_config_toml()
    test_python_syntax()
    test_public_tree_hygiene()
    print("All repository contract checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
