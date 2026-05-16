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
from .lexer import lex, LexError
from .parser import parse, ParseError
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
        sys.stderr.write(f"parse error: {e}\n")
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
        sys.stderr.write(f"parse error: {e}\n")
        return 2
    checked = check(prog, constitution_path=Path(args.constitution).expanduser())
    if checked.ok:
        print(f"{args.file}: ok ({len(checked.fn_table)} fn declarations)")
        return 0
    sys.stderr.write(f"{args.file}: {len(checked.errors)} error(s)\n")
    for e in checked.errors:
        sys.stderr.write(f"  ✗ {e}\n")
    return 1


def cmd_run(args: argparse.Namespace) -> int:
    src = Path(args.file).read_text()
    try:
        prog = parse(src, args.file)
    except (LexError, ParseError) as e:
        sys.stderr.write(f"parse error: {e}\n")
        return 2
    checked = check(prog, constitution_path=Path(args.constitution).expanduser())
    if not checked.ok:
        sys.stderr.write(f"check failed with {len(checked.errors)} error(s):\n")
        for e in checked.errors:
            sys.stderr.write(f"  ✗ {e}\n")
        return 2
    return run_program(checked)


def main() -> None:
    p = argparse.ArgumentParser(
        prog="numen", description="numen coeffect-typed language"
    )
    p.add_argument(
        "--constitution",
        default=str(Path.home() / ".janus/constitution.toml"),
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
    args = p.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
