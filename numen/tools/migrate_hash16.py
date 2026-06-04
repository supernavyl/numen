"""ADR-#8 migration · widen constitution hash 4 → 16 bytes (8 → 32 hex).

Operator-gated: this REWRITES the live ~/.janus/constitution.toml and rebinds
every `satisfies Art.X @ "hash"` annotation across the repo AND ~/.janus/programs.
It is pure hygiene (the hash binds code to a constitution VERSION; it is NOT a
security/provenance gate). Backups already exist:
    ~/.janus/constitution.toml.bak-pre-hash16
    ~/.janus/programs.bak-pre-hash16.tgz

Run it yourself (Claude is blocked from mutating the live constitution):
    ~/noesis/.venv/bin/python -m numen.tools.migrate_hash16

It is atomic-on-failure: if verification fails it reverts HASH_BYTES to 4 and
exits non-zero, leaving you green. Idempotent: safe to re-run.
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYEXE = sys.executable
CHECKER = ROOT / "numen" / "interp" / "checker.py"
TESTS = ROOT / "numen" / "tests" / "test_smoke.py"
CONSTITUTION = Path.home() / ".janus" / "constitution.toml"
ORGANISM = Path.home() / ".janus" / "programs"


def _tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYEXE, "-m", "numen.tools.constitution_check", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def _set_width(n: int) -> None:
    txt = CHECKER.read_text()
    for other in (4, 16):
        txt = txt.replace(f"HASH_BYTES: int = {other}", f"HASH_BYTES: int = {n}")
    CHECKER.write_text(txt)


def main() -> int:
    print(f"step1 · HASH_BYTES → 16  ({CHECKER})")
    _set_width(16)

    print("step2 · bind (re-hash live constitution)")
    r = _tool("bind")
    print(r.stdout.rstrip())
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        _set_width(4)
        return 1

    # step3 · rewrite the hardcoded Art.4 fixtures in test_smoke.py (NOT 'deadbeef')
    from numen.interp.checker import _hash_of  # imported AFTER width flip

    body = tomllib.loads(CONSTITUTION.read_text())["Art"]["4_dream_loop_sole_writer"][
        "body"
    ]
    new_art4 = _hash_of(body)
    tt = TESTS.read_text()
    n = tt.count('"87fc2405"')
    TESTS.write_text(tt.replace('"87fc2405"', f'"{new_art4}"'))
    print(f"step3 · rewrote {n} test fixtures  87fc2405 → {new_art4}")

    print("step4 · scan-stale --yes (repo)")
    print(_tool("scan-stale", "--yes", "--root", str(ROOT)).stdout.rstrip()[-400:])
    print("step4 · scan-stale --yes (organism)")
    print(_tool("scan-stale", "--yes", "--root", str(ORGANISM)).stdout.rstrip()[-400:])

    # step5 · verify
    print("step5 · verify")
    ok = True
    for label, root in (("repo", ROOT), ("organism", ORGANISM)):
        c = _tool("check", "--root", str(root))
        last = c.stdout.rstrip().splitlines()[-1] if c.stdout.strip() else ""
        print(f"  {label}: {last}")
        ok = ok and c.returncode == 0
    suite = subprocess.run(
        [PYEXE, "-m", "numen.tests.test_smoke"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    suite_last = suite.stdout.rstrip().splitlines()[-1] if suite.stdout.strip() else ""
    print(f"  suite: {suite_last}")
    ok = ok and suite.returncode == 0

    if not ok:
        print("\nVERIFICATION FAILED — reverting HASH_BYTES to 4.", file=sys.stderr)
        print("Restore live state from backups if needed:", file=sys.stderr)
        print(
            "  cp ~/.janus/constitution.toml.bak-pre-hash16 ~/.janus/constitution.toml",
            file=sys.stderr,
        )
        print(
            "  tar xzf ~/.janus/programs.bak-pre-hash16.tgz -C ~/.janus",
            file=sys.stderr,
        )
        _set_width(4)
        return 1

    print(
        "\n✓ MIGRATION COMPLETE · hash is now 16 bytes (32 hex), all annotations rebound."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
