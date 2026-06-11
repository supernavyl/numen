"""numen REPL — interactive evaluator with persistent function/constant table.

Operator types numen expressions one line at a time. Each line is parsed +
checked against the live constitution + evaluated. Function and const
declarations persist across lines.

Multi-line input: lines ending with `{` or unclosed parens start a continuation;
the prompt switches to `… ` until the block closes.

Commands prefixed with `:` are REPL meta-commands:
  :quit / :q       exit
  :help / :h       command list
  :decls           list current functions + consts
  :consts          list current consts
  :clear           reset declaration table (constitution stays live)
  :hashes          show live constitution article hashes
  :run FILE        load + evaluate a `.numen` file in-session
"""

from __future__ import annotations

import io
import sys
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from .ast import ConstDecl, FnDecl, Program, RunStmt, TypeDecl
from .checker import CheckedProgram, check, load_constitution_hashes
from .lexer import LexError, lex
from .parser import ParseError, parse
from .paths import constitution_path as default_constitution_path
from .runtime import Interpreter, Refused


PROMPT = "numen> "
CONT_PROMPT = "    … "


class Session:
    """Persistent interpreter state across REPL turns."""

    def __init__(self, constitution_path: Path) -> None:
        self.constitution_path = constitution_path
        self.program = Program(decls=[], filename="<repl>")
        self.ctor_arities: dict[str, int] = {}
        try:
            self.live_hashes = load_constitution_hashes(constitution_path)
        except Exception as e:  # noqa: BLE001
            print(f"⚠ could not load constitution at {constitution_path}: {e}")
            self.live_hashes = {}

    def feed(self, src: str) -> int:
        """Parse `src`, run any new run-statements, persist decls. Returns exit code."""
        try:
            new_prog = parse(src, "<repl>")
        except (LexError, ParseError) as e:
            sys.stderr.write(f"parse: {e}\n")
            return 2

        # Split decls into persistent (fn, type, const, use, module) and transient (run)
        run_stmts: list[RunStmt] = []
        for d in new_prog.decls:
            if isinstance(d, RunStmt):
                run_stmts.append(d)
            else:
                self.program.decls.append(d)

        # Re-check the whole accumulated program (live constitution + cross-decl coeffects)
        checked = check(self.program, constitution_path=self.constitution_path)
        if not checked.ok:
            sys.stderr.write(f"check: {len(checked.errors)} error(s)\n")
            for e in checked.errors:
                sys.stderr.write(f"  ✗ {e}\n")
            return 1

        # Execute the new run statements
        exit_code = 0
        for r in run_stmts:
            transient = Program(decls=list(self.program.decls) + [r], filename="<repl>")
            tchecked = check(transient, constitution_path=self.constitution_path)
            if not tchecked.ok:
                sys.stderr.write(f"check (run): {len(tchecked.errors)} error(s)\n")
                for e in tchecked.errors:
                    sys.stderr.write(f"  ✗ {e}\n")
                continue
            interp = Interpreter(tchecked)
            try:
                code = interp.run()
                if code != 0:
                    exit_code = code
            except Exception as e:  # noqa: BLE001
                sys.stderr.write(f"runtime: {type(e).__name__}: {e}\n")
                exit_code = 2
        return exit_code

    # ─── meta commands ───

    def cmd_decls(self) -> None:
        if not self.program.decls:
            print("(no declarations yet)")
            return
        for d in self.program.decls:
            kind = type(d).__name__
            name = getattr(d, "name", None) or getattr(d, "path", None) or "?"
            print(f"  {kind:14} {name}")

    def cmd_hashes(self) -> None:
        if not self.live_hashes:
            print("(no live constitution loaded)")
            return
        for k, v in sorted(self.live_hashes.items()):
            print(f"  {k:50} @ {v}")

    def cmd_clear(self) -> None:
        self.program = Program(decls=[], filename="<repl>")
        print("declarations cleared.")

    def cmd_run_file(self, path: Path) -> None:
        try:
            src = path.read_text(encoding="utf-8")
        except OSError as e:
            sys.stderr.write(f"cannot read {path}: {e}\n")
            return
        self.feed(src)


def _is_input_complete(buf: str) -> bool:
    """Heuristic: input is complete when braces and parens are balanced AND the
    last non-whitespace char is one of `;`, `}`, or `)`. Allows the REPL to
    handle multi-line fn/match/block input without requiring an explicit
    continuation marker."""
    opens = buf.count("(") + buf.count("{") + buf.count("[")
    closes = buf.count(")") + buf.count("}") + buf.count("]")
    if opens != closes:
        return False
    stripped = buf.rstrip()
    if not stripped:
        return True
    return stripped[-1] in ";})"


def repl(constitution_path: Path | None = None) -> int:
    constitution_path = constitution_path or default_constitution_path()
    session = Session(constitution_path)
    print("numen REPL · v0.5")
    print(f"constitution: {constitution_path}")
    print("`:help` for commands · `:quit` to exit · multi-line input auto-detected")
    print()

    buf = ""
    while True:
        try:
            prompt = PROMPT if not buf else CONT_PROMPT
            line = input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        # Meta-commands only work when buffer is empty (not in middle of multi-line)
        if not buf and line.strip().startswith(":"):
            parts = line.strip().split(maxsplit=1)
            cmd = parts[0]
            arg = parts[1] if len(parts) > 1 else ""
            if cmd in (":quit", ":q"):
                return 0
            if cmd in (":help", ":h"):
                print("  :quit / :q       exit")
                print("  :decls           list current functions + consts")
                print("  :hashes          show live constitution article hashes")
                print("  :clear           reset declaration table")
                print("  :run FILE        load + evaluate a .numen file")
                continue
            if cmd == ":decls":
                session.cmd_decls()
                continue
            if cmd == ":hashes":
                session.cmd_hashes()
                continue
            if cmd == ":clear":
                session.cmd_clear()
                continue
            if cmd == ":run":
                if not arg:
                    print("usage: :run FILE.numen")
                    continue
                session.cmd_run_file(Path(arg).expanduser())
                continue
            print(f"unknown command: {cmd!r} · try :help")
            continue

        buf += line + "\n"
        if not _is_input_complete(buf):
            continue
        if buf.strip():
            session.feed(buf)
        buf = ""


if __name__ == "__main__":
    sys.exit(repl())
