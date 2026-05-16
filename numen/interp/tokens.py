"""numen token types — used by lexer and parser.

The token vocabulary is intentionally small. numen is not a general-purpose
language; it expresses (capability, budget, fitness) coeffect-typed code only.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass


class TokKind(enum.Enum):
    # Literals
    IDENT = "IDENT"  # bare identifier (function names, type names, variable names)
    INT = "INT"  # integer literal
    STRING = "STRING"  # double-quoted string literal

    # Keywords
    FN = "fn"
    LET = "let"
    CONST = "const"
    MATCH = "match"
    RUN = "run"
    USE = "use"
    MODULE = "module"
    NEEDS = "needs"
    COSTS = "costs"
    SATISFIES = "satisfies"
    RETURNS = "->"  # arrow
    CAP = "cap"
    BUDGET = "budget"
    TYPE = "type"
    TRAIT = "trait"

    # Punctuation
    LPAREN = "("
    RPAREN = ")"
    LBRACE = "{"
    RBRACE = "}"
    LBRACK = "["
    RBRACK = "]"
    COMMA = ","
    SEMI = ";"
    COLON = ":"
    AT = "@"
    AMP = "&"
    PIPE = "|"
    EQ = "="
    LE = "<="
    LT = "<"
    GT = ">"
    DOT = "."
    DCOLON = "::"
    UNDERSCORE = "_"
    FAT_ARROW = "=>"
    PLUS = "+"
    SLASH = "/"
    STAR = "*"
    MINUS = "-"

    # End of file
    EOF = "EOF"


# Reserved keywords (map source text → TokKind for the lexer)
KEYWORDS: dict[str, TokKind] = {
    "fn": TokKind.FN,
    "let": TokKind.LET,
    "const": TokKind.CONST,
    "match": TokKind.MATCH,
    "run": TokKind.RUN,
    "use": TokKind.USE,
    "module": TokKind.MODULE,
    "needs": TokKind.NEEDS,
    "costs": TokKind.COSTS,
    "satisfies": TokKind.SATISFIES,
    "cap": TokKind.CAP,
    "budget": TokKind.BUDGET,
    "type": TokKind.TYPE,
    "trait": TokKind.TRAIT,
}


@dataclass(slots=True, frozen=True)
class Token:
    kind: TokKind
    text: str
    line: int
    col: int

    def __repr__(self) -> str:
        return f"Token({self.kind.name}, {self.text!r}, line={self.line})"
