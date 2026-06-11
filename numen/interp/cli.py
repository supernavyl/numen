"""numen CLI — `numen run file.numen`.

The single user-facing command that ties lexer + parser + checker + runtime
together. Returns 0 on clean execution, 1 on coeffect-violation, 2 on parse
or check error.

Usage:
    numen run path/to/program.numen
    numen check path/to/program.numen
    numen lex path/to/program.numen
    numen parse path/to/program.numen
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .checker import check
from .diagnostics import render_error
from .fmt import format_source, fmt_file
from .lexer import lex, LexError
from .lsp import serve as lsp_serve
from .parser import parse, ParseError
from .paths import constitution_path
from .repl import repl as run_repl
from .runtime import run_program


def cmd_lex(args: argparse.Namespace) -> int:
    src = Path(args.file).read_text()
    try:
        tokens = lex(src, args.file)
    except LexError as e:
        sys.stderr.write(f"lex error: {e}\n")
        return 2
    for t in tokens:
        print(t)
    return 0


def cmd_parse(args: argparse.Namespace) -> int:
    src = Path(args.file).read_text()
    try:
        prog = parse(src, args.file)
    except (LexError, ParseError) as e:
        sys.stderr.write(render_error(str(e), source=src) + "\n")
        return 2
    print(f"{args.file}: {len(prog.decls)} top-level decls")
    for d in prog.decls:
        print(f"  {type(d).__name__}: {d}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    src = Path(args.file).read_text()
    try:
        prog = parse(src, args.file)
    except (LexError, ParseError) as e:
        sys.stderr.write(render_error(str(e), source=src) + "\n")
        return 2
    checked = check(prog, constitution_path=Path(args.constitution).expanduser())
    if checked.ok:
        print(f"{args.file}: ok ({len(checked.fn_table)} fn declarations)")
        return 0
    sys.stderr.write(f"{args.file}: {len(checked.errors)} error(s)\n")
    for e in checked.errors:
        sys.stderr.write(render_error(e, source=src) + "\n")
    return 1


def cmd_run(args: argparse.Namespace) -> int:
    src = Path(args.file).read_text()
    try:
        prog = parse(src, args.file)
    except (LexError, ParseError) as e:
        sys.stderr.write(render_error(str(e), source=src) + "\n")
        return 2
    checked = check(prog, constitution_path=Path(args.constitution).expanduser())
    if not checked.ok:
        sys.stderr.write(f"check failed with {len(checked.errors)} error(s):\n")
        for e in checked.errors:
            sys.stderr.write(render_error(e, source=src) + "\n")
        return 2
    # v2.0 · runtime stack scaling. The tree-walking interpreter adds ~15
    # Python frames per numen call, so deep self-host workloads (parsing
    # numen-in-numen) blow the default 8MB stack. Run on a thread with a
    # 64MB stack — empirically enough for any realistic numen recursion
    # depth at the v1.4 grammar scope. This is NOT a true trampoline but
    # is honest about its trade-off: simpler than rewriting the eval into
    # explicit work-queues, equivalent end-user behavior.
    import threading

    result = [0]
    exc: list[BaseException] = []

    def _worker() -> None:
        try:
            result[0] = run_program(checked)
        except BaseException as e:  # noqa: BLE001
            exc.append(e)

    sys.setrecursionlimit(200000)  # paired with the bigger thread stack
    t = threading.Thread(target=_worker, daemon=False)
    t.stack_size_arg = 64 * 1024 * 1024  # noqa: not actually used by Thread
    threading.stack_size(64 * 1024 * 1024)
    t.start()
    t.join()
    threading.stack_size(0)  # reset for the rest of the process
    if exc:
        raise exc[0]
    return result[0]


def cmd_fmt(args: argparse.Namespace) -> int:
    p = Path(args.file)
    if args.write:
        fmt_file(p, write=True)
        return 0
    out = fmt_file(p, write=False)
    if out is not None:
        sys.stdout.write(out)
    return 0


def cmd_repl(args: argparse.Namespace) -> int:
    return run_repl(constitution_path=Path(args.constitution).expanduser())


def cmd_lsp(args: argparse.Namespace) -> int:
    return lsp_serve(constitution_path=Path(args.constitution).expanduser())


def main() -> None:
    p = argparse.ArgumentParser(
        prog="numen", description="numen coeffect-typed language"
    )
    p.add_argument(
        "--constitution",
        default=str(constitution_path()),
        help="path to constitution.toml",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in [
        ("lex", cmd_lex),
        ("parse", cmd_parse),
        ("check", cmd_check),
        ("run", cmd_run),
    ]:
        sp = sub.add_parser(name)
        sp.add_argument("file")
        sp.set_defaults(func=fn)

    sp = sub.add_parser("fmt", help="format a numen source file")
    sp.add_argument("file")
    sp.add_argument("--write", "-w", action="store_true", help="rewrite file in place")
    sp.set_defaults(func=cmd_fmt)

    sp = sub.add_parser("repl", help="interactive REPL")
    sp.set_defaults(func=cmd_repl)

    sp = sub.add_parser("lsp", help="run LSP server on stdio (for editors)")
    sp.set_defaults(func=cmd_lsp)

    args = p.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
