#!/usr/bin/env python3
"""Clone or verify the pinned sp00nznet/ps3recomp SDK from sdk-pins.json."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


def run_git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def has_commit(repo: Path, commit: str) -> bool:
    res = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}"],
        capture_output=True,
        text=True,
    )
    return res.returncode == 0 and res.stdout.strip() == commit


def sync_pin(root: Path, url: str, role: str, pin: dict[str, str]) -> Path:
    commit = pin["commit"]
    if not COMMIT_RE.match(commit):
        raise ValueError(f"{role}: invalid SHA-1 commit {commit!r}")

    rel_path = Path(pin["path"])
    if rel_path.is_absolute() or ".." in rel_path.parts:
        raise ValueError(f"{role}: pin path must stay inside repository root")

    target = root / rel_path
    if not (target / ".git").exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"[setup_sdk] Cloning {url} -> {rel_path} ...")
        subprocess.run(
            ["git", "clone", "--no-checkout", url, str(target)],
            check=True,
        )
    else:
        dirty = run_git(target, "status", "--porcelain", "--untracked-files=no")
        if dirty:
            raise RuntimeError(
                f"{role}: local modifications detected in {rel_path}; "
                "commit, stash, or revert them before syncing the pinned SDK."
            )
        if not has_commit(target, commit):
            print(f"[setup_sdk] Fetching {commit[:12]} from {url} ...")
            run_git(target, "fetch", "--tags", url)

    if not has_commit(target, commit):
        run_git(target, "fetch", url, commit)

    run_git(target, "checkout", "--quiet", "--detach", commit)
    actual = run_git(target, "rev-parse", "HEAD")
    if actual != commit:
        raise RuntimeError(f"{role}: expected HEAD {commit}, got {actual}")

    print(f"[setup_sdk] {role} ready at {rel_path} ({commit[:12]})")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch pinned ps3recomp SDK")
    parser.add_argument(
        "--pins",
        type=Path,
        default=ROOT / "sdk-pins.json",
        help="Path to sdk-pins.json",
    )
    parser.add_argument(
        "--url",
        help="Override repository URL (for example a local mirror or clone)",
    )
    parser.add_argument(
        "--install-deps",
        action="store_true",
        help="Install ps3recomp Python tool dependencies with the current Python interpreter",
    )
    args = parser.parse_args(argv)

    doc = json.loads(args.pins.read_text(encoding="utf-8"))
    if doc.get("format") != 1 or not doc.get("pins"):
        raise ValueError("Unsupported sdk-pins.json format")

    sdk_path: Path | None = None
    for role, pin in doc["pins"].items():
        url = args.url or pin.get("repository") or doc["repository"]
        path = sync_pin(ROOT, url, role, pin)
        if role == "sdk":
            sdk_path = path

    if args.install_deps and sdk_path is not None:
        req = sdk_path / "tools" / "requirements.txt"
        if req.exists():
            print(f"[setup_sdk] Installing Python dependencies from {req} ...")
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "-r", str(req)],
                check=True,
            )

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[setup_sdk] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
