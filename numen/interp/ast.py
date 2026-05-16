"""numen AST — node types produced by the parser, consumed by checker + runtime.

Slim by design. numen is not a general-purpose language — these nodes cover
the constructs needed to write coeffect-typed dream-loop code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union


# ─── coeffect components ───


@dataclass(slots=True, frozen=True)
class CapRef:
    """A capability reference: fs.read · llm.local · kg.write."""

    parts: tuple[str, ...]  # ("fs", "read") for fs.read

    def __str__(self) -> str:
        return ".".join(self.parts)


@dataclass(slots=True, frozen=True)
class CapExpr:
    """Conjunction of capabilities: cap1 & cap2 & cap3."""

    caps: tuple[CapRef, ...]

    def __str__(self) -> str:
        return " & ".join(str(c) for c in self.caps) if self.caps else "{}"


@dataclass(slots=True, frozen=True)
class BudgetGrade:
    """A budget upper bound: name <= INT, or name <= name + INT, or name <= name(args)."""

    meter: str  # gpu_seconds, cloud_tokens, attention_grants
    upper_bound: "Expr"  # an Expr (int literal, identifier, call, or +)

    def __str__(self) -> str:
        return f"{self.meter} <= {self.upper_bound}"


@dataclass(slots=True, frozen=True)
class BudgetExpr:
    """Set of budget grades."""

    grades: tuple[BudgetGrade, ...]

    def __str__(self) -> str:
        return ", ".join(str(g) for g in self.grades) if self.grades else "{}"


@dataclass(slots=True, frozen=True)
class FitnessArticle:
    """A constitution-article fitness: Art.X @ "hash"."""

    article_id: str  # full id, e.g. "Art.4_dream_loop_sole_writer"
    declared_hash: str  # the @ "..." part

    def __str__(self) -> str:
        return f'{self.article_id} @ "{self.declared_hash}"'


@dataclass(slots=True, frozen=True)
class FitnessExpr:
    """Conjunction of fitness articles."""

    articles: tuple[FitnessArticle, ...]

    def __str__(self) -> str:
        return " & ".join(str(a) for a in self.articles) if self.articles else "{}"


@dataclass(slots=True, frozen=True)
class CoeffectSig:
    """The (needs, costs, satisfies) coeffect signature attached to fn declarations."""

    caps: CapExpr
    budget: BudgetExpr
    fitness: FitnessExpr


# ─── types ───


@dataclass(slots=True, frozen=True)
class TypeRef:
    """A type reference: String, Nat, Vec<EpisodicRow>, Allowed<Path>, Maybe<Path>."""

    name: str
    args: tuple["TypeRef", ...] = ()

    def __str__(self) -> str:
        if self.args:
            return f"{self.name}<{', '.join(str(a) for a in self.args)}>"
        return self.name


# ─── expressions ───


@dataclass(slots=True, frozen=True)
class IntLit:
    value: int


@dataclass(slots=True, frozen=True)
class StringLit:
    value: str


@dataclass(slots=True, frozen=True)
class Ident:
    name: str


@dataclass(slots=True, frozen=True)
class Path:
    """Dotted access: noesis.episodic_query, ctx.window."""

    parts: tuple[str, ...]


@dataclass(slots=True, frozen=True)
class Call:
    """Function/method call: fetch(window, max_rows: 500)."""

    callee: "Expr"
    args: tuple["Expr", ...]
    kwargs: tuple[tuple[str, "Expr"], ...]


@dataclass(slots=True, frozen=True)
class BinOp:
    op: str  # "+", "/", "<=" etc.
    lhs: "Expr"
    rhs: "Expr"


@dataclass(slots=True, frozen=True)
class Let:
    name: str
    type_ann: TypeRef | None
    value: "Expr"


@dataclass(slots=True, frozen=True)
class Block:
    statements: tuple["Stmt", ...]
    trailing_expr: "Expr | None"


Expr = Union[IntLit, StringLit, Ident, Path, Call, BinOp, Block]


# ─── statements ───


@dataclass(slots=True, frozen=True)
class ExprStmt:
    expr: Expr


@dataclass(slots=True, frozen=True)
class LetStmt:
    let: Let


Stmt = Union[ExprStmt, LetStmt]


# ─── top-level declarations ───


@dataclass(slots=True, frozen=True)
class Param:
    name: str
    type_ann: TypeRef


@dataclass(slots=True, frozen=True)
class FnDecl:
    """A function declaration · with optional coeffect signature + optional body."""

    name: str
    params: tuple[Param, ...]
    return_type: TypeRef | None
    coeffects: CoeffectSig | None
    body: Block | None  # None for primitives (`fn f(...) -> T needs ...;`)
    line: int = 0


@dataclass(slots=True, frozen=True)
class UseDecl:
    module: tuple[str, ...]  # ("janus", "dream")
    imports: tuple[str, ...]  # ("DreamPhase", "PhaseContext")


@dataclass(slots=True, frozen=True)
class ModuleDecl:
    path: tuple[str, ...]  # ("dream", "phase4_contrarius")


@dataclass(slots=True, frozen=True)
class ConstDecl:
    name: str
    type_ann: TypeRef
    value: Expr


@dataclass(slots=True, frozen=True)
class RunStmt:
    """`run EXPR;` — top-level entry point."""

    expr: Expr


Decl = Union[FnDecl, UseDecl, ModuleDecl, ConstDecl, RunStmt]


@dataclass(slots=True)
class Program:
    """The top-level: a list of declarations + statements."""

    decls: list[Decl] = field(default_factory=list)
    filename: str = "<inline>"
