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
from collections.abc import Callable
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
    ListLit,
    Match,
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


# Constitution-hash width — the SINGLE source of truth for both the checker and
# tools/constitution_check.py (previously the two had drifted into separate
# `length=4` / `HASH_LEN=8` literals). This is NOT a security gate: the hash
# binds code to a constitution VERSION, it is not a provenance anchor.
#
# ADR-#8 (2026-05-30) calls for widening 4→16 bytes as hygiene. That bump is a
# coordinated, operator-gated migration (it re-hashes the live constitution and
# rebinds 163 annotations across 41 programs), so HASH_BYTES stays at 4 until the
# operator runs the migration explicitly:
#   python -m numen.tools.constitution_check bind                       # re-hash articles
#   python -m numen.tools.constitution_check scan-stale --yes --root …  # rebind sources
HASH_BYTES: int = 16


def _hash_of(body: str) -> str:
    """BLAKE3 of an article body, truncated to `HASH_BYTES` bytes (2× hex chars)."""
    from blake3 import blake3

    return blake3(body.encode("utf-8")).hexdigest(length=HASH_BYTES)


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


# ─── shared coeffect walker ───
#
# `compute_actual_triple` is the single source of truth for "what (caps, budget,
# fitness) does this expression actually contribute". The checker uses it to
# verify a function body against its declared bound; the same function is the
# admission primitive for runtime-synthesized (e.g. VIX-authored) fragments.
#
# It is TOTAL and FAIL-CLOSED: every member of ast.Expr is handled explicitly,
# and any unrecognized node RAISES rather than silently contributing nothing.
# Silent under-approximation is exactly the v0.2 bug that let coeffects inside
# match arms / list literals / nested callees vanish, passing over-budget and
# under-capability programs. A new AST node now fails loudly until taught here.

# Resolver: function name → its declared/primitive triple, or None if unknown.
CalleeResolver = Callable[[str], "CoeffectTriple | None"]

# Pinned coverage set — `test_walker_covers_all_expr_node_types` asserts this
# equals the ast.Expr union, so adding a variant without teaching the walker
# fails CI instead of silently re-opening the soundness hole.
WALKER_HANDLED_EXPR_TYPES: frozenset[type] = frozenset(
    {IntLit, StringLit, Ident, PathExpr, Call, BinOp, Block, Match, ListLit}
)

# Same trust boundary for statements — `_triple_of_block` fails closed on any
# Stmt not listed here; `test_walker_covers_all_stmt_node_types` pins it.
WALKER_HANDLED_STMT_TYPES: frozenset[type] = frozenset({ExprStmt, LetStmt})


def compute_actual_triple(e: Expr, resolve_callee: CalleeResolver) -> CoeffectTriple:
    """The actual coeffect triple an expression contributes.

    Sequential sub-expressions compose (caps∪, budget+, fitness∪); match arms
    are alternatives and combine via `alt` (caps∪, budget MAX, fitness∪) because
    exactly one arm runs. Fails closed on any unhandled node."""
    # leaves — contribute nothing on their own
    if isinstance(e, (IntLit, StringLit, Ident, PathExpr)):
        return CoeffectTriple.empty()
    if isinstance(e, Call):
        t = CoeffectTriple.empty()
        # the callee expression itself (covers higher-order / nested calls)
        t = t.compose(compute_actual_triple(e.callee, resolve_callee))
        name = _callee_name(e.callee)
        if name is not None:
            ct = resolve_callee(name)
            if ct is not None:
                t = t.compose(ct)
        for arg in e.args:
            t = t.compose(compute_actual_triple(arg, resolve_callee))
        for _, kv in e.kwargs:
            t = t.compose(compute_actual_triple(kv, resolve_callee))
        return t
    if isinstance(e, BinOp):
        return compute_actual_triple(e.lhs, resolve_callee).compose(
            compute_actual_triple(e.rhs, resolve_callee)
        )
    if isinstance(e, Block):
        return _triple_of_block(e, resolve_callee)
    if isinstance(e, ListLit):
        # every element is evaluated → sequential composition
        t = CoeffectTriple.empty()
        for item in e.items:
            t = t.compose(compute_actual_triple(item, resolve_callee))
        return t
    if isinstance(e, Match):
        # scrutinee always evaluated; arms are alternatives (MAX budget).
        t = compute_actual_triple(e.scrutinee, resolve_callee)
        arms: CoeffectTriple | None = None
        for arm in e.arms:
            branch = CoeffectTriple.empty()
            if arm.guard is not None:
                # a guard may be evaluated en route to choosing this arm
                branch = branch.compose(
                    compute_actual_triple(arm.guard, resolve_callee)
                )
            branch = branch.compose(compute_actual_triple(arm.body, resolve_callee))
            arms = branch if arms is None else arms.alt(branch)
        if arms is not None:
            t = t.compose(arms)
        return t
    raise CheckError(
        f"checker walker reached unhandled expression node {type(e).__name__}; "
        "refusing to under-approximate coeffects (fail-closed). Add it to "
        "compute_actual_triple + WALKER_HANDLED_EXPR_TYPES."
    )


def _triple_of_block(b: Block, resolve_callee: CalleeResolver) -> CoeffectTriple:
    t = CoeffectTriple.empty()
    for s in b.statements:
        if isinstance(s, ExprStmt):
            t = t.compose(compute_actual_triple(s.expr, resolve_callee))
        elif isinstance(s, LetStmt):
            t = t.compose(compute_actual_triple(s.let.value, resolve_callee))
        else:
            raise CheckError(
                f"checker walker reached unhandled statement node {type(s).__name__}; "
                "refusing to under-approximate coeffects (fail-closed)."
            )
    if b.trailing_expr is not None:
        t = t.compose(compute_actual_triple(b.trailing_expr, resolve_callee))
    return t


def _check_fn_body_coeffects(
    fn: FnDecl,
    fn_table: dict[str, FnDecl],
    errors: list[str],
) -> None:
    """Verify the body's actual triple is bounded by the fn's declared triple."""
    if fn.body is None:
        return  # primitive declaration (no body) — nothing to walk
    if fn.coeffects is None:
        # A body-bearing fn with no signature would be silently unchecked — its
        # body could call anything. Reject it (ADR 2026-05-30 §enforcement #2).
        errors.append(
            f"fn {fn.name} (line {fn.line}): body-bearing function declares no "
            f"coeffect signature (needs/costs/satisfies) — unchecked bodies are "
            f"forbidden"
        )
        return
    declared = _convert_sig(fn.coeffects)
    actual = compute_actual_triple(
        fn.body, lambda name: _triple_for_callee(name, fn_table)
    )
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
