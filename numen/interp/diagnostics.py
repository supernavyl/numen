"""numen diagnostics — formatted parse/check error messages with source context.

Takes a raw error string (which contains `filename:line: message`) and the
source text, and produces a multi-line report with the offending line
quoted and a caret pointing at the column.

Usage in CLI:
    from numen.interp.diagnostics import render_error
    print(render_error(error_msg, source_text), file=sys.stderr)
"""

from __future__ import annotations

import re
from pathlib import Path


_LOC_RE = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+)(?::(?P<col>\d+))?:\s*(?P<rest>.*)$"
)


def render_error(msg: str, source: str | None = None, context_lines: int = 2) -> str:
    """Render an error message with surrounding source context + caret.

    If `source` is None, the function attempts to read the file referenced in
    the message. Falls back to the original message on any parse failure.
    """
    m = _LOC_RE.match(msg)
    if m is None:
        return msg

    fname = m.group("file")
    try:
        line_no = int(m.group("line"))
    except (TypeError, ValueError):
        return msg
    col_raw = m.group("col")
    col: int | None = None
    if col_raw is not None:
        try:
            col = int(col_raw)
        except ValueError:
            col = None
    rest = m.group("rest")

    if source is None:
        try:
            source = Path(fname).read_text(encoding="utf-8")
        except OSError:
            return msg

    lines = source.split("\n")
    if line_no < 1 or line_no > len(lines):
        return msg

    start = max(1, line_no - context_lines)
    end = min(len(lines), line_no + context_lines)

    out: list[str] = []
    out.append(f"\x1b[31merror\x1b[0m: {rest}")
    out.append(f"  --> {fname}:{line_no}" + (f":{col}" if col else ""))
    out.append("   |")
    for i in range(start, end + 1):
        marker = ">" if i == line_no else " "
        out.append(f"{marker}{i:3} | {lines[i - 1]}")
        if i == line_no and col is not None:
            # caret line
            caret = " " * (col - 1) + "^"
            out.append("    | " + caret)
    out.append("   |")
    return "\n".join(out)
