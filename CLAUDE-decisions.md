# numen — Architectural Decisions

## 2026-05-30 — VIX Coeffect Enforcement: Admission-Primary, Runtime-Defense-in-Depth, Metering Pessimistic

**ADR-0XX — VIX Coeffect Enforcement: Admission-Primary, Runtime-Defense-in-Depth, Metering Pessimistic**

**Status**: Accepted (2026-05-30). Supersedes the enforcement-locus question left open by the numen architecture verdict (2026-05-30). VIX admission build remains Deferred per that verdict.

**Context**: The frontier pivot proposes VIX (an LLM synthesizer) emitting numen fragments whose self-declared coeffect annotations are untrusted (may be hallucinated/under-declared). Code audit established four facts: (1) the static checker's body walker (checker.py:200-229) is match-blind and skips `Match`/`ListLit`/`Call.callee`, admitting `match _ { _ => llm_cloud(..) }` with an empty derived triple; (2) body-bearing fns with no declared coeffects early-return unchecked (checker.py:195); (3) unknown callees are treated as empty by design (checker.py:251, "v0.2 is permissive"); (4) the runtime gate (runtime.py:407,417) checks callee triples against the *fragment's own self-declared* triple, so it cannot independently bound an untrusted producer — its only un-forgeable ceiling is the permissive top-level union (runtime.py:153). numen meters nothing live; budget is a symbolic compile-time ceiling. Cloud actuation is fiction (input unbounded, no mid-flight cancel). The system is a single-operator organism; `llm.cloud` is pinned 0.00 / local-only; VIX is currently Deferred with fallback to absorb gating into command_veto.rs.

**Decision**:
1. The enforcement locus against an untrusted producer is **admission-time re-derivation** that discards the fragment's self-annotations. The runtime gate is retained as defense-in-depth/self-consistency, explicitly demoted from "independent second gate."
2. Because VIX is Deferred, the full VIX admission checker is **not built now**. What ships now is the **soundness floor the human-authored-code checker already requires**: a total fail-closed walker over the complete `Expr`/`Stmt` union (`else: raise`), HARD failure on body-bearing-but-undeclared fns, a CI test pinning walker coverage to the AST union, and a shared `compute_actual_triple` seam for the future `admit()`.
3. Unknown-callee HARD-fail is flag-gated, default soft, flipped only after a fragment-corpus run proves zero legitimate breakage.
4. Metering ships as a session `BudgetStock` with pessimistic debit-by-declared-ceiling plus a hard input-character cap; `llm.cloud` stays 0.00. No per-prim consumption-contract changes.
5. Constitution hash widened 4→16 bytes as hygiene, explicitly NOT treated as a provenance gate (single-operator: no adversary).

**Consequences**:
- Positive: "permission is type" becomes *true* for human-authored code in the idiomatic `match` construct, which it is not today. The walker fix is small, immediate, and independent of VIX. The shared-derivation seam makes the eventual VIX build cheap.
- Negative / accepted: a single in-flight cloud call remains uncancellable and input-unbounded; this is acceptable ONLY while `llm.cloud = 0.00`. The runtime gate gives no security against an untrusted producer (documented, intentional). The trust boundary is now the CI-pinned walker coverage test — if it is removed, the guarantee silently erodes.
- Reversible: no VIX-shaped scaffolding is committed; un-deferring VIX is an additive build on the shared seam.

**Rejected alternatives**:
- **A (synthesis-only)**: correct locus, but building the full VIX admission checker now is speculative scaffolding for an absent producer (matrix 67%).
- **B (runtime-only)**: code-disproven — the runtime gate checks the fragment's own self-declaration (runtime.py:407); near-worthless against an untrusted producer (matrix 48%).
- **C (full both/dual+meter now)**: correct eventual shape, but over-scoped for a single-operator organism with VIX Deferred and cloud at 0.00; live-consumption metering is disproportionate given actuator fiction (matrix 75%). Re-opens to P1 the moment VIX un-defers.
- **Live per-prim consumption metering**: rejected — changing 52 prims' return contracts is disproportionate; pessimistic ceiling debit + input cap is the honest, enforceable subset.
- **Treating the constitution hash as a provenance/security gate**: rejected — VIX runs as operator and can recompute it; it is a staleness signal only.

### Action Items (P1 ships now / P2 deferred)
1. **[P1]** Rewrite walker as total + fail-closed (checker.py:200-229) — switch on full `Expr` union with `else: raise`; add `Match` (scrutinee + arm bodies), `ListLit.items`, `Call.callee`.
2. **[P1]** HARD-fail (raise) on body-bearing fn with `coeffects is None` (checker.py:195).
3. **[P1]** CI test that fails if a new AST `Expr`/`Stmt` node is added without a walker case. *(This IS the trust boundary.)*
4. **[P1]** Regression test: `fn evil() needs {} { match 1 { _ => llm_cloud("x") } }` MUST refuse. Siblings: `llm.cloud` hidden in `ListLit` and `Call.callee` positions MUST refuse.
5. **[P1]** Extract `compute_actual_triple` as single shared derivation used by `check()` + future `admit()`.
6. **[flag now, flip after corpus run]** Unknown-callee HARD-fail behind a flag, default soft; flip only after corpus run shows zero legitimate breakage.
7. **[P1 subset]** Metering: session `BudgetStock` (reserve/debit-by-declared-ceiling) + input-char cap + `llm.cloud` pinned 0.00. No prim-contract changes.
8. **[P1, low priority]** Widen constitution hash 4→16 bytes (hygiene, not a gate).
9. **[Deferred]** Full VIX admission checker (annotation-discarding re-derivation, no-proof-object handling) — build when VIX un-defers; `compute_actual_triple` is the seam.

### What would change this ruling
- VIX un-defers → Option C full admission build moves to P1 (soundness weight stops being vacuously satisfied; D drops below C).
- `llm.cloud` cap moves off 0.00 → actuator-fiction becomes a live financial-loss vector; real consumption metering no longer disproportionate.
- Corpus run shows zero legitimate unknown-callee usage → unknown-callee HARD-fail ships immediately (skip the flag).
- A second operator / external fragment source appears → kills the "no adversary" premise; reinstates 32-bit-hash and retry-counter concerns as real gates.

---
Decision matrix confidence: 82% (D=83% > C=75% > A=67% > B=48%)
Agents consulted: NEXUS (78→58%), FORGE (88→62%), ORACLE (82%, noesis corpus unavailable — used primary literature: PCC/eBPF/WASM/EVM/Granule/Wadler-Findler), PHANTOM (88%, Threat: CRITICAL), VERDICT (82%, Opus)

---

## 2026-05-31 — Soundness floor SHIPPED (P1 #1–#5)

The walker soundness floor from the 2026-05-30 ruling is implemented and tested (TDD, RED→GREEN). `~/noesis/.venv/bin/python -m numen.tests.test_smoke` → **47 ok / 0 fail** (was 22).

**Landed:**
- **#1 total + fail-closed walker** — replaced the match-blind nested visitor in `checker.py` with module-level `compute_actual_triple(expr, resolve_callee)`. Switches on the full `Expr` union; now visits `Match` (scrutinee + arm guards + arm bodies), `ListLit.items`, and `Call.callee`. Any unrecognized `Expr`/`Stmt` node `raise`s `CheckError` (no silent under-approximation).
- **Correct branch algebra** — added `Budget.join` (per-meter MAX) + `CoeffectTriple.alt` in `coeffects.py`. Match arms combine via `alt` (caps∪, **budget MAX**, fitness∪) since exactly one arm runs; sequential positions still `compose` (sum). Sum-over-arms would over-reject; a regression test pins MAX.
- **#2 reject undeclared body fns** — body-bearing fn with `coeffects is None` now yields a check error instead of early-returning unchecked. Surfaced one real latent case: `~/.janus/programs/96_focus_score.numen` `pct()` was unannotated → annotated with the catch-all `satisfies Art.4 @ "87fc2405"` (pure helper, no needs/costs). Implemented as an appended check-error (rejects, `ok=False`) rather than a Python `raise`, to preserve the checker's collect-errors contract that `_run`/tests depend on.
- **#3 CI-pin coverage** — `WALKER_HANDLED_EXPR_TYPES` + `WALKER_HANDLED_STMT_TYPES` constants asserted equal to the `ast.Expr`/`ast.Stmt` unions by `test_walker_covers_all_{expr,stmt}_node_types`. Adding an AST node without teaching the walker now fails CI. **This is the trust boundary — do not delete these tests.**
- **#4 regression tests** — `llm.cloud`/budget hidden in a `match` arm, in a `ListLit`, and in `Call.callee` position all now refuse/are counted.
- **#5 shared seam** — `compute_actual_triple` is the single derivation; the future VIX `admit()` re-derivation builds on it directly.

**NOT done (tracked, unchanged priority):**
- **#7** session `BudgetStock` metering + input-char cap (`llm.cloud` stays 0.00) — separate runtime/prims subsystem, next.
- **#8** widen constitution hash 4→16 bytes — coordinated migration (re-hash every `@ "8hex"` across all `.numen` + live constitution); low priority.
- **#6** unknown-callee HARD-fail behind a flag — awaits a fragment-corpus run.
- **#9** full VIX admission checker — Deferred until VIX un-defers; seam is ready.

No new lint introduced (pre-existing F401/E402 debt in the touched files left untouched, out of scope).

---

## 2026-05-31 — Metering SHIPPED (P1 #7) · hash widen (#8) DECLINED pending operator sign-off

**#7 — session `BudgetStock` + input-char cap (TDD, RED→GREEN).** Suite **52 ok / 0 fail** (was 47). Net-zero new lint (baseline 20 ruff errors in touched files == current 20).

- `BudgetStock(remaining: dict[str,int], max_input_chars=50_000)` in `runtime.py` — `can_afford` / `debit`. **Fail-closed**: a meter absent from `remaining` is treated as 0, so an unfunded meter (e.g. `cloud_tokens` under the local-only posture) refuses. Pessimistic: a metered prim call reserves (debits) its **declared ceiling** before running.
- Wired into `_invoke_primitive` **pre-impl** (between the runtime gate and `prim.impl`): input-char cap first (the one honest pre-call bound — refuses `numen.budget.input`), then `can_afford`/`debit` against the prim's declared `triple.budget.meters` (refuses `numen.budget`). Both are first-class `Refused` VALUES, not exceptions. Refusal fires before any network call.
- `Interpreter.budget_stock: BudgetStock | None = None` — **metering is opt-in**; `None` = unchanged behavior (all prior 47 tests untouched). `run_program(checked, budget_stock=…)` threads it.
- Honest-guarantee boundary recorded in code comment: bounds the NUMBER and DECLARED-SIZE of metered calls per session; does NOT bound a single in-flight opaque call's realized cost (uncancellable, provider-side input unbounded). Cloud contained at v0 by the 0.00 posture, not by mid-flight actuation. No per-prim return-contract change (52-prim ripple stays rejected).
- 5 new tests: `BudgetStock` unit (afford/debit/fail-closed-unknown-meter), exhausted-meter refusal, `cloud_tokens`-zero refuses `llm_cloud`, input-char cap refusal, metering-off-by-default.

**#8 — hash 4→16 bytes: DECLINED unilaterally.** Measured blast radius: **163 `satisfies` annotations across 41 live `.numen` programs** (`87fc2405`×112, `0462b5f2`×30, `c663b009`×15, `30475168`×6) all on 4-byte hashes. Widening `_hash_of` invalidates every one → all 41 programs stop typechecking until re-bound against the live constitution. This is a breaking mutation of the running organism and the operator's call (the hash IS the "re-read your word" mechanism). ADR marks #8 low-priority / hygiene / NOT a gate. **Recommendation: defer, OR build a `numen rebind` migration that re-hashes all annotations + the live constitution in one atomic pass — needs operator go-ahead.** Did NOT touch it.

**Still open:** #6 unknown-callee HARD-fail (awaits corpus run), #8 (above), #9 full VIX admission (Deferred). P1 substantive work (#1–#5, #7) complete.
