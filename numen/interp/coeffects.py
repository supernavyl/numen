"""numen coeffect lattice — capability subtyping + budget grading + fitness sets.

The core mathematical structure of numen. Per ORACLE 2026-05-16, this is a product
semiring of three independent coeffects:
  - capability axis: SET semiring with intersection (more caps → more privilege)
  - budget   axis: NAT semiring with addition (costs accumulate)
  - fitness  axis: SET of constitution-article IDs, union-composable

A function declaration declares an UPPER BOUND on its triple. A call composes
the triples of the callees and checks that the result is bounded by the caller's
declared triple.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


# ─── capability lattice ───
#
# Built-in capabilities form a small explicit lattice. Compound caps (fs, io, llm)
# subtype individual caps (fs.read <: fs, fs.write <: fs, fs <: io, ...).
# A function REQUIRING fs.write is callable from a context that HAS fs (because
# fs ⊃ {fs.read, fs.write}).

# direct subtyping edges: child SUB parent (child has more privilege than parent)
_CAP_PARENTS: dict[str, frozenset[str]] = {
    "fs.read": frozenset({"fs"}),
    "fs.write": frozenset({"fs"}),
    "fs": frozenset({"io"}),
    "net.tls": frozenset({"net", "io"}),
    "net": frozenset({"io"}),
    "proc.spawn": frozenset({"io"}),
    "llm.local": frozenset({"llm"}),
    "llm.cloud": frozenset({"llm"}),
    "kg.read": frozenset({"kg"}),
    "kg.write": frozenset({"kg"}),
    "voice.in": frozenset({"voice"}),
    "voice.out": frozenset({"voice"}),
    "forget": frozenset({"meta"}),
}


def _ancestors(cap: str) -> frozenset[str]:
    """All caps in the lattice that this cap is a subtype of (including itself)."""
    out: set[str] = {cap}
    work = [cap]
    while work:
        c = work.pop()
        for p in _CAP_PARENTS.get(c, frozenset()):
            if p not in out:
                out.add(p)
                work.append(p)
    return frozenset(out)


@dataclass(slots=True, frozen=True)
class CapSet:
    """A set of capabilities, normalized via the lattice."""

    caps: frozenset[str]

    @classmethod
    def empty(cls) -> "CapSet":
        return cls(frozenset())

    @classmethod
    def of(cls, *caps: str) -> "CapSet":
        return cls(frozenset(caps))

    def __or__(self, other: "CapSet") -> "CapSet":
        """Union — caller-context-style accumulation."""
        return CapSet(self.caps | other.caps)

    def subsumes(self, other: "CapSet") -> bool:
        """True iff every cap in `other` is satisfied by some cap in `self`.

        Semantics: self is the context (the caller's declared cap set).
        other is the requirement (the callee's `needs`). We satisfy a needed
        cap if we have it directly OR a more-specific cap (the lattice goes
        more-specific → less-specific upward).
        """
        for needed in other.caps:
            ancestors = _ancestors(needed)
            if not (self.caps & ancestors):
                return False
        return True


# ─── budget grading ───
#
# A budget is a map from meter name → integer upper bound. Composition adds the
# upper bounds across callees. A function caller must declare a bound that is ≥
# the sum of all callee bounds it invokes (statically conservative; cannot
# infer for opaque dynamic data, per ORACLE finding #3 + #9).


@dataclass(slots=True, frozen=True)
class Budget:
    """A symbolic budget map. None for a meter means UNBOUNDED."""

    meters: dict[str, int]

    @classmethod
    def zero(cls) -> "Budget":
        return cls({})

    @classmethod
    def of(cls, **kwargs: int) -> "Budget":
        return cls({k: int(v) for k, v in kwargs.items()})

    def add(self, other: "Budget") -> "Budget":
        out: dict[str, int] = dict(self.meters)
        for k, v in other.meters.items():
            out[k] = out.get(k, 0) + v
        return Budget(out)

    def join(self, other: "Budget") -> "Budget":
        """Alternative composition (e.g. across match arms): per-meter MAX.

        Exactly one branch runs at runtime, so the sound upper bound on a set of
        alternatives is the per-meter maximum — tighter than `add` (which would
        over-count by summing branches that never co-execute)."""
        keys = set(self.meters) | set(other.meters)
        return Budget(
            {k: max(self.meters.get(k, 0), other.meters.get(k, 0)) for k in keys}
        )

    def bounded_by(self, ceiling: "Budget") -> tuple[bool, list[str]]:
        """True iff for every meter in self, ceiling has it with ≥ value.

        Returns (ok, violations) where violations names each meter exceeded.
        """
        violations: list[str] = []
        for k, v in self.meters.items():
            ceil = ceiling.meters.get(k)
            if ceil is None:
                # Caller didn't declare this meter — strict mode: it's a violation
                violations.append(f"{k}: caller has no bound, callee uses ≤ {v}")
            elif v > ceil:
                violations.append(f"{k}: callee bound {v} > caller bound {ceil}")
        return (len(violations) == 0, violations)


# ─── fitness set ───


@dataclass(slots=True, frozen=True)
class Fitness:
    """A set of (article_id, declared_hash) pairs.

    `subsumes` checks set inclusion: the caller satisfies the callee's fitness
    iff every callee-required article is in the caller's declared fitness AND
    the hashes match (no stale-fitness leakage across boundaries).
    """

    articles: frozenset[tuple[str, str]]

    @classmethod
    def empty(cls) -> "Fitness":
        return cls(frozenset())

    @classmethod
    def of(cls, *pairs: tuple[str, str]) -> "Fitness":
        return cls(frozenset(pairs))

    def __or__(self, other: "Fitness") -> "Fitness":
        return Fitness(self.articles | other.articles)

    def subsumes(self, other: "Fitness") -> tuple[bool, list[str]]:
        """True iff every (id, hash) in other is in self with matching hash."""
        violations: list[str] = []
        my_map: dict[str, str] = {aid: h for aid, h in self.articles}
        for aid, declared_hash in other.articles:
            if aid not in my_map:
                violations.append(
                    f"{aid}: callee requires this fitness, caller does not declare it"
                )
            elif my_map[aid] != declared_hash:
                violations.append(
                    f"{aid}: hash mismatch — caller {my_map[aid]} vs callee {declared_hash}"
                )
        return (len(violations) == 0, violations)


# ─── triple ───


@dataclass(slots=True, frozen=True)
class CoeffectTriple:
    """The full coeffect signature of a function or call site."""

    caps: CapSet
    budget: Budget
    fitness: Fitness

    @classmethod
    def empty(cls) -> "CoeffectTriple":
        return cls(CapSet.empty(), Budget.zero(), Fitness.empty())

    def compose(self, other: "CoeffectTriple") -> "CoeffectTriple":
        """Sequential composition: caps union, budgets add, fitness union."""
        return CoeffectTriple(
            self.caps | other.caps,
            self.budget.add(other.budget),
            self.fitness | other.fitness,
        )

    def alt(self, other: "CoeffectTriple") -> "CoeffectTriple":
        """Alternative composition (branch/match arms): caps + fitness UNION
        (any branch may run, so the function needs the union of their
        requirements), budget MAX (only one branch runs)."""
        return CoeffectTriple(
            self.caps | other.caps,
            self.budget.join(other.budget),
            self.fitness | other.fitness,
        )

    def subsumes(self, called: "CoeffectTriple") -> tuple[bool, list[str]]:
        """`self` is the caller's declared bound. `called` is the callee's requirements."""
        violations: list[str] = []
        if not self.caps.subsumes(called.caps):
            missing = called.caps.caps - {
                a for c in self.caps.caps for a in _ancestors(c)
            }
            violations.append(f"missing capabilities: {sorted(missing)}")
        ok_b, vb = called.budget.bounded_by(self.budget)
        if not ok_b:
            violations.extend([f"budget — {v}" for v in vb])
        ok_f, vf = self.fitness.subsumes(called.fitness)
        if not ok_f:
            violations.extend([f"fitness — {v}" for v in vf])
        return (len(violations) == 0, violations)
