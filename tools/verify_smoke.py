#!/usr/bin/env python3
"""
End-to-end toolchain & runner verification without requiring a copyrighted PS3 disc.

Generates ps3recomp's synthetic PPU smoke ELF (big-endian PPC64 ELF + OPD + PT_TLS +
BSS + GCM FIFO + PPU threads + VBlank callback), compiles BakuganDotCRecomp in SMOKE
mode with our real CMakeLists.txt, main.cpp, and stubs.cpp, runs it, and verifies
every milestone and the guest's expected exit status (0x27 / 39).
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXPECTED_MARKERS = [
    "[smoke] entry: the loader resolved the entry OPD and dispatched _start",
    "[smoke] image: PT_LOAD data, the BSS tail and the TLS template are live",
    "[smoke] hle: _cellGcmInitBody dispatched through the NID bridge",
    "[smoke] thread: sys_ppu_thread_create returned a thread id",
    "[smoke] thread: the guest thread body is running on its own host thread",
    "[smoke] thread: sys_ppu_thread_join handed back the thread's exit status",
    "[smoke] frame 1: cleared and flipped through the FIFO",
    "[smoke] frame 2: cleared and flipped through the FIFO",
    "[smoke] frame 3: cleared and flipped through the FIFO",
    "[smoke] vblank: the guest's handler ran on the guest thread",
    "[smoke] exit: calling sys_process_exit",
    "[smoke] OK: sys_process_exit received status 39",
    "[smoke] PASS",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and run the ps3recomp smoke test through BakuganDotCRecomp")
    parser.add_argument("--sdk", type=Path, default=ROOT / "third_party" / "ps3recomp")
    parser.add_argument("--build-type", default="RelWithDebInfo")
    parser.add_argument("--keep-artifacts", action="store_true", help="Keep recomp/recompiled-smoke and recomp/build-smoke")
    args = parser.parse_args(argv)

    sdk = args.sdk.resolve()
    make_smoke = sdk / "tools" / "make_smoke_elf.py"
    smoke_src = sdk / "runtime" / "ppu" / "tests" / "smoke" / "smoke_recomp.c"
    if not make_smoke.exists() or not smoke_src.exists():
        raise FileNotFoundError(
            f"ps3recomp smoke harness not found under {sdk}. Run 'python tools/setup_sdk.py' first."
        )

    smoke_recomp_dir = ROOT / "recomp" / "recompiled-smoke"
    smoke_build_dir = ROOT / "recomp" / "build-smoke"
    smoke_recomp_dir.mkdir(parents=True, exist_ok=True)
    smoke_elf = smoke_build_dir / "smoke.elf"
    smoke_build_dir.mkdir(parents=True, exist_ok=True)

    print("[smoke] Generating synthetic PS3 ELF + ppu_recomp.h ...")
    subprocess.run(
        [
            sys.executable,
            str(make_smoke),
            "--out",
            str(smoke_elf),
            "--header",
            str(smoke_recomp_dir / "ppu_recomp.h"),
        ],
        check=True,
    )
    shutil.copy2(smoke_src, smoke_recomp_dir / "smoke_recomp.c")

    cmake_cmd = [
        "cmake",
        "-S",
        str(ROOT / "recomp"),
        "-B",
        str(smoke_build_dir),
        "-G",
        "Ninja",
        f"-DCMAKE_BUILD_TYPE={args.build_type}",
        "-DDOTC_REGION=SMOKE",
        f"-DPS3RECOMP_DIR={sdk}",
        f"-DRECOMP_DIR={smoke_recomp_dir}",
    ]
    if platform.system() != "Windows":
        clang = shutil.which("clang")
        clangxx = shutil.which("clang++")
        if clang and clangxx:
            cmake_cmd.extend([f"-DCMAKE_C_COMPILER={clang}", f"-DCMAKE_CXX_COMPILER={clangxx}"])

    print("[smoke] Configuring CMake ...")
    subprocess.run(cmake_cmd, check=True)

    print("[smoke] Building BakuganDotCRecomp-Smoke ...")
    subprocess.run(["cmake", "--build", str(smoke_build_dir)], check=True)

    exe_name = "BakuganDotCRecomp-Smoke.exe" if platform.system() == "Windows" else "BakuganDotCRecomp-Smoke"
    exe_path = smoke_build_dir / exe_name
    if not exe_path.exists():
        raise FileNotFoundError(f"Expected built executable at {exe_path}")

    print(f"[smoke] Running {exe_path} {smoke_elf} ...")
    env = os.environ.copy()
    env.setdefault("SDL_AUDIODRIVER", "dummy")
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    res = subprocess.run(
        [str(exe_path), str(smoke_elf)],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    combined = (res.stdout or "") + "\n" + (res.stderr or "")
    print(combined)

    missing = [m for m in EXPECTED_MARKERS if m not in combined]
    if res.returncode != 0 or missing:
        print(
            f"[smoke] FAILED (exit={res.returncode}, expected=0, "
            f"missing_markers={len(missing)})",
            file=sys.stderr,
        )
        for m in missing:
            print(f"  MISSING: {m}", file=sys.stderr)
        return 1

    print(f"[smoke] PASSED! All {len(EXPECTED_MARKERS)} PS3 guest boot checks verified.")

    if not args.keep_artifacts:
        shutil.rmtree(smoke_recomp_dir, ignore_errors=True)
        shutil.rmtree(smoke_build_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[smoke] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
