"""numen LSP · minimal MVP.

Implements just enough of the Language Server Protocol to give editor-side
parse + check diagnostics. Single-file analyzer · no project model · no
completions · no hovers. Future work: textDocument/hover with coeffect inlay,
textDocument/completion with primitive registry, codeAction for stale-hash
auto-update.

Wire-protocol: JSON-RPC over stdio, per LSP spec. Reads
`Content-Length: N\\r\\n\\r\\n<body>` framed messages from stdin, writes the
same shape to stdout.

Usage:
    numen lsp                    -- start the server on stdio

Editor config (Helix example):
    [language-server.numen]
    command = "python"
    args = ["-m", "numen.interp.cli", "lsp"]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from .checker import check
from .lexer import LexError
from .parser import ParseError, parse


_LOC_RE = re.compile(r"^[^:]+:(\d+)(?::(\d+))?:\s*(.*)$")


class _Server:
    def __init__(self, constitution_path: Path) -> None:
        self.constitution_path = constitution_path
        # uri → source text
        self.documents: dict[str, str] = {}

    # ─── transport ───

    def read_message(self) -> dict[str, Any] | None:
        """Read one Content-Length-framed JSON-RPC message from stdin."""
        headers: dict[str, str] = {}
        while True:
            raw = sys.stdin.buffer.readline()
            if not raw:
                return None
            line = raw.decode("utf-8", errors="replace").strip()
            if line == "":
                break
            if ":" in line:
                k, _, v = line.partition(":")
                headers[k.strip().lower()] = v.strip()
        length = int(headers.get("content-length", "0"))
        if length == 0:
            return None
        body = sys.stdin.buffer.read(length)
        try:
            return json.loads(body.decode("utf-8"))
        except json.JSONDecodeError:
            return None

    def write_message(self, msg: dict[str, Any]) -> None:
        payload = json.dumps(msg).encode("utf-8")
        sys.stdout.buffer.write(
            f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
        )
        sys.stdout.buffer.write(payload)
        sys.stdout.buffer.flush()

    # ─── method handlers ───

    def handle(self, msg: dict[str, Any]) -> None:
        method = msg.get("method")
        params = msg.get("params") or {}
        msg_id = msg.get("id")

        if method == "initialize":
            self.write_message(
                {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "capabilities": {
                            "textDocumentSync": 1,
                            "diagnosticProvider": {
                                "interFileDependencies": False,
                                "workspaceDiagnostics": False,
                            },
                            "completionProvider": {"triggerCharacters": [".", "("]},
                            "hoverProvider": True,
                        },
                        "serverInfo": {"name": "numen-lsp", "version": "1.5"},
                    },
                }
            )
            return
        if method == "textDocument/completion":
            self._respond_completion(msg_id, params)
            return
        if method == "textDocument/hover":
            self._respond_hover(msg_id, params)
            return
        if method == "initialized":
            return
        if method == "shutdown":
            self.write_message({"jsonrpc": "2.0", "id": msg_id, "result": None})
            return
        if method == "exit":
            sys.exit(0)
        if method == "textDocument/didOpen":
            doc = params.get("textDocument", {})
            uri = doc.get("uri", "")
            text = doc.get("text", "")
            self.documents[uri] = text
            self._publish_diagnostics(uri, text)
            return
        if method == "textDocument/didChange":
            uri = params.get("textDocument", {}).get("uri", "")
            changes = params.get("contentChanges", [])
            # Full-sync: last change replaces the doc
            if changes:
                text = changes[-1].get("text", "")
                self.documents[uri] = text
                self._publish_diagnostics(uri, text)
            return
        if method == "textDocument/didSave":
            uri = params.get("textDocument", {}).get("uri", "")
            text = params.get("text") or self.documents.get(uri, "")
            self._publish_diagnostics(uri, text)
            return
        if method == "textDocument/didClose":
            uri = params.get("textDocument", {}).get("uri", "")
            self.documents.pop(uri, None)
            return
        # Unknown method · respond with error if it was a request
        if msg_id is not None:
            self.write_message(
                {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"method not found: {method}"},
                }
            )

    # ─── diagnostics ───

    def _publish_diagnostics(self, uri: str, text: str) -> None:
        diagnostics = self._compute_diagnostics(uri, text)
        self.write_message(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/publishDiagnostics",
                "params": {"uri": uri, "diagnostics": diagnostics},
            }
        )

    def _compute_diagnostics(self, uri: str, text: str) -> list[dict[str, Any]]:
        # 1. Try parse
        try:
            prog = parse(text, uri)
        except (LexError, ParseError) as e:
            return [self._parse_diag(str(e))]
        # 2. Try check
        checked = check(prog, constitution_path=self.constitution_path)
        if checked.ok:
            return []
        return [self._check_diag(err) for err in checked.errors]

    def _parse_diag(self, msg: str) -> dict[str, Any]:
        line, col, rest = self._extract_loc(msg)
        return {
            "range": {
                "start": {"line": max(line - 1, 0), "character": max(col - 1, 0)},
                "end": {"line": max(line - 1, 0), "character": max(col - 1, 0) + 1},
            },
            "severity": 1,  # Error
            "source": "numen",
            "message": rest,
        }

    def _check_diag(self, msg: str) -> dict[str, Any]:
        line, col, rest = self._extract_loc(msg)
        return {
            "range": {
                "start": {"line": max(line - 1, 0), "character": 0},
                "end": {"line": max(line - 1, 0), "character": 100},
            },
            "severity": 1,
            "source": "numen",
            "message": rest,
        }

    # ─── completion + hover (v1.5) ───

    def _respond_completion(self, msg_id: Any, params: dict[str, Any]) -> None:
        """Return all known primitive names + built-in ctors as completion items."""
        from .prims import PRIMITIVES

        items: list[dict[str, Any]] = []
        for name, prim in sorted(PRIMITIVES.items()):
            caps = ", ".join(sorted(prim.triple.caps.caps)) or "(pure)"
            budget = (
                ", ".join(f"{k}<={v}" for k, v in prim.triple.budget.meters.items())
                or "(no budget)"
            )
            items.append(
                {
                    "label": name,
                    "kind": 3,  # Function
                    "detail": f"primitive · caps=[{caps}] budget=[{budget}]",
                    "insertText": name,
                }
            )
        # Built-in constructors
        for ctor_name in [
            "Allowed",
            "Refused",
            "Some",
            "None",
            "Ok",
            "Err",
            "True",
            "False",
            "Datetime",
            "Date",
            "Duration",
        ]:
            items.append(
                {
                    "label": ctor_name,
                    "kind": 4,  # Constructor
                    "detail": "built-in constructor",
                    "insertText": ctor_name,
                }
            )
        # Keywords
        for kw in [
            "fn",
            "let",
            "const",
            "match",
            "run",
            "use",
            "module",
            "needs",
            "costs",
            "satisfies",
            "type",
            "cap",
            "budget",
        ]:
            items.append(
                {"label": kw, "kind": 14, "detail": "keyword", "insertText": kw}
            )
        self.write_message({"jsonrpc": "2.0", "id": msg_id, "result": items})

    def _respond_hover(self, msg_id: Any, params: dict[str, Any]) -> None:
        """Return primitive coeffect signature for the word at cursor."""
        from .prims import PRIMITIVES

        uri = params.get("textDocument", {}).get("uri", "")
        pos = params.get("position", {})
        line_no = pos.get("line", 0)
        char_no = pos.get("character", 0)
        text = self.documents.get(uri, "")
        word = self._word_at(text, line_no, char_no)
        if word and word in PRIMITIVES:
            prim = PRIMITIVES[word]
            caps = ", ".join(sorted(prim.triple.caps.caps)) or "(none)"
            budget = (
                ", ".join(f"{k} ≤ {v}" for k, v in prim.triple.budget.meters.items())
                or "(none)"
            )
            content = (
                f"**primitive `{word}`**\n\n- caps: `{caps}`\n- budget: `{budget}`\n"
            )
            self.write_message(
                {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {"contents": {"kind": "markdown", "value": content}},
                }
            )
            return
        # No hover content
        self.write_message({"jsonrpc": "2.0", "id": msg_id, "result": None})

    @staticmethod
    def _word_at(text: str, line_no: int, char_no: int) -> str | None:
        lines = text.split("\n")
        if line_no >= len(lines):
            return None
        line = lines[line_no]
        if char_no > len(line):
            return None
        # Walk left for word start
        start = char_no
        while start > 0 and (line[start - 1].isalnum() or line[start - 1] == "_"):
            start -= 1
        end = char_no
        while end < len(line) and (line[end].isalnum() or line[end] == "_"):
            end += 1
        return line[start:end] if start < end else None

    @staticmethod
    def _extract_loc(msg: str) -> tuple[int, int, str]:
        m = _LOC_RE.match(msg)
        if not m:
            return (1, 1, msg)
        line = int(m.group(1) or 1)
        col = int(m.group(2) or 1)
        return (line, col, m.group(3) or msg)


def serve(constitution_path: Path | None = None) -> int:
    constitution_path = constitution_path or (Path.home() / ".janus/constitution.toml")
    server = _Server(constitution_path)
    while True:
        msg = server.read_message()
        if msg is None:
            return 0
        try:
            server.handle(msg)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write(f"numen-lsp error: {type(e).__name__}: {e}\n")
            # Continue serving — single broken message shouldn't kill the LSP.


if __name__ == "__main__":
    sys.exit(serve())
