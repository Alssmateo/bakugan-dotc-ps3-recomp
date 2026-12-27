#!/usr/bin/env python3
"""
End-to-end PS3 analysis and static lifting pipeline for
Bakugan: Defenders of the Core (BLUS30577 NTSC-U / BLES01036 PAL).

Given your legally dumped & decrypted PS3 executable (game/PS3_GAME/USRDIR/EBOOT.elf):
  1. Validates ELF64 big-endian PowerPC format (and rejects encrypted SCE SELF).
  2. Reads PARAM.SFO to identify BLUS30577 (US) vs BLES01036 (EU).
  3. Runs ps3recomp analysis tools (triage_elf, elf_parser, prx_analyzer,
     ppu_loader, find_functions) and generates analysis/<region>/readiness_report.md.
  4. Lifts PPU functions (--hle-stubs --chunks 16) -> recomp/recompiled-<region>/
     and generates ppu_hle_nids.cpp.
  5. Extracts and attempts to lift embedded SPU ELF images -> recomp/spu-<region>/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from sfo import KNOWN_TITLE_IDS, detect_dotc_region, parse_sfo_file  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd: list[str], stdout_file: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    print("[pipeline] $", " ".join(str(x) for x in cmd))
    if stdout_file is not None:
        stdout_file.parent.mkdir(parents=True, exist_ok=True)
        with stdout_file.open("w", encoding="utf-8") as out:
            return subprocess.run(cmd, stdout=out, stderr=subprocess.PIPE, text=True, check=check)
    return subprocess.run(cmd, check=check, text=True)


def find_default_elf() -> Path:
    candidates = [
        ROOT / "game" / "PS3_GAME" / "USRDIR" / "EBOOT.elf",
        ROOT / "game" / "PS3_GAME" / "USRDIR" / "EBOOT.ELF",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return candidates[0]


def validate_decrypted_ppc64_elf(elf_path: Path) -> None:
    if not elf_path.exists():
        raise FileNotFoundError(
            f"Decrypted ELF not found: {elf_path}\n"
            "Copy your own PS3 disc's PS3_GAME/ folder into game/PS3_GAME/ and decrypt "
            "PS3_GAME/USRDIR/EBOOT.BIN -> game/PS3_GAME/USRDIR/EBOOT.elf (e.g. via RPCS3)."
        )
    hdr = elf_path.read_bytes()[:20]
    if hdr[:4] == b"SCE\x00":
        raise ValueError(
            f"{elf_path} is still an encrypted PS3 SELF (magic 'SCE\\0'), not a decrypted ELF.\n"
            "Decrypt EBOOT.BIN first (in RPCS3: Utilities -> Decrypt PS3 Binaries, or enable "
            "'Dump Executable' when launching your own copy) and pass the decrypted EBOOT.elf."
        )
    if hdr[:4] != b"\x7fELF" or len(hdr) < 20:
        raise ValueError(f"{elf_path} is not a valid ELF file (magic={hdr[:4]!r})")
    elf_class, elf_data = hdr[4], hdr[5]
    if elf_class != 2 or elf_data != 2:
        raise ValueError(
            f"{elf_path} is not a 64-bit big-endian PS3 PPU ELF "
            f"(class={elf_class}, endian={elf_data})"
        )


def infer_code_end(imports_json_path: Path) -> int | None:
    """
    If EBOOT.imports.json records firmware import stub addresses, the lowest
    stub VA is a useful diagnostic hint for where game .text ends before
    import trampolines / .rodata (matching Battle Brawlers' --code-end workflow).
    """
    if not imports_json_path.exists():
        return None
    try:
        items = json.loads(imports_json_path.read_text(encoding="utf-8"))
        stubs = []
        for entry in items:
            raw = entry.get("stub")
            if isinstance(raw, int) and raw > 0:
                stubs.append(raw)
            elif isinstance(raw, str) and raw.startswith("0x"):
                stubs.append(int(raw, 16))
        return min(stubs) if stubs else None
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyze and statically lift Bakugan: Defenders of the Core (PS3)"
    )
    parser.add_argument("--elf", type=Path, default=find_default_elf(), help="Path to decrypted EBOOT.elf")
    parser.add_argument("--sfo", type=Path, help="Optional path to PARAM.SFO")
    parser.add_argument(
        "--sdk",
        type=Path,
        default=ROOT / "third_party" / "ps3recomp",
        help="Path to ps3recomp SDK checkout",
    )
    parser.add_argument(
        "--region",
        choices=("auto", "us", "eu"),
        default="auto",
        help="Region tag (auto-detected from PARAM.SFO when available)",
    )
    parser.add_argument("--chunks", type=int, default=16, help="Number of PPU C++ translation units")
    parser.add_argument(
        "--code-end",
        help="Optional hex upper bound passed to ppu_lifter.py --code-end (e.g. 0x554488)",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Run ELF/PRX/OPD/SPU analysis and generate readiness_report.md without lifting C++",
    )
    args = parser.parse_args(argv)

    sdk_tools = args.sdk / "tools"
    if not (sdk_tools / "ppu_lifter.py").exists():
        raise FileNotFoundError(
            f"ps3recomp tools not found under {sdk_tools}. Run 'python tools/setup_sdk.py' first."
        )

    elf_path = args.elf.resolve()
    validate_decrypted_ppc64_elf(elf_path)

    # Locate PARAM.SFO next to USRDIR/ if not supplied explicitly.
    sfo_path = args.sfo
    if sfo_path is None:
        candidate = elf_path.parent.parent / "PARAM.SFO"
        if candidate.exists():
            sfo_path = candidate

    sfo_fields: dict[str, object] = {}
    title_id = ""
    if sfo_path and sfo_path.exists():
        sfo_fields = parse_sfo_file(sfo_path)
        title_id = str(sfo_fields.get("TITLE_ID", ""))

    region = args.region
    if region == "auto":
        detected = detect_dotc_region(title_id)
        region = detected if detected in ("us", "eu") else "generic"

    analysis_dir = ROOT / "analysis" / region
    recomp_dir = ROOT / "recomp" / (f"recompiled-{region}" if region in ("us", "eu") else "recompiled")
    spu_extract_dir = analysis_dir / "spu_eboot"
    spu_lift_dir = ROOT / "recomp" / (f"spu-{region}" if region in ("us", "eu") else "spu")
    analysis_dir.mkdir(parents=True, exist_ok=True)

    py = sys.executable
    elf_sha = sha256_file(elf_path)
    print(f"[pipeline] Target ELF : {elf_path}")
    print(f"[pipeline] SHA-256    : {elf_sha}")
    print(f"[pipeline] TITLE_ID   : {title_id or '(unknown)'} -> region '{region}'")

    # Phase 3: Triage, ELF info, PRX coverage
    run_cmd([py, str(sdk_tools / "triage_elf.py"), str(elf_path)], stdout_file=analysis_dir / "triage.txt", check=False)
    run_cmd([py, str(sdk_tools / "elf_parser.py"), str(elf_path), "--all"], stdout_file=analysis_dir / "elf_info.json", check=False)
    run_cmd([py, str(sdk_tools / "elf_parser.py"), str(elf_path), "--imports"], stdout_file=analysis_dir / "imports.json", check=False)
    run_cmd([py, str(sdk_tools / "prx_analyzer.py"), str(elf_path), "--stubs"], stdout_file=analysis_dir / "prx_coverage.txt", check=False)

    # Phase 4: OPD loader + heuristic function discovery
    run_cmd([py, str(sdk_tools / "ppu_loader.py"), str(elf_path), "-o", str(analysis_dir)])

    opd_funcs_file = analysis_dir / f"{elf_path.stem}.functions.json"
    imports_file = analysis_dir / f"{elf_path.stem}.imports.json"
    merged_funcs_file = analysis_dir / "functions.json"
    if opd_funcs_file.exists():
        run_cmd(
            [
                py,
                str(sdk_tools / "find_functions.py"),
                str(elf_path),
                "--seed-json",
                str(opd_funcs_file),
                "--output",
                str(merged_funcs_file),
            ],
            check=False,
        )

    # Extract embedded SPU ELF images
    spu_extract_dir.mkdir(parents=True, exist_ok=True)
    run_cmd(
        [py, str(sdk_tools / "extract_spu_images.py"), str(elf_path), "-o", str(spu_extract_dir)],
        check=False,
    )
    spu_images = sorted(spu_extract_dir.glob("*.elf")) + sorted(spu_extract_dir.glob("*.ELF"))
    sprx_files = sorted(elf_path.parent.glob("*.sprx")) + sorted(elf_path.parent.glob("*.SPRX"))

    opd_count = len(json.loads(opd_funcs_file.read_text(encoding="utf-8"))) if opd_funcs_file.exists() else 0
    merged_count = len(json.loads(merged_funcs_file.read_text(encoding="utf-8"))) if merged_funcs_file.exists() else 0
    import_count = len(json.loads(imports_file.read_text(encoding="utf-8"))) if imports_file.exists() else 0
    hint_code_end = infer_code_end(imports_file)

    spu_lift_status = "Skipped (--analyze-only)"
    if not args.analyze_only:
        # Phase 5A: Lift PPU code
        recomp_dir.mkdir(parents=True, exist_ok=True)
        lift_cmd = [
            py,
            str(sdk_tools / "ppu_lifter.py"),
            str(elf_path),
            "--functions",
            str(opd_funcs_file),
            "--hle-stubs",
            str(imports_file),
            "--chunks",
            str(args.chunks),
            "--output",
            str(recomp_dir),
        ]
        if args.code_end:
            lift_cmd.extend(["--code-end", args.code_end])
        run_cmd(lift_cmd)

        # Phase 5B: Generate full HLE NID table
        run_cmd(
            [
                py,
                str(sdk_tools / "gen_hle_nids.py"),
                "--all",
                "--out",
                str(recomp_dir / "ppu_hle_nids.cpp"),
            ]
        )

        # Phase 5C: Lift embedded SPU workloads (if any were discovered)
        if spu_images:
            spu_lift_dir.mkdir(parents=True, exist_ok=True)
            spu_res = run_cmd(
                [
                    py,
                    str(sdk_tools / "build_spu_workloads.py"),
                    "--images",
                    str(spu_extract_dir),
                    "--lifted",
                    str(spu_lift_dir),
                    "--out",
                    str(spu_lift_dir / "spu_workloads.c"),
                    "--register-fn",
                    "dotc_spu_register_all",
                    "--title",
                    "dotc",
                    "--constructor",
                    "--allow-partial",
                ],
                check=False,
            )
            spu_lift_status = (
                f"Completed ({len(spu_images)} extracted image(s), rc={spu_res.returncode})"
            )
        else:
            spu_lift_status = "No embedded SPU ELFs found in EBOOT.elf"

    # Generate human-readable readiness report
    known_info = KNOWN_TITLE_IDS.get(title_id, {})
    report_lines = [
        "# Bakugan: Defenders of the Core (PS3) -- Readiness Report",
        "",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}",
        f"- **TITLE_ID:** `{title_id or 'UNKNOWN'}` ({known_info.get('region_label', 'unverified')})",
        f"- **Detected Region Tag:** `{region}`",
        f"- **EBOOT.elf SHA-256:** `{elf_sha}`",
        f"- **OPD Functions (`ppu_loader.py`):** {opd_count}",
        f"- **Merged Functions (`find_functions.py`):** {merged_count}",
        f"- **Firmware Imports:** {import_count}",
        f"- **Lowest Import Stub VA (candidate `--code-end`):** "
        f"`{hex(hint_code_end) if hint_code_end is not None else 'n/a'}`",
        f"- **Embedded SPU ELFs in EBOOT:** {len(spu_images)}",
        f"- **SPU Lift Status:** {spu_lift_status}",
        f"- **External `.sprx` Modules in `USRDIR/`:** {len(sprx_files)}",
        "",
        "## Generated Artifacts",
        f"- Analysis outputs: `analysis/{region}/`",
        f"- Lifted PPU output: `{recomp_dir.relative_to(ROOT)}/`",
        f"- Lifted SPU output: `{spu_lift_dir.relative_to(ROOT)}/`",
        "",
        "## Next Steps",
        "1. Review `prx_coverage.txt` and `triage.txt` in this directory for any unresolved NIDs.",
        "2. If `ppu_lifter.py` warned about data promoted to code, re-run with `--code-end <VA>`.",
        f"3. Build on Windows x64: `powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1 -Region {region.upper() if region in ('us', 'eu') else 'AUTO'}`",
        "4. Launch and inspect `diagnostics/run.log`, comparing missing NIDs or sysmodule loads against RPCS3.",
        "",
    ]
    report_path = analysis_dir / "readiness_report.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\n[pipeline] Readiness report written to: {report_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[pipeline] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
