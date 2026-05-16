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


# ─── list literal (v1.1) ───


@dataclass(slots=True, frozen=True)
class ListLit:
    """`[a, b, c]` — heterogeneous list literal."""

    items: tuple["Expr", ...]


# ─── patterns (v0.4) ───


@dataclass(slots=True, frozen=True)
class PatWildcard:
    """`_` — matches anything, binds nothing."""

    pass


@dataclass(slots=True, frozen=True)
class PatLit:
    """Literal pattern · matches IntLit/StringLit by equality."""

    value: int | str


@dataclass(slots=True, frozen=True)
class PatVar:
    """Bare identifier — matches anything, binds to `name`."""

    name: str


@dataclass(slots=True, frozen=True)
class PatCtor:
    """Constructor pattern · matches `CtorName(sub1, sub2, ...)`.

    Examples:
      Refused(r)          → ctor="Refused", subs=(PatVar("r"),)
      Allowed(value)      → ctor="Allowed", subs=(PatVar("value"),)
      None                → ctor="None", subs=()
      Allowed(_)          → ctor="Allowed", subs=(PatWildcard(),)
    """

    ctor: str
    subs: tuple["Pattern", ...]


Pattern = Union[PatWildcard, PatLit, PatVar, PatCtor]


@dataclass(slots=True, frozen=True)
class MatchArm:
    pattern: Pattern
    guard: "Expr | None"  # reserved · v0.5 will use this
    body: "Expr"


@dataclass(slots=True, frozen=True)
class Match:
    """`match scrutinee { Pat1 => arm1, Pat2 => arm2, _ => default }`."""

    scrutinee: "Expr"
    arms: tuple[MatchArm, ...]


Expr = Union[IntLit, StringLit, Ident, Path, Call, BinOp, Block, Match, ListLit]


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


# ─── type declarations (v0.4) ───


@dataclass(slots=True, frozen=True)
class CtorDecl:
    """A constructor in a sum type · e.g. `Allowed(T)` or `None`."""

    name: str
    arity: int  # number of fields; 0 for nullary like `None`


@dataclass(slots=True, frozen=True)
class TypeDecl:
    """A sum type declaration: `type Maybe<T> = Allowed(T) | None`."""

    name: str
    type_params: tuple[str, ...]
    ctors: tuple[CtorDecl, ...]


@dataclass(slots=True, frozen=True)
class RunStmt:
    """`run EXPR;` — top-level entry point."""

    expr: Expr


Decl = Union[FnDecl, UseDecl, ModuleDecl, ConstDecl, TypeDecl, RunStmt]


@dataclass(slots=True)
class Program:
    """The top-level: a list of declarations + statements."""

    decls: list[Decl] = field(default_factory=list)
    filename: str = "<inline>"
