"""numen runtime — evaluates checked AST under a capability + budget gate.

Even though the checker proves static coeffect bounds, the runtime ALSO enforces
them at the call site. This is because:
  - opaque-cost primitives (LLM calls) can blow their static estimate;
  - the constitution gate must observe real-world invocation events;
  - refusals are first-class values that the program can pattern-match.

The runtime is a small tree-walking interpreter. Performance is not the point —
correctness of the (capability, budget, fitness) gate is.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any, Callable

# v1.4: each numen function call adds ~15-20 Python frames (eval_expr → eval_block →
# eval_match → eval_expr → _eval_call → _invoke_user → _eval_block → ...). The
# default Python limit of 1000 only allows ~50 numen-level recursions, which is
# too tight for self-host workloads (lexers, parsers tokenizing real source).
# Bump to 20000 — enough for ~1000-deep numen recursion which covers any
# realistic self-host workload at the v1.4 grammar scope.
sys.setrecursionlimit(20000)

from .ast import (
    BinOp,
    Block,
    Call,
    ConstDecl,
    CtorDecl,
    Decl,
    Expr,
    ExprStmt,
    FnDecl,
    Ident,
    IntLit,
    Let,
    LetStmt,
    ListLit,
    Match,
    MatchArm,
    PatCtor,
    PatLit,
    PatVar,
    PatWildcard,
    Path as PathExpr,
    Pattern,
    Program,
    RunStmt,
    Stmt,
    StringLit,
    TypeDecl,
)
from .checker import (
    CheckedProgram,
    _convert_sig,
)
from .coeffects import CapSet, CoeffectTriple
from .prims import INTROSPECTIVE_PRIMITIVES, PRIMITIVES, Primitive, Refused


class RuntimeError_(Exception):
    pass


# ─── P1 #7 · session budget stock (pessimistic reserve/debit) ───
#
# numen's `budget` coeffect is a SYMBOLIC compile-time ceiling. The static
# checker proves the sum of declared callee ceilings is within a caller's
# declared bound, but nothing tracks live consumption (ORACLE finding #9: sound
# static cost inference over opaque LLM calls is impossible).
#
# BudgetStock is the honest, enforceable subset of "fail-closed metering" (ADR
# 2026-05-30): a per-session stock that a metered primitive call RESERVES (debits
# by its declared ceiling) BEFORE running. It bounds the NUMBER and DECLARED-SIZE
# of metered calls per session — it does NOT bound the realized cost of a single
# in-flight opaque call (uncancellable, input unbounded at the provider). The one
# real pre-call bound on input is `max_input_chars`. Cloud cost is contained at
# v0 by the local-only posture (`cloud_tokens` simply absent from the stock →
# fail-closed at zero). Refusals are first-class Refused VALUES, not exceptions.

MAX_INPUT_CHARS_DEFAULT: int = 50_000


@dataclass(slots=True)
class BudgetStock:
    """Live, mutable per-session budget. Fail-closed: a meter absent from
    `remaining` is treated as 0 (no budget), so an unfunded meter refuses."""

    remaining: dict[str, int]
    max_input_chars: int = MAX_INPUT_CHARS_DEFAULT

    def can_afford(self, meters: dict[str, int]) -> tuple[bool, list[str]]:
        """True iff every requested meter has ≥ its declared need in the stock."""
        violations = [
            f"{k}: need {need}, have {self.remaining.get(k, 0)}"
            for k, need in meters.items()
            if need > self.remaining.get(k, 0)
        ]
        return (len(violations) == 0, violations)

    def debit(self, meters: dict[str, int]) -> None:
        """Reserve the declared ceiling. Call only after `can_afford` passed."""
        for k, need in meters.items():
            self.remaining[k] = self.remaining.get(k, 0) - need


@dataclass(slots=True)
class Env:
    """A lexical environment: name → value, with optional parent."""

    bindings: dict[str, Any] = field(default_factory=dict)
    parent: "Env | None" = None

    def get(self, name: str) -> Any:
        if name in self.bindings:
            return self.bindings[name]
        if self.parent is not None:
            return self.parent.get(name)
        raise RuntimeError_(f"unbound name: {name}")

    def set(self, name: str, value: Any) -> None:
        self.bindings[name] = value

    def child(self) -> "Env":
        return Env(parent=self)


# ─── primitive registry (sourced from prims.py) ───
#
# The single source of truth for primitives is `numen.interp.prims`. Both the
# checker (for static coeffect subsumption) and the runtime (for dispatch +
# runtime gate) read the same registry.


# ─── sum-type constructors (v0.4) ───


@dataclass(slots=True, frozen=True)
class Constructor:
    """A runtime value built by a user-defined sum-type constructor.

    `Allowed(42)` evaluates to Constructor(name="Allowed", fields=(42,)).
    `None`       evaluates to Constructor(name="None",    fields=()).
    `Refused(r)` is special — see _BUILTIN_CTORS.
    """

    name: str
    fields: tuple[Any, ...]


# Built-in sum types — registered in every numen program automatically.
# `Refused` is special because primitives produce it; user code wraps it in
# `Refused(...)` for explicit construction.
_BUILTIN_CTORS: dict[str, int] = {
    "Allowed": 1,  # Allowed(value)
    "Refused": 1,  # Refused(refusal_record) — accepts a Refused dataclass instance
    "Some": 1,  # Some(value) · maybe-style
    "None": 0,  # None       · maybe-style
    "Ok": 1,  # Ok(value)
    "Err": 1,  # Err(reason)
    # v0.6 temporal types — emitted by time primitives, pattern-matchable.
    "Datetime": 1,  # Datetime(iso_string)
    "Date": 1,  # Date(yyyy-mm-dd)
    "Duration": 1,  # Duration(seconds)
}


# ─── interpreter ───


@dataclass(slots=True)
class Interpreter:
    checked: CheckedProgram
    active_context: CoeffectTriple = field(default_factory=CoeffectTriple.empty)
    accumulated: CoeffectTriple = field(default_factory=CoeffectTriple.empty)
    trace: list[str] = field(default_factory=list)
    # P1 #7 · session budget metering. None = metering off (opt-in, no regression).
    budget_stock: "BudgetStock | None" = None
    # v0.7 refusal chain · names of fns/primitives that short-circuited on a
    # Refused argument. Newest first. Cleared between top-level RunStmts.
    _refusal_chain: list[str] = field(default_factory=list)

    def run(self) -> int:
        """Run all top-level RunStmt entries. Returns process exit code."""
        global_env = Env()
        # Load constants
        for d in self.checked.program.decls:
            if isinstance(d, ConstDecl):
                global_env.set(d.name, self.eval_expr(d.value, global_env))
        # Execute run statements
        exit_code = 0
        for d in self.checked.program.decls:
            if isinstance(d, RunStmt):
                # Top-level run inherits the maximum permission: every cap in the
                # union of all fn signatures. This is permissive; production
                # numen would have a `main fn` with explicit coeffects.
                prior_ctx = self.active_context
                self.active_context = self._top_level_context()
                try:
                    self._refusal_chain.clear()
                    result = self.eval_expr(d.expr, global_env)
                    if isinstance(result, Refused):
                        sys.stderr.write(
                            f"REFUSED: rule={result.rule}\n"
                            f"  reason: {result.reason}\n"
                            f"  caller: {result.caller}\n"
                        )
                        if self._refusal_chain:
                            sys.stderr.write(
                                f"  propagated through: "
                                + " → ".join(reversed(self._refusal_chain))
                                + "\n"
                            )
                        exit_code = 1
                except RuntimeError_ as e:
                    sys.stderr.write(f"RUNTIME ERROR: {e}\n")
                    exit_code = 2
                finally:
                    self.active_context = prior_ctx
        return exit_code

    def _top_level_context(self) -> CoeffectTriple:
        triple = CoeffectTriple.empty()
        for fn in self.checked.fn_table.values():
            if fn.coeffects is not None:
                triple = triple.compose(_convert_sig(fn.coeffects))
        return triple

    # ─── expression evaluation ───

    def eval_expr(self, e: Expr, env: Env) -> Any:
        if isinstance(e, IntLit):
            return e.value
        if isinstance(e, StringLit):
            return e.value
        if isinstance(e, Ident):
            # Special: nullary constructors (built-in or user-declared)
            arity = self._ctor_arity(e.name)
            if arity == 0:
                return Constructor(name=e.name, fields=())
            try:
                return env.get(e.name)
            except RuntimeError_:
                # Allow bare names to resolve as callables / ctors at call site.
                if (
                    e.name in self.checked.fn_table
                    or e.name in PRIMITIVES
                    or self._ctor_arity(e.name) is not None
                ):
                    return e.name
                raise
        if isinstance(e, PathExpr):
            # For now: treat last segment as the callable name. Real impl would
            # walk modules.
            return e.parts[-1]
        if isinstance(e, BinOp):
            return self._eval_binop(e, env)
        if isinstance(e, Block):
            return self._eval_block(e, env)
        if isinstance(e, Call):
            return self._eval_call(e, env)
        if isinstance(e, Match):
            return self._eval_match(e, env)
        if isinstance(e, ListLit):
            return [self.eval_expr(item, env) for item in e.items]
        raise RuntimeError_(f"unsupported expression: {type(e).__name__}")

    # ─── sum-type / constructor support ───

    def _ctor_arity(self, name: str) -> int | None:
        """Return the arity of a constructor by name, or None if not a ctor."""
        if name in _BUILTIN_CTORS:
            return _BUILTIN_CTORS[name]
        ctors = getattr(self.checked, "ctor_arities", None)
        if ctors and name in ctors:
            return ctors[name]
        return None

    # ─── match evaluation ───

    def _eval_match(self, m: Match, env: Env) -> Any:
        scrutinee = self.eval_expr(m.scrutinee, env)
        # If the scrutinee is a Python Refused dataclass, promote it to a
        # Constructor("Refused", ...) so user pattern code can destructure it.
        scrutinee = self._promote_refused(scrutinee)
        for arm in m.arms:
            arm_env = env.child()
            if self._match_pattern(arm.pattern, scrutinee, arm_env):
                return self.eval_expr(arm.body, arm_env)
        raise RuntimeError_(
            f"non-exhaustive match · no arm matched scrutinee: {scrutinee!r}"
        )

    @staticmethod
    def _promote_refused(value: Any) -> Any:
        if isinstance(value, Refused):
            return Constructor(name="Refused", fields=(value,))
        # v1.1: also promote Python bool → Constructor("True"/"False")
        # so `match is_digit(c) { True => ..., False => ... }` works.
        # bool MUST be checked before int (bool is a subclass of int).
        if isinstance(value, bool):
            return Constructor(name="True" if value else "False", fields=())
        return value

    def _match_pattern(self, pat: Pattern, value: Any, env: Env) -> bool:
        if isinstance(pat, PatWildcard):
            return True
        if isinstance(pat, PatVar):
            env.set(pat.name, value)
            return True
        if isinstance(pat, PatLit):
            return pat.value == value
        if isinstance(pat, PatCtor):
            if not isinstance(value, Constructor):
                return False
            if value.name != pat.ctor:
                return False
            if len(value.fields) != len(pat.subs):
                return False
            for sub_pat, sub_val in zip(pat.subs, value.fields):
                if not self._match_pattern(sub_pat, sub_val, env):
                    return False
            return True
        raise RuntimeError_(f"unsupported pattern: {type(pat).__name__}")

    def _eval_binop(self, e: BinOp, env: Env) -> Any:
        lhs = self.eval_expr(e.lhs, env)
        rhs = self.eval_expr(e.rhs, env)
        if e.op == "+":
            return lhs + rhs
        if e.op == "/":
            return (
                lhs // rhs
                if isinstance(lhs, int) and isinstance(rhs, int)
                else lhs / rhs
            )
        raise RuntimeError_(f"unsupported binop: {e.op}")

    def _eval_block(self, b: Block, env: Env) -> Any:
        scope = env.child()
        for s in b.statements:
            self._exec_stmt(s, scope)
        if b.trailing_expr is not None:
            return self.eval_expr(b.trailing_expr, scope)
        return None

    def _exec_stmt(self, s: Stmt, env: Env) -> None:
        if isinstance(s, ExprStmt):
            self.eval_expr(s.expr, env)
        elif isinstance(s, LetStmt):
            value = self.eval_expr(s.let.value, env)
            env.set(s.let.name, value)

    def _eval_call(self, e: Call, env: Env) -> Any:
        callee = self.eval_expr(e.callee, env)
        if not isinstance(callee, str):
            # callee might be a primitive name in disguise
            raise RuntimeError_(f"not callable: {callee!r}")
        # Eval args
        positional = [self.eval_expr(a, env) for a in e.args]
        named = {name: self.eval_expr(v, env) for name, v in e.kwargs}

        # Constructor path (built-in or user-declared sum-type ctor)
        ctor_arity = self._ctor_arity(callee)
        if ctor_arity is not None:
            total = len(positional) + len(named)
            if total != ctor_arity:
                raise RuntimeError_(
                    f"ctor {callee} expects {ctor_arity} field(s), got {total}"
                )
            fields = tuple(positional) + tuple(named.values())
            return Constructor(name=callee, fields=fields)

        # User-defined functions shadow primitives. This matches Python semantics:
        # if the operator declares `fn at(...)`, their definition wins over the
        # `at` list-index primitive. The constitution check still enforces the
        # user's declared coeffects.
        if callee in self.checked.fn_table:
            return self._invoke_user(callee, positional, named, env)
        # Primitive path
        if callee in PRIMITIVES:
            return self._invoke_primitive(callee, positional, named, env)
        raise RuntimeError_(f"unknown function: {callee}")

    # ─── dispatch ───

    def _invoke_primitive(
        self,
        name: str,
        positional: list[Any],
        named: dict[str, Any],
        env: Env,
    ) -> Any:
        # Short-circuit Refused propagation: if any argument is Refused, the
        # primitive returns that Refused unchanged. EXCEPT for introspective
        # primitives (is_refused, or_else, reason_of, rule_of) whose whole
        # purpose is to examine Refused values.
        if name not in INTROSPECTIVE_PRIMITIVES:
            for a in positional:
                if isinstance(a, Refused):
                    self._refusal_chain.append(name)
                    return a
            for v in named.values():
                if isinstance(v, Refused):
                    self._refusal_chain.append(name)
                    return v
        prim = PRIMITIVES[name]
        self._check_runtime_gate(callee_name=name, callee_triple=prim.triple)

        # P1 #7 · fail-closed metering (pre-impl, so a refusal costs no real call).
        if self.budget_stock is not None and name not in INTROSPECTIVE_PRIMITIVES:
            cap = self.budget_stock.max_input_chars
            for arg in (*positional, *named.values()):
                if isinstance(arg, str) and len(arg) > cap:
                    self._refusal_chain.append(name)
                    return Refused(
                        rule="numen.budget.input",
                        reason=f"input string of {len(arg)} chars exceeds cap {cap}",
                        caller=name,
                    )
            meters = prim.triple.budget.meters
            if meters:
                ok, violations = self.budget_stock.can_afford(meters)
                if not ok:
                    self._refusal_chain.append(name)
                    return Refused(
                        rule="numen.budget",
                        reason="budget exhausted — " + " · ".join(violations),
                        caller=name,
                    )
                self.budget_stock.debit(meters)

        return prim.impl(*positional, **named)

    def _invoke_user(
        self,
        name: str,
        positional: list[Any],
        named: dict[str, Any],
        env: Env,
    ) -> Any:
        # Short-circuit Refused — same propagation policy as primitives.
        # Appends to _refusal_chain so the final stderr message shows the path.
        for a in positional:
            if isinstance(a, Refused):
                self._refusal_chain.append(name)
                return a
        for v in named.values():
            if isinstance(v, Refused):
                self._refusal_chain.append(name)
                return v
        fn = self.checked.fn_table[name]
        if fn.body is None:
            # Primitive declaration only — the runtime has no implementation for
            # this name. Return a Refused so the caller can pattern-match.
            return Refused(
                rule="numen.runtime",
                reason=f"function `{name}` is a primitive stub; no runtime impl provided",
                caller="numen-interp",
            )
        # Check coeffects
        callee_triple = _convert_sig(fn.coeffects)
        self._check_runtime_gate(callee_name=name, callee_triple=callee_triple)
        # Bind params
        fn_env = Env(parent=env)
        for param, value in zip(fn.params, positional):
            fn_env.set(param.name, value)
        for k, v in named.items():
            fn_env.set(k, v)
        # Evaluate body with new active_context = callee's triple
        prior_ctx = self.active_context
        self.active_context = callee_triple
        try:
            return self._eval_block(fn.body, fn_env)
        finally:
            self.active_context = prior_ctx

    def _check_runtime_gate(
        self, *, callee_name: str, callee_triple: CoeffectTriple
    ) -> None:
        """Verify the active_context permits the callee's required triple."""
        ok, viols = self.active_context.subsumes(callee_triple)
        self.trace.append(f"call {callee_name}: {'ok' if ok else 'REFUSED'}")
        if not ok:
            raise RuntimeError_(
                f"coeffect violation calling {callee_name}: " + " · ".join(viols)
            )


def run_program(
    checked: CheckedProgram, budget_stock: "BudgetStock | None" = None
) -> int:
    return Interpreter(checked, budget_stock=budget_stock).run()
