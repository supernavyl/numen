"""numen type/coeffect checker.

Walks the parsed AST and produces a `CheckedProgram` (which is just the AST plus
a function table + a constitution-validation report). Three responsibilities:

1. **Constitution hash binding.** Every `satisfies Art.X @ "hash"` annotation is
   compared against the live constitution. Mismatch → fatal compile error.
2. **Coeffect subsumption.** Each function body's call sites must NOT exceed the
   enclosing function's declared `(caps, budget, fitness)` upper bound, after
   summing the callees' triples.
3. **Capability lattice resolution.** Cap references like `fs.write` are looked
   up in the capability table (per coeffects.py).

This is a v0.2 implementation — handles the killer use case shape but is not
fully sound. Sound static cost inference for opaque LLM calls is impossible
(ORACLE finding #9); we therefore treat each callee budget as a literal upper
bound declared by the callee's signature.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .ast import (
    BinOp,
    Block,
    Call,
    CapExpr,
    CapRef,
    CoeffectSig,
    ConstDecl,
    Decl,
    Expr,
    ExprStmt,
    FitnessArticle,
    FitnessExpr,
    FnDecl,
    Ident,
    IntLit,
    LetStmt,
    Path as PathExpr,
    Program,
    RunStmt,
    Stmt,
    StringLit,
    BudgetExpr,
    BudgetGrade,
)
from .coeffects import Budget, CapSet, CoeffectTriple, Fitness


class CheckError(Exception):
    pass


# ─── constitution loader (mirrors tools/constitution_check.py logic) ───


def _hash_of(body: str) -> str:
    """BLAKE3 truncated to 8 hex chars (length=4 bytes → 8 hex)."""
    from blake3 import blake3

    return blake3(body.encode("utf-8")).hexdigest(length=4)


def load_constitution_hashes(path: Path) -> dict[str, str]:
    """Return {article_id: live_hash} for every article in the constitution."""
    if not path.exists():
        raise CheckError(f"constitution not found at {path}")
    with path.open("rb") as f:
        data = tomllib.load(f)
    out: dict[str, str] = {}
    art_table = data.get("Art", {})
    if isinstance(art_table, dict):
        for sub, val in art_table.items():
            if isinstance(val, dict) and "body" in val:
                out[f"Art.{sub}"] = _hash_of(val["body"])
    for key, val in data.items():
        if (
            isinstance(key, str)
            and key.startswith("Art.")
            and isinstance(val, dict)
            and "body" in val
        ):
            out[key] = _hash_of(val["body"])
    return out


# ─── primitive coeffect table (sourced from prims.py) ───
#
# The checker reads the same primitive registry the runtime uses.

from .prims import PRIMITIVES as _PRIMITIVES

PRIMITIVE_TRIPLES: dict[str, CoeffectTriple] = {
    name: prim.triple for name, prim in _PRIMITIVES.items()
}


# ─── checker ───


@dataclass(slots=True)
class CheckedProgram:
    program: Program
    fn_table: dict[str, FnDecl]
    constitution_hashes: dict[str, str]
    errors: list[str] = field(default_factory=list)
    ctor_arities: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _convert_cap_expr(ce: CapExpr) -> CapSet:
    return CapSet.of(*[str(c) for c in ce.caps])


def _evaluate_static_bound(e: Expr) -> int | None:
    """Tiny constant evaluator for budget upper bounds at signature level.

    Supports IntLit, simple Add of IntLits, calls (treated as worst-case = 0 since
    we cannot statically resolve LLM token costs — ORACLE finding #9). Returns
    None if the bound cannot be reduced to a literal.
    """
    if isinstance(e, IntLit):
        return e.value
    if isinstance(e, BinOp) and e.op == "+":
        lhs = _evaluate_static_bound(e.lhs)
        rhs = _evaluate_static_bound(e.rhs)
        if lhs is not None and rhs is not None:
            return lhs + rhs
    return None


def _convert_budget_expr(be: BudgetExpr) -> Budget:
    """Convert a budget expression into a Budget. Non-static bounds get treated
    as 'unknown' and currently encoded as 0 (we record the meter name with bound 0)."""
    meters: dict[str, int] = {}
    for grade in be.grades:
        bound = _evaluate_static_bound(grade.upper_bound)
        meters[grade.meter] = bound if bound is not None else 0
    return Budget(meters)


def _convert_fitness_expr(fe: FitnessExpr) -> Fitness:
    return Fitness.of(*[(a.article_id, a.declared_hash) for a in fe.articles])


def _convert_sig(sig: CoeffectSig | None) -> CoeffectTriple:
    if sig is None:
        return CoeffectTriple.empty()
    return CoeffectTriple(
        caps=_convert_cap_expr(sig.caps),
        budget=_convert_budget_expr(sig.budget),
        fitness=_convert_fitness_expr(sig.fitness),
    )


def _validate_constitution(
    program: Program,
    live_hashes: dict[str, str],
    errors: list[str],
) -> None:
    """For every FitnessArticle in every function, check the hash is current."""

    def walk_sig(sig: CoeffectSig | None, where: str) -> None:
        if sig is None:
            return
        for art in sig.fitness.articles:
            live = live_hashes.get(art.article_id)
            if live is None:
                errors.append(f"{where}: unknown constitution article {art.article_id}")
            elif live != art.declared_hash.lower():
                errors.append(
                    f"{where}: constitution hash STALE for {art.article_id} "
                    f"(declared {art.declared_hash}, live {live}) — "
                    f"run `numen-constitution-check scan-stale` to amend"
                )

    for d in program.decls:
        if isinstance(d, FnDecl):
            walk_sig(d.coeffects, f"fn {d.name} (line {d.line})")


def _check_fn_body_coeffects(
    fn: FnDecl,
    fn_table: dict[str, FnDecl],
    errors: list[str],
) -> None:
    """Sum the triples of every call inside the body. Verify ≤ fn's declared triple."""
    if fn.body is None or fn.coeffects is None:
        return
    declared = _convert_sig(fn.coeffects)
    actual = CoeffectTriple.empty()

    def visit_expr(e: Expr) -> None:
        nonlocal actual
        if isinstance(e, Call):
            # Determine callee name
            callee_name = _callee_name(e.callee)
            if callee_name is None:
                # Non-static callee — skip
                pass
            else:
                callee_triple = _triple_for_callee(callee_name, fn_table)
                if callee_triple is not None:
                    actual = actual.compose(callee_triple)
            for arg in e.args:
                visit_expr(arg)
            for _, kv in e.kwargs:
                visit_expr(kv)
        elif isinstance(e, BinOp):
            visit_expr(e.lhs)
            visit_expr(e.rhs)
        elif isinstance(e, Block):
            visit_block(e)

    def visit_block(b: Block) -> None:
        for s in b.statements:
            if isinstance(s, ExprStmt):
                visit_expr(s.expr)
            elif isinstance(s, LetStmt):
                visit_expr(s.let.value)
        if b.trailing_expr is not None:
            visit_expr(b.trailing_expr)

    visit_block(fn.body)
    ok, viols = declared.subsumes(actual)
    if not ok:
        for v in viols:
            errors.append(f"fn {fn.name} (line {fn.line}): {v}")


def _callee_name(e: Expr) -> str | None:
    if isinstance(e, Ident):
        return e.name
    if isinstance(e, PathExpr):
        return e.parts[-1]  # last segment is the function name
    return None


def _triple_for_callee(name: str, fn_table: dict[str, FnDecl]) -> CoeffectTriple | None:
    if name in PRIMITIVE_TRIPLES:
        return PRIMITIVE_TRIPLES[name]
    if name in fn_table:
        return _convert_sig(fn_table[name].coeffects)
    # Unknown callees (e.g. imported `format_contrarius_prompt`) — treat as empty.
    # In a stricter mode we'd error here. v0.2 is permissive.
    return None


def check(
    program: Program,
    *,
    constitution_path: Path | None = None,
) -> CheckedProgram:
    """Full check pass. Returns a CheckedProgram with errors collected (not raised)."""
    constitution_path = constitution_path or (Path.home() / ".janus/constitution.toml")
    live_hashes: dict[str, str] = {}
    try:
        live_hashes = load_constitution_hashes(constitution_path)
    except CheckError as e:
        return CheckedProgram(
            program=program, fn_table={}, constitution_hashes={}, errors=[str(e)]
        )

    fn_table: dict[str, FnDecl] = {}
    ctor_arities: dict[str, int] = {}
    for d in program.decls:
        if isinstance(d, FnDecl):
            fn_table[d.name] = d
        else:
            # TypeDecl handling — register every constructor + its arity.
            # Imported here to avoid circular imports at module load.
            from .ast import TypeDecl as _TypeDecl

            if isinstance(d, _TypeDecl):
                for c in d.ctors:
                    ctor_arities[c.name] = c.arity

    errors: list[str] = []
    _validate_constitution(program, live_hashes, errors)
    for fn in fn_table.values():
        _check_fn_body_coeffects(fn, fn_table, errors)

    return CheckedProgram(
        program=program,
        fn_table=fn_table,
        constitution_hashes=live_hashes,
        errors=errors,
        ctor_arities=ctor_arities,
    )
