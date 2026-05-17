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


def test_run_match_lit() -> None:
    code, out, err = _run(EXAMPLES / "match_lit.numen")
    assert code == 0, f"match_lit exit {code}: stderr={err}"
    expected = ["zero", "one", "the answer", "many"]
    for word in expected:
        assert word in out, f"missing {word!r} in match_lit output: {out!r}"
    print("  ✓ test_run_match_lit")


def test_run_ctor_demo() -> None:
    code, out, err = _run(EXAMPLES / "ctor_demo.numen")
    assert code == 0, f"ctor_demo exit {code}: stderr={err}"
    expected = ["stop", "go", "wait", "99", "7", "got 123"]
    for word in expected:
        assert word in out, f"missing {word!r} in ctor_demo output: {out!r}"
    print("  ✓ test_run_ctor_demo")


def test_match_nonexhaustive_runtime_error() -> None:
    """Match without a covering arm panics at runtime."""
    src = """
fn pick(x: Nat) -> String
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  match x { 0 => "zero" }
}

run pick(5);
"""
    prog = parse(src, "<nonexhaustive>")
    checked = check(prog)
    assert checked.ok, f"check should pass (runtime is the gate): {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code != 0, "expected runtime failure on non-exhaustive match"
    assert "non-exhaustive" in err, f"err should mention non-exhaustive: {err!r}"
    print("  ✓ test_match_nonexhaustive_runtime_error")


def test_fmt_is_idempotent() -> None:
    """Formatting twice should produce the same output as formatting once."""
    from numen.interp.fmt import format_source

    src = (EXAMPLES / "ctor_demo.numen").read_text()
    once = format_source(src)
    twice = format_source(once)
    assert once == twice, "format_source not idempotent"
    print("  ✓ test_fmt_is_idempotent")


def test_fmt_preserves_runnability() -> None:
    """A formatted program must still compile and run."""
    from numen.interp.fmt import format_source

    src = (EXAMPLES / "match_lit.numen").read_text()
    formatted = format_source(src)
    prog = parse(formatted, "<formatted>")
    checked = check(prog)
    assert checked.ok, f"formatted source failed check: {checked.errors}"
    print("  ✓ test_fmt_preserves_runnability")


def test_diagnostics_render_error() -> None:
    """Diagnostics renderer produces the caret pointer for known shape."""
    from numen.interp.diagnostics import render_error

    src = "fn x(a: Nat) -> Nat\n{\n  bad +\n}\n"
    msg = "<test>:3: expected expression, got something"
    out = render_error(msg, source=src)
    assert "bad +" in out, f"source not echoed: {out!r}"
    assert "-->" in out, f"location header missing: {out!r}"
    print("  ✓ test_diagnostics_render_error")


def test_list_literal_and_primitives() -> None:
    """v1.1 · [a,b,c] literal + head/tail/at/list_length."""
    src = """
fn run_demo() -> Nat
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  let xs = [10, 20, 30, 40];
  print(list_length(xs));
  print(head(xs));
  print(at(xs, 2));
  print(at(tail(xs), 0));
  list_length(xs)
}

run run_demo();
"""
    prog = parse(src, "<list-prims>")
    checked = check(prog)
    assert checked.ok, f"check: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0, f"exit {code}: {err}"
    expected = ["4", "10", "30", "20"]
    for w in expected:
        assert w in out, f"missing {w!r} in: {out!r}"
    print("  ✓ test_list_literal_and_primitives")


def test_string_primitives_substr_char_at() -> None:
    """v1.1 · substr/char_at/find_char/is_digit produce correct results."""
    src = """
fn run_demo() -> String
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  print(substr("hello world", 6, 11));
  print(char_at("abc", 2));
  print(find_char("xyz", "z", 0));
  match is_digit("5") {
    True  => print("digit"),
    False => print("not")
  };
  "done"
}

run run_demo();
"""
    prog = parse(src, "<str-prims>")
    checked = check(prog)
    assert checked.ok, f"check: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0
    for w in ["world", "c", "2", "digit"]:
        assert w in out, f"missing {w!r}: {out!r}"
    print("  ✓ test_string_primitives_substr_char_at")


def test_self_host_lexer_proof() -> None:
    """v1.1 · self-host proof · numen recursively scans digit prefix."""
    src = """
fn scan_digits(s: String, i: Nat) -> Nat
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  match is_digit(char_at(s, i)) {
    True       => scan_digits(s, i + 1),
    False      => i,
    Refused(_) => i,
    _          => i
  }
}

fn run_demo() -> Nat
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  let n = scan_digits("12345abc", 0);
  print(n);
  n
}

run run_demo();
"""
    prog = parse(src, "<self-host>")
    checked = check(prog)
    assert checked.ok, f"check: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0
    assert "5" in out, f"scan should return 5: {out!r}"
    print("  ✓ test_self_host_lexer_proof")


def test_lsp_completion_lists_primitives() -> None:
    """v1.5 · LSP completion returns all primitives with detail."""
    import json as _json
    import subprocess as _subp

    def frame(m):
        b = _json.dumps(m).encode()
        return f"Content-Length: {len(b)}\r\n\r\n".encode() + b

    msgs = (
        frame({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        + frame({"jsonrpc": "2.0", "method": "initialized", "params": {}})
        + frame(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": "file:///tmp/t.numen",
                        "languageId": "numen",
                        "version": 1,
                        "text": "fn x() { llm_local }\n",
                    }
                },
            }
        )
        + frame(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "textDocument/completion",
                "params": {
                    "textDocument": {"uri": "file:///tmp/t.numen"},
                    "position": {"line": 0, "character": 18},
                },
            }
        )
        + frame({"jsonrpc": "2.0", "method": "exit", "params": {}})
    )

    p = _subp.run(
        ["/home/supernovyl/noesis/.venv/bin/python", "-m", "numen.interp.cli", "lsp"],
        input=msgs,
        capture_output=True,
        timeout=15,
    )
    out = p.stdout.decode()
    assert "llm_local" in out, f"llm_local not in completion: {out!r}"
    assert "autobiography_append" in out, f"organism prims missing: {out!r}"
    print("  ✓ test_lsp_completion_lists_primitives")


def test_lsp_hover_returns_coeffect_signature() -> None:
    """v1.5 · LSP hover on a primitive returns caps + budget markdown."""
    import json as _json
    import subprocess as _subp

    def frame(m):
        b = _json.dumps(m).encode()
        return f"Content-Length: {len(b)}\r\n\r\n".encode() + b

    msgs = (
        frame({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        + frame({"jsonrpc": "2.0", "method": "initialized", "params": {}})
        + frame(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": "file:///tmp/h.numen",
                        "languageId": "numen",
                        "version": 1,
                        "text": "fn x() { llm_local }\n",
                    }
                },
            }
        )
        + frame(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "textDocument/hover",
                "params": {
                    "textDocument": {"uri": "file:///tmp/h.numen"},
                    "position": {"line": 0, "character": 13},
                },
            }
        )
        + frame({"jsonrpc": "2.0", "method": "exit", "params": {}})
    )
    p = _subp.run(
        ["/home/supernovyl/noesis/.venv/bin/python", "-m", "numen.interp.cli", "lsp"],
        input=msgs,
        capture_output=True,
        timeout=15,
    )
    out = p.stdout.decode()
    assert "llm.local" in out, f"hover should mention llm.local cap: {out!r}"
    assert "gpu_seconds" in out, f"hover should mention budget: {out!r}"
    print("  ✓ test_lsp_hover_returns_coeffect_signature")


def test_lora_train_refuses_outside_window() -> None:
    """v1.5 · lora_train Refuses outside Sat 22:00–Sun 14:00 per ADR-006."""
    import datetime as _dt
    from numen.interp.prims import PRIMITIVES

    now = _dt.datetime.now()
    in_window = (now.weekday() == 5 and now.hour >= 22) or (
        now.weekday() == 6 and now.hour < 14
    )
    result = PRIMITIVES["lora_train"].impl("/tmp/fake", "model-x", 8)
    from numen.interp.prims import Refused

    if in_window:
        # In-window, the path /tmp/fake doesn't exist so the dataset check
        # fires before the deferred check would. Either is a valid Refused.
        assert isinstance(result, Refused)
        assert result.rule in ("lora.train.dataset", "lora.train.deferred"), (
            f"expected dataset or deferred rule: {result!r}"
        )
    else:
        assert isinstance(result, Refused)
        assert "window" in result.rule, f"expected window-rule refusal: {result!r}"
    print("  ✓ test_lora_train_refuses_outside_window")


def test_voice_dispatch_checks_clean() -> None:
    """v1.5 · voice_dispatch.numen static-checks correctly."""
    src = (EXAMPLES / "voice_dispatch.numen").read_text()
    prog = parse(src, "<voice>")
    checked = check(prog)
    assert checked.ok, f"voice_dispatch should check: {checked.errors}"
    print("  ✓ test_voice_dispatch_checks_clean")


# ────────── v1.9 ergonomic + sensor primitives ──────────


def test_lines_splits_and_count_correct() -> None:
    """v1.9 · lines + count_lines + count_substr round-trip."""
    from numen.interp.prims import _prim_lines, _prim_count_lines, _prim_count_substr

    assert _prim_lines("a\nb\nc") == ["a", "b", "c"]
    assert _prim_lines("a\nb\n") == ["a", "b"]  # trailing newline stripped
    assert _prim_lines("") == []
    assert _prim_count_lines("") == 0
    assert _prim_count_lines("one") == 1
    assert _prim_count_lines("a\nb\nc") == 3
    assert _prim_count_substr("abcabc", "b") == 2
    assert _prim_count_substr("aaaa", "aa") == 2  # non-overlapping
    print("  ✓ test_lines_splits_and_count_correct")


def test_recent_rows_reads_today_or_refuses() -> None:
    """v1.9 · recent_rows returns Refused for unknown workspaces, str for known."""
    from numen.interp.prims import _prim_recent_rows, Refused

    r = _prim_recent_rows("definitely-not-a-real-workspace-xyz", 5)
    assert isinstance(r, Refused), f"expected Refused: {r!r}"
    assert r.rule == "staging.recent_rows"
    # Negative n rejected
    r2 = _prim_recent_rows("anything", -1)
    assert isinstance(r2, Refused)
    print("  ✓ test_recent_rows_reads_today_or_refuses")


def test_format_date_accepts_date_and_datetime() -> None:
    """v1.9 · format_date works on Date AND Datetime ctors (via _extract_iso fix)."""
    from numen.interp.prims import _prim_format_date, Refused
    from numen.interp.runtime import Constructor

    today_ctor = Constructor(name="Date", fields=("2026-05-17",))
    out = _prim_format_date(today_ctor, "%Y-%m-%d")
    assert out == "2026-05-17", f"expected 2026-05-17, got {out!r}"

    dt_ctor = Constructor(name="Datetime", fields=("2026-05-17T04:51:34+0200",))
    out2 = _prim_format_date(dt_ctor, "%Y/%m/%d %H:%M")
    assert out2.startswith("2026/05/17 04:51"), f"got {out2!r}"

    # Unsupported format directive refused
    out3 = _prim_format_date(today_ctor, "%Z")
    assert isinstance(out3, Refused) and "unsupported" in out3.reason
    print("  ✓ test_format_date_accepts_date_and_datetime")


def test_per_sensor_prims_refuse_or_return_int() -> None:
    """v1.9 · battery_percent, disk_free_pct, notmuch_unread_count have proper types."""
    from numen.interp.prims import (
        _prim_battery_percent,
        _prim_disk_free_pct,
        _prim_notmuch_unread_count,
        _prim_pacman_recent,
        Refused,
    )

    # disk_free_pct on / must always be an int (0-100)
    df = _prim_disk_free_pct("/")
    assert isinstance(df, int) and 0 <= df <= 100, f"bad disk_free: {df!r}"

    # battery is Refused on desktop, int on laptop · either is acceptable
    b = _prim_battery_percent()
    assert isinstance(b, (int, Refused))

    # notmuch is Refused if not configured · int otherwise
    n = _prim_notmuch_unread_count()
    assert isinstance(n, (int, Refused))

    # pacman_recent returns a list (possibly empty) on Arch, Refused otherwise
    pkgs = _prim_pacman_recent(24)
    assert isinstance(pkgs, (list, Refused))
    print("  ✓ test_per_sensor_prims_refuse_or_return_int")


def test_organism_programs_typecheck() -> None:
    """v1.9 · the new ~/.janus/programs/ files all pass `numen check`."""
    from pathlib import Path as _P

    progs = _P.home() / ".janus" / "programs"
    if not progs.exists():
        print("  ⊘ test_organism_programs_typecheck (no ~/.janus/programs)")
        return
    new_files = [
        "31_pacman_sensor.numen",
        "32_battery_sensor.numen",
        "33_disk_sensor.numen",
        "34_notmuch_sensor.numen",
        "96_focus_score.numen",
        "97_refusal_audit.numen",
        "98_pattern_finder.numen",
    ]
    for name in new_files:
        path = progs / name
        if not path.exists():
            continue
        src = path.read_text()
        prog = parse(src, str(path))
        checked = check(prog)
        assert checked.ok, f"{name} failed check: {checked.errors}"
    print(f"  ✓ test_organism_programs_typecheck ({len(new_files)} files)")


def test_self_host_lex_in_numen() -> None:
    """v1.3 · numen-written lexer tokenizes a small numen program.

    Tokenizes `fn add x y { x + y } run add 1 2` → 13 tokens.
    Closes (partially) the v0.7 INSANE PLAN gate."""
    code, out, err = _run(EXAMPLES / "self_host_lex.numen")
    assert code == 0, f"exit {code}: stderr={err}"
    assert "tokens recognized: 13" in out, f"expected 13-token count: {out!r}"
    print("  ✓ test_self_host_lex_in_numen")


def test_sensor_primitives_smoke() -> None:
    """v1.2 · clipboard_now/hypr_active_window/fs_watch_snapshot don't crash."""
    from numen.interp.prims import PRIMITIVES

    clip = PRIMITIVES["clipboard_now"].impl()
    assert clip is not None, "clipboard_now returned None"
    win = PRIMITIVES["hypr_active_window"].impl()
    assert win is not None, "hypr_active_window returned None"
    snap = PRIMITIVES["fs_watch_snapshot"].impl("/tmp")
    assert isinstance(snap, list), f"fs_watch_snapshot returned non-list: {snap!r}"
    print("  ✓ test_sensor_primitives_smoke")


def test_sensor_demo_runs() -> None:
    """v1.2 · sensor_demo.numen runs end-to-end · reports window class + clip + /tmp count."""
    code, out, err = _run(EXAMPLES / "sensor_demo.numen")
    assert code == 0, f"exit {code}: stderr={err}"
    assert "operator is in" in out, f"window description missing: {out!r}"
    assert "/tmp file count:" in out, f"fs_watch_snapshot output missing: {out!r}"
    print("  ✓ test_sensor_demo_runs")


def test_lsp_publishes_diagnostics() -> None:
    """v1.1 · LSP server returns publishDiagnostics for a broken document."""
    import json as _json
    import subprocess as _subp

    def frame(msg):
        body = _json.dumps(msg).encode()
        return f"Content-Length: {len(body)}\r\n\r\n".encode() + body

    init = frame({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    initd = frame({"jsonrpc": "2.0", "method": "initialized", "params": {}})
    opened = frame(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///tmp/lsp-smoke.numen",
                    "languageId": "numen",
                    "version": 1,
                    "text": "fn x(a: Nat) -> Nat { let y = a +  ; y }\nrun x(0);\n",
                }
            },
        }
    )
    exitm = frame({"jsonrpc": "2.0", "method": "exit", "params": {}})

    proc = _subp.run(
        ["/home/supernovyl/noesis/.venv/bin/python", "-m", "numen.interp.cli", "lsp"],
        input=init + initd + opened + exitm,
        capture_output=True,
        timeout=15,
    )
    out = proc.stdout.decode()
    assert "publishDiagnostics" in out, f"no publishDiagnostics in LSP output: {out!r}"
    assert "expected expression" in out, f"parse error not surfaced: {out!r}"
    print("  ✓ test_lsp_publishes_diagnostics")


def test_or_else_handles_refused() -> None:
    """v0.7 · or_else substitutes a default value when the first arg is Refused."""
    src = """
fn run_demo() -> String
  needs fs.read
  costs gpu_seconds <= 5
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  let r = fs_read("/tmp/numen-not-here-xyz-987");
  let v = or_else(r, "<default>");
  print(v);
  v
}

run run_demo();
"""
    prog = parse(src, "<or_else>")
    checked = check(prog)
    assert checked.ok, f"check failed: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0, f"exit {code}: stderr={err}"
    assert "<default>" in out, f"or_else fallback missing: {out!r}"
    print("  ✓ test_or_else_handles_refused")


def test_is_refused_and_reason_of() -> None:
    """v0.7 · introspection primitives report Refused state + reason text."""
    src = """
fn run_demo() -> String
  needs fs.read
  costs gpu_seconds <= 5
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  let r = fs_read("/tmp/numen-also-not-here-x99");
  match is_refused(r) {
    True  => print("yes, refused"),
    False => print("no, ok")
  };
  print(reason_of(r));
  "done"
}

run run_demo();
"""
    prog = parse(src, "<introspect>")
    checked = check(prog)
    assert checked.ok, f"check failed: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0, f"exit {code}: stderr={err}"
    # v1.1 · bool auto-promotes to Constructor("True"/"False")
    assert "yes, refused" in out, f"True branch missed: {out!r}"
    assert "file not found" in out, f"reason_of text missing: {out!r}"
    print("  ✓ test_is_refused_and_reason_of")


def test_refusal_chain_propagation_visible() -> None:
    """v0.7 · when a Refused bubbles up to the run-statement, stderr lists the
    propagation chain (sequence of primitives it passed through)."""
    src = """
fn helper(s: String) -> String
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  concat("after-helper: ", s)
}

fn run_demo() -> String
  needs fs.read
  costs gpu_seconds <= 5
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  let raw = fs_read("/tmp/numen-this-does-not-exist-q1q1");
  -- Pass it through helper · which calls concat (short-circuit)
  helper(raw)
}

run run_demo();
"""
    prog = parse(src, "<propagation>")
    checked = check(prog)
    assert checked.ok, f"check failed: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 1, f"expected refused exit 1, got {code}"
    assert "REFUSED" in err, f"REFUSED label missing from stderr: {err!r}"
    assert "propagated through" in err, f"propagation chain missing: {err!r}"
    print("  ✓ test_refusal_chain_propagation_visible")


def test_time_now_returns_datetime_ctor() -> None:
    """v0.6 · time_now() returns a Datetime constructor, pattern-matchable."""
    src = """
fn what_kind(t: String) -> String
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  match t {
    Datetime(_) => "dt",
    Date(_)     => "date",
    Duration(_) => "dur",
    _           => "other"
  }
}

fn run_demo() -> String
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  print(what_kind(time_now()));
  print(what_kind(today()));
  print(what_kind(weeks_ago(1)));
  "done"
}

run run_demo();
"""
    prog = parse(src, "<time-types>")
    checked = check(prog)
    assert checked.ok, f"check failed: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0, f"exit {code}: stderr={err}"
    assert "dt" in out and "date" in out and "dur" in out, f"missing tags in: {out!r}"
    print("  ✓ test_time_now_returns_datetime_ctor")


def test_time_arithmetic_before_after() -> None:
    """Datetime ± Duration yields a Datetime."""
    src = """
fn run_demo() -> String
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  let now = time_now();
  let past = before(now, weeks_ago(1));
  let future = after(now, weeks_ago(1));
  match past {
    Datetime(_) => print("past ok"),
    _ => print("past wrong")
  };
  match future {
    Datetime(_) => print("future ok"),
    _ => print("future wrong")
  };
  "done"
}

run run_demo();
"""
    prog = parse(src, "<time-arith>")
    checked = check(prog)
    assert checked.ok, f"check failed: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0, f"exit {code}: stderr={err}"
    assert "past ok" in out, f"past arithmetic wrong: {out!r}"
    assert "future ok" in out, f"future arithmetic wrong: {out!r}"
    print("  ✓ test_time_arithmetic_before_after")


def test_repl_session_persists_decls() -> None:
    """Feeding a fn then calling it from a later `run` should work."""
    from numen.interp.repl import Session

    s = Session(constitution_path=Path.home() / ".janus" / "constitution.toml")
    code = s.feed(
        """
        fn add5(x: Nat) -> Nat
          satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
        { x + 5 }
        """
    )
    assert code == 0, f"feed fn failed exit {code}"
    # Second feed: invoke the fn from the prior turn
    buf = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(err):
        code = s.feed("run print(add5(10));")
    assert code == 0, f"second feed failed exit {code}: stderr={err.getvalue()}"
    assert "15" in buf.getvalue(), f"expected 15 in output: {buf.getvalue()!r}"
    print("  ✓ test_repl_session_persists_decls")


def test_pattern_var_binding() -> None:
    """A bare lowercase identifier in a pattern binds the matched value."""
    src = """
fn double(x: Nat) -> Nat
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  match x { n => n + n }
}

fn run_demo() -> Nat
  satisfies Art.4_dream_loop_sole_writer @ "87fc2405"
{
  let r = double(21);
  print(r);
  r
}

run run_demo();
"""
    prog = parse(src, "<var-bind>")
    checked = check(prog)
    assert checked.ok, f"check failed: {checked.errors}"
    code, out, err = _run_checked(checked)
    assert code == 0, f"var-bind exit {code}: stderr={err}"
    assert "42" in out, f"42 missing from output: {out!r}"
    print("  ✓ test_pattern_var_binding")


def _run_checked(checked):
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
        code = run_program(checked)
    return (code, stdout_buf.getvalue(), stderr_buf.getvalue())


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
        test_run_match_lit,
        test_run_ctor_demo,
        test_match_nonexhaustive_runtime_error,
        test_pattern_var_binding,
        test_fmt_is_idempotent,
        test_fmt_preserves_runnability,
        test_diagnostics_render_error,
        test_repl_session_persists_decls,
        test_time_now_returns_datetime_ctor,
        test_time_arithmetic_before_after,
        test_or_else_handles_refused,
        test_is_refused_and_reason_of,
        test_refusal_chain_propagation_visible,
        test_list_literal_and_primitives,
        test_string_primitives_substr_char_at,
        test_self_host_lexer_proof,
        test_lsp_publishes_diagnostics,
        test_sensor_primitives_smoke,
        test_sensor_demo_runs,
        test_self_host_lex_in_numen,
        test_lsp_completion_lists_primitives,
        test_lsp_hover_returns_coeffect_signature,
        test_lora_train_refuses_outside_window,
        test_voice_dispatch_checks_clean,
        test_lines_splits_and_count_correct,
        test_recent_rows_reads_today_or_refuses,
        test_format_date_accepts_date_and_datetime,
        test_per_sensor_prims_refuse_or_return_int,
        test_organism_programs_typecheck,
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
