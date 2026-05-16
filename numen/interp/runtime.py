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

from .ast import (
    BinOp,
    Block,
    Call,
    ConstDecl,
    Decl,
    Expr,
    ExprStmt,
    FnDecl,
    Ident,
    IntLit,
    Let,
    LetStmt,
    Path as PathExpr,
    Program,
    RunStmt,
    Stmt,
    StringLit,
)
from .checker import (
    CheckedProgram,
    _convert_sig,
)
from .coeffects import CapSet, CoeffectTriple
from .prims import PRIMITIVES, Primitive, Refused


class RuntimeError_(Exception):
    pass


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


# ─── interpreter ───


@dataclass(slots=True)
class Interpreter:
    checked: CheckedProgram
    active_context: CoeffectTriple = field(default_factory=CoeffectTriple.empty)
    accumulated: CoeffectTriple = field(default_factory=CoeffectTriple.empty)
    trace: list[str] = field(default_factory=list)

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
                    result = self.eval_expr(d.expr, global_env)
                    if isinstance(result, Refused):
                        sys.stderr.write(
                            f"REFUSED: rule={result.rule} reason={result.reason} caller={result.caller}\n"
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
            try:
                return env.get(e.name)
            except RuntimeError_:
                # Allow bare function names to resolve as callables at call site.
                if e.name in self.checked.fn_table or e.name in PRIMITIVES:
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
        raise RuntimeError_(f"unsupported expression: {type(e).__name__}")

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

        # Primitive path
        if callee in PRIMITIVES:
            return self._invoke_primitive(callee, positional, named, env)
        # User-defined function path
        if callee in self.checked.fn_table:
            return self._invoke_user(callee, positional, named, env)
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
        # primitive returns that Refused unchanged. This lets a single Refused
        # bubble up the call chain without crashing the runtime.
        for a in positional:
            if isinstance(a, Refused):
                return a
        for v in named.values():
            if isinstance(v, Refused):
                return v
        prim = PRIMITIVES[name]
        self._check_runtime_gate(callee_name=name, callee_triple=prim.triple)
        return prim.impl(*positional, **named)

    def _invoke_user(
        self,
        name: str,
        positional: list[Any],
        named: dict[str, Any],
        env: Env,
    ) -> Any:
        # Short-circuit Refused — same propagation policy as primitives.
        for a in positional:
            if isinstance(a, Refused):
                return a
        for v in named.values():
            if isinstance(v, Refused):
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


def run_program(checked: CheckedProgram) -> int:
    return Interpreter(checked).run()
