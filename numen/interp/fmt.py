"""numen fmt — minimal-safe formatter for .numen source.

v0.5: opted for a CONSERVATIVE formatter that only normalizes whitespace and
trailing-blank-line counts. The token-driven re-indenter from the first draft
was too aggressive and corrupted source structure (extra spaces around `->`,
duplicated comments, blank lines inside match blocks).

Conservative rules:
  - LF line endings (no CRLF)
  - Strip trailing whitespace on every line
  - Collapse runs of >=2 blank lines to exactly 1 blank line
  - Final newline at EOF
  - No tab → space conversion (the operator chooses)
  - No re-indentation (the parser is forgiving)

This is a *safety net*, not a beautifier. v0.5.1 will add AST-aware
beautification once we have full AST round-tripping (which needs comments
to be retained in the AST — a v0.5.1 ast-comments extension).

Usage:
    numen fmt FILE                    -- emit formatted to stdout
    numen fmt --write FILE            -- rewrite FILE in place
"""

from __future__ import annotations

from pathlib import Path


def format_source(src: str) -> str:
    """Conservative normalizer. Safe; idempotent; preserves all tokens."""
    # Normalize line endings
    text = src.replace("\r\n", "\n").replace("\r", "\n")
    # Strip trailing whitespace on each line
    lines = [ln.rstrip() for ln in text.split("\n")]
    # Collapse runs of blank lines to exactly one blank line
    cleaned: list[str] = []
    blanks = 0
    for ln in lines:
        if ln == "":
            blanks += 1
            if blanks <= 1:
                cleaned.append("")
        else:
            blanks = 0
            cleaned.append(ln)
    # Drop trailing blank lines, append single trailing newline
    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    return "\n".join(cleaned) + "\n"


def fmt_file(path: Path, write: bool = False) -> str | None:
    src = path.read_text(encoding="utf-8")
    out = format_source(src)
    if write:
        if out != src:
            path.write_text(out, encoding="utf-8")
        return None
    return out
