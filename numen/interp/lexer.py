"""numen lexer — source text → token stream.

Hand-rolled single-pass scanner. No regex (predictable performance, easy to debug
when a numen file fails to lex).
"""

from __future__ import annotations

from .tokens import KEYWORDS, Token, TokKind


class LexError(Exception):
    pass


class Lexer:
    def __init__(self, source: str, filename: str = "<inline>") -> None:
        self.source = source
        self.filename = filename
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens: list[Token] = []

    def lex(self) -> list[Token]:
        while not self._at_end():
            self._skip_whitespace_and_comments()
            if self._at_end():
                break
            c = self._peek()
            if c == '"':
                self._string()
            elif c.isdigit():
                self._integer()
            elif c == "_" or c.isalpha():
                self._identifier_or_keyword()
            else:
                self._punctuation()
        self._emit(TokKind.EOF, "")
        return self.tokens

    # ─── primitives ───

    def _at_end(self) -> bool:
        return self.pos >= len(self.source)

    def _peek(self, offset: int = 0) -> str:
        p = self.pos + offset
        return self.source[p] if p < len(self.source) else ""

    def _advance(self) -> str:
        c = self.source[self.pos]
        self.pos += 1
        if c == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return c

    def _emit(self, kind: TokKind, text: str) -> None:
        self.tokens.append(Token(kind, text, self.line, self.col))

    def _error(self, msg: str) -> None:
        raise LexError(f"{self.filename}:{self.line}:{self.col}: {msg}")

    # ─── tokenizers ───

    def _skip_whitespace_and_comments(self) -> None:
        while not self._at_end():
            c = self._peek()
            if c in " \t\r\n":
                self._advance()
            elif c == "-" and self._peek(1) == "-":
                # Line comment to EOL
                while not self._at_end() and self._peek() != "\n":
                    self._advance()
            else:
                break

    def _string(self) -> None:
        start_line = self.line
        self._advance()  # consume opening "
        buf: list[str] = []
        while not self._at_end() and self._peek() != '"':
            c = self._advance()
            if c == "\\":
                if self._at_end():
                    self._error("unterminated string escape")
                esc = self._advance()
                buf.append(
                    {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(
                        esc, esc
                    )
                )
            else:
                buf.append(c)
        if self._at_end():
            self._error(f"unterminated string starting at line {start_line}")
        self._advance()  # consume closing "
        self._emit(TokKind.STRING, "".join(buf))

    def _integer(self) -> None:
        start = self.pos
        # Consume digits. An underscore is only part of the integer if a digit
        # follows it (e.g. 1_000_000). Otherwise it belongs to the next token
        # (e.g. `Art.4_name` — the `_` starts the identifier `_name`).
        while not self._at_end():
            c = self._peek()
            if c.isdigit():
                self._advance()
            elif c == "_" and self._peek(1).isdigit():
                self._advance()
            else:
                break
        text = self.source[start : self.pos].replace("_", "")
        self._emit(TokKind.INT, text)

    def _identifier_or_keyword(self) -> None:
        start = self.pos
        while not self._at_end():
            c = self._peek()
            if c.isalnum() or c == "_":
                self._advance()
            else:
                break
        text = self.source[start : self.pos]
        kind = KEYWORDS.get(text, TokKind.IDENT)
        self._emit(kind, text)

    def _punctuation(self) -> None:
        c = self._peek()
        two = self.source[self.pos : self.pos + 2]
        if two == "->":
            self._advance()
            self._advance()
            self._emit(TokKind.RETURNS, "->")
        elif two == "<=":
            self._advance()
            self._advance()
            self._emit(TokKind.LE, "<=")
        elif two == "::":
            self._advance()
            self._advance()
            self._emit(TokKind.DCOLON, "::")
        elif two == "=>":
            self._advance()
            self._advance()
            self._emit(TokKind.FAT_ARROW, "=>")
        elif c == "(":
            self._advance()
            self._emit(TokKind.LPAREN, "(")
        elif c == ")":
            self._advance()
            self._emit(TokKind.RPAREN, ")")
        elif c == "{":
            self._advance()
            self._emit(TokKind.LBRACE, "{")
        elif c == "}":
            self._advance()
            self._emit(TokKind.RBRACE, "}")
        elif c == "[":
            self._advance()
            self._emit(TokKind.LBRACK, "[")
        elif c == "]":
            self._advance()
            self._emit(TokKind.RBRACK, "]")
        elif c == ",":
            self._advance()
            self._emit(TokKind.COMMA, ",")
        elif c == ";":
            self._advance()
            self._emit(TokKind.SEMI, ";")
        elif c == ":":
            self._advance()
            self._emit(TokKind.COLON, ":")
        elif c == "@":
            self._advance()
            self._emit(TokKind.AT, "@")
        elif c == "&":
            self._advance()
            self._emit(TokKind.AMP, "&")
        elif c == "|":
            self._advance()
            self._emit(TokKind.PIPE, "|")
        elif c == "=":
            self._advance()
            self._emit(TokKind.EQ, "=")
        elif c == "<":
            self._advance()
            self._emit(TokKind.LT, "<")
        elif c == ">":
            self._advance()
            self._emit(TokKind.GT, ">")
        elif c == ".":
            self._advance()
            self._emit(TokKind.DOT, ".")
        elif c == "+":
            self._advance()
            self._emit(TokKind.PLUS, "+")
        elif c == "/":
            self._advance()
            self._emit(TokKind.SLASH, "/")
        elif c == "*":
            self._advance()
            self._emit(TokKind.STAR, "*")
        elif c == "-":
            # Note: `--` is comment, handled in _skip_whitespace_and_comments.
            # Single `-` here is the minus operator.
            self._advance()
            self._emit(TokKind.MINUS, "-")
        else:
            self._error(f"unexpected character {c!r}")


def lex(source: str, filename: str = "<inline>") -> list[Token]:
    """Convenience: lex source text to a token list."""
    return Lexer(source, filename).lex()
