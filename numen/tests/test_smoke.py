"""numen v0.2 smoke tests · self-contained, no external deps beyond stdlib + blake3 + tomli_w.

Run with:
    cd ~/projects/numen
    ~/noesis/.venv/bin/python -m numen.tests.test_smoke
"""

from __future__ import annotations

import io
import subprocess
import sys
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

NUMEN_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(NUMEN_ROOT))

from numen.interp.checker import check
from numen.interp.lexer import lex
from numen.interp.parser import parse
from numen.interp.runtime import run_program

PROJECT = NUMEN_ROOT
EXAMPLES = PROJECT / "numen" / "examples"


def _run(src_path: Path) -> tuple[int, str, str]:
    """Run a .numen file end-to-end, capturing stdout + stderr + exit code."""
    src = src_path.read_text()
    prog = parse(src, str(src_path))
    checked = check(prog)
    if not checked.ok:
        return (2, "", "\n".join(checked.errors))
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
        code = run_program(checked)
    return (code, stdout_buf.getvalue(), stderr_buf.getvalue())


# ─── tests ───


def test_lex_hello() -> None:
    src = (EXAMPLES / "hello.numen").read_text()
    toks = lex(src, "hello.numen")
    assert len(toks) > 5, "expected many tokens"
    kinds = [t.kind.name for t in toks]
    assert "FN" in kinds and "RUN" in kinds, f"got {kinds[:10]}"
    print("  ✓ test_lex_hello")


def test_parse_hello() -> None:
    src = (EXAMPLES / "hello.numen").read_text()
    prog = parse(src, "hello.numen")
    fn_decls = [d for d in prog.decls if type(d).__name__ == "FnDecl"]
    run_stmts = [d for d in prog.decls if type(d).__name__ == "RunStmt"]
    assert len(fn_decls) == 1, f"expected 1 fn, got {len(fn_decls)}"
    assert len(run_stmts) == 1, f"expected 1 run, got {len(run_stmts)}"
    print("  ✓ test_parse_hello")


def test_check_hello_ok() -> None:
    src = (EXAMPLES / "hello.numen").read_text()
    prog = parse(src, "hello.numen")
    checked = check(prog)
    assert checked.ok, f"check failed: {checked.errors}"
    print("  ✓ test_check_hello_ok")


def test_run_hello() -> None:
    code, out, err = _run(EXAMPLES / "hello.numen")
    assert code == 0, f"hello.numen exit {code}: stderr={err}"
    assert "hi" in out, f"expected 'hi' in stdout, got {out!r}"
    print("  ✓ test_run_hello")


def test_run_dream_demo() -> None:
    code, out, err = _run(EXAMPLES / "dream_demo.numen")
    assert code == 0, f"dream_demo exit {code}: stderr={err}"
    assert "DREAM CYCLE DONE" in out, f"missing marker in stdout: {out!r}"
    print("  ✓ test_run_dream_demo")


def test_check_rejects_stale_hash() -> None:
    """A function declaring a non-current article hash must fail the check."""
    src = """
fn boom() -> Nat
  satisfies Art.4_dream_loop_sole_writer @ "deadbeef"
{ 0 }

run boom();
"""
    prog = parse(src, "<stale-test>")
    checked = check(prog)
    assert not checked.ok, "expected stale-hash to fail check"
    assert any("STALE" in e for e in checked.errors), f"errors: {checked.errors}"
    print("  ✓ test_check_rejects_stale_hash")


def test_check_rejects_insufficient_caller_cap() -> None:
    code, out, err = _run(EXAMPLES / "refusal_demo.numen")
    assert code == 2, f"expected exit 2 (check fail), got {code}: stderr={err}"
    assert "missing capabilities" in err, f"err didn't mention missing caps: {err!r}"
    assert "llm.cloud" in err, f"err didn't mention llm.cloud: {err!r}"
    print("  ✓ test_check_rejects_insufficient_caller_cap")


def test_check_rejects_exceeded_budget() -> None:
    """Caller declares budget ≤ 5 but invokes callees that sum to 15."""
    src = """
fn small_a() -> Nat
  costs gpu_seconds <= 8
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{ 1 }

fn small_b() -> Nat
  costs gpu_seconds <= 7
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{ 2 }

fn over_budget() -> Nat
  costs gpu_seconds <= 5
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  small_a();
  small_b();
  3
}

run over_budget();
"""
    prog = parse(src, "<over-budget>")
    checked = check(prog)
    assert not checked.ok, "expected over-budget to fail check"
    assert any("budget" in e.lower() for e in checked.errors), (
        f"errors: {checked.errors}"
    )
    print("  ✓ test_check_rejects_exceeded_budget")


def test_capability_lattice_subsumption() -> None:
    """Caller has `fs` (parent), callee needs `fs.write` (child). Should pass:
    fs subsumes both fs.read and fs.write via the lattice."""
    src = """
fn writer() -> Nat
  needs fs.write
  costs gpu_seconds <= 5
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{ 1 }

fn caller() -> Nat
  needs fs
  costs gpu_seconds <= 10
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  writer()
}

run caller();
"""
    prog = parse(src, "<lattice>")
    checked = check(prog)
    assert checked.ok, f"lattice subsumption failed: {checked.errors}"
    print("  ✓ test_capability_lattice_subsumption")


def main() -> int:
    tests = [
        test_lex_hello,
        test_parse_hello,
        test_check_hello_ok,
        test_run_hello,
        test_run_dream_demo,
        test_check_rejects_stale_hash,
        test_check_rejects_insufficient_caller_cap,
        test_check_rejects_exceeded_budget,
        test_capability_lattice_subsumption,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except AssertionError as e:
            print(f"  ✗ {t.__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed} ok / {failed} fail")
    return 1 if failed > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
