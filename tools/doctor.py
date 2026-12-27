#!/usr/bin/env python3
"""Environment and disc-dump readiness doctor for Bakugan: Defenders of the Core (PS3)."""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from sfo import KNOWN_TITLE_IDS, detect_dotc_region, parse_sfo_file  # noqa: E402

REQUIRED_PY_MODULES = [
    ("Crypto", "pycryptodome"),
    ("capstone", "capstone"),
    ("construct", "construct"),
    ("tabulate", "tabulate"),
    ("tqdm", "tqdm"),
]


def find_vs_clang_cl() -> str | None:
    found = shutil.which("clang-cl")
    if found:
        return found
    if platform.system() != "Windows":
        return None
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    vswhere = Path(program_files_x86) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.exists():
        return None
    try:
        install = subprocess.check_output(
            [
                str(vswhere),
                "-latest",
                "-products",
                "*",
                "-requires",
                "Microsoft.VisualStudio.Component.VC.Llvm.Clang",
                "-property",
                "installationPath",
            ],
            text=True,
        ).strip()
        if install:
            cand = Path(install) / "VC" / "Tools" / "Llvm" / "x64" / "bin" / "clang-cl.exe"
            if cand.exists():
                return str(cand)
    except Exception:
        return None
    return None


def status_line(ok: bool, label: str, detail: str, warn_only: bool = False) -> None:
    tag = "[ OK ]" if ok else ("[WARN]" if warn_only else "[FAIL]")
    print(f"  {tag} {label:28s} {detail}")


def main() -> int:
    print("=== Bakugan: Defenders of the Core (PS3 Recomp) -- Doctor ===")
    print(f"Host OS     : {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Repo root   : {ROOT}")
    print(f"Python      : {sys.version.split()[0]} ({sys.executable})\n")

    hard_failures = 0

    print("1. Build Toolchain")
    py_ok = sys.version_info >= (3, 10)
    status_line(py_ok, "Python >= 3.10", sys.version.split()[0])
    if not py_ok:
        hard_failures += 1

    for tool in ("git", "cmake", "ninja"):
        path = shutil.which(tool)
        status_line(bool(path), tool, path or "NOT FOUND in PATH")
        if not path:
            hard_failures += 1

    if platform.system() == "Windows":
        clang_cl = find_vs_clang_cl()
        status_line(
            bool(clang_cl),
            "clang-cl (VS2022 LLVM)",
            clang_cl or "NOT FOUND -- install VS2022 'C++ Clang Compiler for Windows'",
        )
        if not clang_cl:
            hard_failures += 1
        path_len = len(str(ROOT))
        status_line(
            path_len < 120,
            "Short repo path",
            f"{path_len} chars (recommended < 120 chars on Windows)",
            warn_only=True,
        )
    else:
        clang = shutil.which("clang")
        status_line(bool(clang), "clang", clang or "NOT FOUND")
        if not clang:
            hard_failures += 1

    print("\n2. ps3recomp SDK Pin & Python Packages")
    pins_path = ROOT / "sdk-pins.json"
    expected_commit = ""
    sdk_dir = ROOT / "third_party" / "ps3recomp"
    if pins_path.exists():
        pins = json.loads(pins_path.read_text(encoding="utf-8"))
        sdk_pin = pins.get("pins", {}).get("sdk", {})
        expected_commit = sdk_pin.get("commit", "")
        sdk_dir = ROOT / sdk_pin.get("path", "third_party/ps3recomp")

    if (sdk_dir / ".git").exists():
        try:
            actual = subprocess.check_output(
                ["git", "-C", str(sdk_dir), "rev-parse", "HEAD"],
                text=True,
            ).strip()
            match = (not expected_commit) or (actual == expected_commit)
            status_line(
                match,
                "third_party/ps3recomp",
                f"{actual[:12]}" + ("" if match else f" (expected {expected_commit[:12]})"),
                warn_only=not match,
            )
        except Exception as exc:
            status_line(False, "third_party/ps3recomp", f"git error: {exc}")
            hard_failures += 1
    else:
        status_line(
            False,
            "third_party/ps3recomp",
            "Missing -- run 'python tools/setup_sdk.py --install-deps'",
        )
        hard_failures += 1

    missing_pkgs = []
    for mod, pkg in REQUIRED_PY_MODULES:
        present = importlib.util.find_spec(mod) is not None
        status_line(present, f"python:{pkg}", "installed" if present else "missing", warn_only=True)
        if not present:
            missing_pkgs.append(pkg)

    print("\n3. Your Legal PS3 Disc Dump (game/PS3_GAME/)")
    sfo_path = ROOT / "game" / "PS3_GAME" / "PARAM.SFO"
    eboot_elf = ROOT / "game" / "PS3_GAME" / "USRDIR" / "EBOOT.elf"
    eboot_elf_upper = ROOT / "game" / "PS3_GAME" / "USRDIR" / "EBOOT.ELF"
    eboot_bin = ROOT / "game" / "PS3_GAME" / "USRDIR" / "EBOOT.BIN"

    detected_region = "auto"
    if sfo_path.exists():
        try:
            fields = parse_sfo_file(sfo_path)
            tid = str(fields.get("TITLE_ID", ""))
            detected_region = detect_dotc_region(tid)
            known = KNOWN_TITLE_IDS.get(tid)
            desc = f"{tid} ({known['region_label']})" if known else f"{tid} (unrecognized ID)"
            status_line(bool(known), "PARAM.SFO", desc, warn_only=not known)
        except Exception as exc:
            status_line(False, "PARAM.SFO", f"parse error: {exc}", warn_only=True)
    else:
        status_line(False, "PARAM.SFO", "Not placed yet (copy your disc's PS3_GAME/ into game/)", warn_only=True)

    active_elf = eboot_elf if eboot_elf.exists() else (eboot_elf_upper if eboot_elf_upper.exists() else None)
    if active_elf:
        magic = active_elf.read_bytes()[:4]
        is_elf = magic == b"\x7fELF"
        status_line(
            is_elf,
            "Decrypted EBOOT.elf",
            f"{active_elf.relative_to(ROOT)} ({'ELF64 OK' if is_elf else f'unexpected magic {magic!r}'})",
            warn_only=not is_elf,
        )
    elif eboot_bin.exists():
        status_line(
            False,
            "Decrypted EBOOT.elf",
            "Found encrypted EBOOT.BIN; decrypt it to EBOOT.elf using RPCS3 first",
            warn_only=True,
        )
    else:
        status_line(
            False,
            "Decrypted EBOOT.elf",
            "Not placed yet (expected game/PS3_GAME/USRDIR/EBOOT.elf)",
            warn_only=True,
        )

    print("\n4. Lifted Outputs")
    for name in ("recompiled-us", "recompiled-eu", "recompiled", "recompiled-smoke"):
        d = ROOT / "recomp" / name
        if (d / "ppu_recomp.h").exists():
            count = len(list(d.glob("*.cpp"))) + len(list(d.glob("*.c")))
            status_line(True, f"recomp/{name}", f"ready ({count} translation unit(s))")

    print("\nNext recommended step:")
    if not (sdk_dir / ".git").exists():
        print("  -> python tools/setup_sdk.py --install-deps")
    elif missing_pkgs:
        print(f"  -> python -m pip install -r {sdk_dir / 'tools' / 'requirements.txt'}")
    elif active_elf is None:
        print("  -> Test the toolchain right now without a disc: python tools/verify_smoke.py")
        print("  -> When you have your own PS3 disc dump, place PS3_GAME/ under game/ and run:")
        print("     python tools/analyze_and_lift.py")
    else:
        print(f"  -> python tools/analyze_and_lift.py --region {detected_region}")

    return 1 if hard_failures else 0


if __name__ == "__main__":
    sys.exit(main())
