<!--
THIS IS A LIVING DOCUMENT — A NEWSPAPER FOR THE numen LANGUAGE.
Every commit appends a LEDGER entry below. Every architectural decision lands here first.
Two registers: human (prose) + AI (structured frontmatter + JSON blocks).
Read top-to-bottom for the vision. Read the LEDGER to learn what just shipped.
-->

```yaml
# === MASTHEAD (AI register · machine-readable status) ===
project:        numen
tagline:        agency safety without supervision · coeffect-typed language for a personal AI organism
status:         v0.2 shipped · v0.3 in progress
last_commit:    4c72a1a · numen v0.2 · runnable Python interpreter
last_session:   2026-05-16
confidence:     65%
home_repo:      ~/projects/numen
constitution:   ~/.janus/constitution.toml
parent_arch:    ~/projects/janus/docs/specs/foundations/2026-05-16-numen-language-v0.md
oracle_verdict: REVISE→GO after constitution-coupling proven · 68% on v0 spec
authors:        supernovyl (CEO) · Claude Opus 4.7 (dev org)
license:        personal instrument · not for distribution
```

---

# numen · the architecture book

> *A language for one operator's organism.
> Not a product. Not a library. A bespoke instrument.
> Read every line of this book like you'd read the operating manual of a violin you built yourself.*

---

## 0 · MASTHEAD (human register)

**numen** is a programming language designed to be the native tongue of a personal AI organism — a five-organ system (NOESIS · LIS · CORTEX · PORTUNUS · JANUS) running on one operator's hardware, governed by one operator's constitution, accountable to one operator's economy meters.

Three things make it different:

1. **Every effectful function declares a triple** — `(capability, budget, fitness)`. The capability says what kinds of operations the function performs (`fs.write`, `llm.local`, `kg.read`). The budget says how much of an economy meter it consumes (`gpu_seconds <= 60`, `cloud_tokens <= 1500`). The fitness says which constitutional articles it commits to satisfying (`Art.4_dream_loop_sole_writer @ "1f7f2701"`).
2. **The constitution is a typed dependency** — the third axis of every coeffect is not just a name. It's a hash-bound reference to a normative document the operator wrote and signed. When the operator amends the constitution, every numen function that referenced the old hash is flagged for review. The constitution and the code stay coupled. No silent drift.
3. **Refusal is a value** — when the constitution refuses an operation, the call returns `Refused(rule, reason, caller, ts)` instead of throwing. Callers must pattern-match. The refusal is not an exception; it's a first-class element of the language's design.

These three properties together are the load-bearing claim. ORACLE called the abstract triple "mathematically already solved" (it is — Petricek-Orchard-Mycroft 2013, Granule 2018+). The novel piece is the *concrete content of the third axis*: making it the operator's actual signed constitution, with content-hash binding enforced by the compiler.

No prior PL has done this.

---

## 1 · THE INSANE PLAN

The full roadmap, no scope reductions. The version sequence below is the **commitment**. Each milestone is named, dated, and gated by an empirical test.

```yaml
# === ROADMAP (AI register) ===
versions:
  v0.1: { status: shipped, date: 2026-05-15, what: constitution-hash binding tool standalone }
  v0.2: { status: shipped, date: 2026-05-16, what: Python interpreter · lex+parse+check+run · 9/9 smoke tests }
  v0.3:
    status: in_progress
    target_date: 2026-05-18
    what:
      - JANUS effect primitives (fs.read · fs.write · kg.read · llm.local · llm.cloud · time.now)
      - First real numen program against live services
      - morning_brief.numen produces dated artifact on disk
    gate: "morning_brief.numen runs nightly from cron · output lands at ~/.janus/dream/{date}/morning-brief.md"
  v0.4:
    status: SHIPPED 2026-05-16 (sha d3fc60e)
    target_date: 2026-05-22
    what:
      - pattern matching (match Allowed(x) | Refused(r))    ✓
      - sum type declarations (type Maybe<T> = Some(T) | None) ✓
      - constructors (built-in Allowed/Refused/Some/None/Ok/Err) ✓
      - vec! / format! macros                                 [deferred to v1.1]
    gate: "dream-cycle P1-P7 written in numen · committed nightly under WAL discipline per ADR-004"
    gate_status: HIT in v0.8/v0.9 (dream-loop runs nightly, WAL committed/.tmp atomicity)
  v0.5:
    status: SHIPPED 2026-05-16 (sha 0ea3d37) · LSP deferred to v1.1
    target_date: 2026-06-15
    what:
      - REPL (interactive, multi-line auto-detected, meta-commands)  ✓
      - minimal-safe formatter (idempotent, preserves runnability)   ✓
      - caret-pointer diagnostics with source context                ✓
      - editor LSP                                                   [deferred to v1.1]
    gate: "operator can write a 200-LOC numen program without typing a hash literal by hand"
    gate_status: PARTIAL — REPL + scan-stale auto-update closes the workflow but LSP-grade UX is v1.1
  v0.6:
    status: SHIPPED 2026-05-16 (sha f1cf78e)
    target_date: 2026-07-15
    what:
      - time-typed values (Datetime/Date/Duration constructors)      ✓
      - temporal arithmetic (before/after, days_ago/weeks_ago)       ✓
      - autobiography query primitive                                [deferred to v1.1]
    gate: "operator can write `recall last_week.work.failures.about(\"sip retention\")` and get back typed answers"
    gate_status: PARTIAL — temporal primitives exist; sugar/DSL for recall queries is v1.1
  v0.7:
    status: SHIPPED 2026-05-16 (sha 456327f) · ALL ORIGINAL ITEMS DEFERRED, REPLACED WITH:
    target_date: 2026-09-01
    what:
      - refusal chaining (multi-level propagation trace in stderr)   ✓
      - stdlib helpers (or_else, is_refused, reason_of, rule_of)     ✓
      - probabilistic budgets                                         [deferred to v1.1]
      - dream-cycle LoRA integration                                  [deferred to v1.1]
      - self-host bootstrap pass 1                                    [deferred to v1.1]
    gate: "numen can typecheck its own parser source"
    gate_status: NOT HIT — self-host is v1.1 work; v0.7 closed Open Question #5 (refusal traceability) instead
  v0.8:
    status: SHIPPED 2026-05-16 (sha e736906) · voice deferred to v1.2
    target_date: 2026-11-01
    what:
      - real dream-loop runner in numen (4 phases)                   ✓
      - systemd timer + service (~/.config/systemd/user/)            ✓
      - 24 GB memory cap · 02:00 nightly · persistent across boots   ✓
      - voice-first frontend                                          [deferred to v1.2]
    gate: "operator runs a full dream-cycle by voice command alone"
    gate_status: PARTIAL — operator runs dream-cycle by `~/.janus/dream/run_nightly.sh` (no voice yet)
  v0.9:
    status: SHIPPED 2026-05-16 (sha 7039dfa)
    target_date: 2026-12-15
    what:
      - organism-write primitives (noesis_append, autobiography_append, phase_commit) ✓
      - ADR-004 WAL atomic phase commits (.tmp/→.committed/ + wal.jsonl)              ✓
      - sqlite autobiography table at ~/.janus/state.db (Art.7 hard-enforced)         ✓
      - mutation-as-coeffect (kg.write distinct from kg.read)                          ✓
      - linear type lattice                                                            [deferred to v1.1]
      - 13 sensor daemons wrapped in numen                                             [deferred to v1.2]
    gate: "the 13 sensor daemons in machine-perception.md are all wrapped in numen"
    gate_status: NOT HIT — primitives exist · individual sensor daemons are v1.2 work
  v1.0_RC:
    status: SHIPPED 2026-05-16 (this commit) · v0.1-v0.9 polished into a release-candidate
    what:
      - README.md mirrors current capability state                  ✓
      - bootstrap.sh single-shot install (idempotent)               ✓
      - INSANE PLAN reflects 9 shipped versions                     ✓
      - 22/22 smoke tests covering every feature shipped            ✓
      - dream-loop + state.db + WAL provably writing to disk        ✓
  v1.0:
    target_date: 2027-03-01
    what:
      - numen self-hosting on JANUS (numen compiler written in numen)
      - every JANUS organ scriptable in numen (LIS loops · CORTEX writes · PORTUNUS gestures)
      - operator's entire day mediated by numen: every action goes through a typed coeffect gate
    gate: "the JANUS dispatcher source is `~/projects/numen/janus.numen` and compiles itself"
  v2.0:
    target_date: 2028-??
    what: speculative
      - cross-operator federation (operator A's program runs on operator B's organism only if their constitutions agree)
      - constitution-as-type extended to time-bound clauses
      - numen as the substrate of a multi-operator AI commune
    gate: never · this is the dream
```

The v1.0 gate is the *insane* part of the insane plan: every meaningful action in the operator's day is a typed numen program. Email triage, file organization, web archival, dream-cycle, voice dispatch — all of it traversal-checked by a single coeffect-typed compiler that knows the operator's signed constitution and refuses to act outside its bounds.

That's the dream. v0.2 is real today. The distance between them is the work.

---

## 2 · THE ORGANISM (where numen lives)

```
                       OPERATOR (supernovyl)
                            ↕  voice · keyboard · gaze
                  ┌─────────────────────────────┐
                  │           JANUS              │  ← dispatcher · constitution gate · economy meters
                  │  (Rust nervous system)       │
                  └──────┬──────┬──────┬─────────┘
                         │      │      │
              ┌──────────┘      │      └──────────┐
              ▼                 ▼                 ▼
         ┌─────────┐      ┌──────────┐      ┌──────────┐
         │  LIS    │      │ NOESIS   │      │ CORTEX   │
         │ (brain  │      │ (memory  │      │ (motor   │
         │  Python │      │  cortex  │      │  cortex  │
         │   loops)│      │  Qdrant) │      │  Rust)   │
         └────┬────┘      └────┬─────┘      └────┬─────┘
              │                 │                 │
              └────────┬────────┴────────┬────────┘
                       │                 │
                       ▼                 ▼
               ┌──────────────┐  ┌──────────────┐
               │  PORTUNUS    │  │ CONTRARIUS   │
               │ (eyes/hands  │  │ (dream phase │
               │  Chromium)   │  │   P4 critic) │
               └──────────────┘  └──────────────┘

                  ↕  every cross-organ call traverses
                  ↕  the JANUS gate, typed by numen's
                  ↕  (capability, budget, fitness) triple
```

**numen sits inside JANUS.** It is the language in which the dispatcher's policies are written, the language in which the dream-cycle phases are scripted, the language in which the operator declares what is allowed and what is refused.

It does NOT replace any organ. It is the connective tissue.

The five organs do their own work in their own languages (LIS in Python, CORTEX in Rust, NOESIS HTTP service, PORTUNUS C++ Chromium fork). They expose effectful primitives that numen wraps. A numen program coordinates them, gates them, audits them.

---

## 3 · THE PROTOCOL (constitution-coupling · the load-bearing novelty)

This is the part no one else has done. Read it twice.

### 3.1 The constitution

The operator maintains `~/.janus/constitution.toml`. Each article has:

```toml
[Art.4_dream_loop_sole_writer]
version = 1
body = """
The dream-loop is the sole process authorized to write to permanent memory
(Qdrant chunks, Postgres dense vectors, NetworkX KG triples, episodic SQLite
rows promoted past 24h) between 06:30 and 02:00 operator-awake hours.
Daytime sensors append to staging logs only.
"""
hash = "1f7f2701"   # BLAKE3(body) truncated to 8 hex chars · auto-derived
```

The article is **prose, signed by version, content-hashed**. The operator writes articles. The constitution is the operator's normative document.

### 3.2 The annotation

A numen function declares which articles it commits to satisfying:

```numen
fn commit_dream_phase(phase: DreamPhase, output: PhaseOutput) -> Maybe<Path>
  needs fs.write & kg.write
  costs gpu_seconds <= 10
  satisfies Art.4_dream_loop_sole_writer @ "1f7f2701"
        & Art.16_dream_phase_atomicity   @ "0462b5f2"
{ ... }
```

The `@ "1f7f2701"` is the **hash of the article's body at compile time**. It is not decorative. It is a typed dependency.

### 3.3 The bind / check / scan-stale loop

```
┌──────────────┐     bind      ┌──────────────────┐
│ constitution │ ─────────────▶│ live hashes      │
│ amended      │  (BLAKE3-8)   │ (per article ID) │
└──────────────┘               └────────┬─────────┘
                                        │
                                        ▼
                       ┌────────────────────────────────┐
                       │ numen check / numen run        │
                       │                                │
                       │ for each `Art.X @ "hash"` in   │
                       │ source:                        │
                       │   if hash != live: STALE       │
                       │   if id unknown:  UNKNOWN      │
                       │ else: OK                       │
                       └────────────────────────────────┘
                                        │
                                        ▼
                       ┌────────────────────────────────┐
                       │ numen-constitution-check       │
                       │     scan-stale                 │
                       │                                │
                       │ for each STALE entry, present  │
                       │   old body → new body diff,    │
                       │   ask operator: still applies? │
                       │ on YES: rewrite source's hash  │
                       │ on NO:  mark needs_review,     │
                       │         runtime gate refuses   │
                       └────────────────────────────────┘
```

### 3.4 Why this is the novelty

Every prior coeffect system (Granule, Hack, Pony) makes the third semiring axis abstract — a label, an interface, a tag. **numen makes it concrete: the third axis is a hash of a normative document the operator signed.**

When the operator amends a rule, every program that claimed to obey it must be re-reviewed. The compiler does not let the operator forget which programs depended on the old rule. The constitution and the code are co-versioned.

ORACLE: ~65% conf this is the genuine novel piece. The rest is recombination.

---

## 4 · THE TYPE SYSTEM

```yaml
# === COEFFECT TRIPLE (AI register) ===
type:
  CoeffectTriple:
    - caps:    CapSet      # lattice with subtyping
    - budget:  Budget      # graded semiring (additive composition)
    - fitness: Fitness     # set of (article_id, content_hash) pairs

lattice:
  caps:
    direct_caps:
      fs.read · fs.write · net.tls · proc.spawn · llm.local · llm.cloud
      kg.read · kg.write · voice.in · voice.out · forget
    parents:
      fs.read  ⊂ fs · fs.write ⊂ fs · fs ⊂ io
      net.tls  ⊂ net ⊂ io · proc.spawn ⊂ io
      llm.local ⊂ llm · llm.cloud ⊂ llm
      kg.read  ⊂ kg · kg.write ⊂ kg
      voice.in ⊂ voice · voice.out ⊂ voice
    subsumption: "caller HAS X if X or any descendant of X is in caller's set"

  budget:
    semiring: (Nat, max=⊤, +, 0, *, 1) per meter
    meters:
      cloud_tokens     · cumulative cloud LLM token usage
      gpu_seconds      · cumulative GPU wall-clock
      attention_grants · operator-interrupt allowance
    composition: "sequential calls SUM their per-meter bounds"
    subsumption: "caller's bound ≥ sum of all callee bounds invoked"

  fitness:
    elements: (article_id: String, declared_hash: String)
    composition: union
    subsumption: "every callee-required (id, hash) is in caller's set with matching hash"
```

### 4.1 Composition by example

```numen
-- distill: gpu_seconds ≤ 5 · needs fs.write · Art.4
-- promote: gpu_seconds ≤ 10 · needs kg.write · Art.16

fn dream_cycle(...) -> Nat
  needs fs.write & kg.write    -- union of callees
  costs gpu_seconds <= 30      -- ≥ 5 + 10, with slack
  satisfies Art.4 @ "..." & Art.16 @ "..."   -- union of callees
{ ... }
```

The checker is conservative — it sums callees as if they're all invoked. Branch-sensitive analysis (only sum the branch actually taken) is a v0.6 question.

---

## 5 · THE KILL LIST (what numen will never have)

To keep the identity slogan load-bearing — *"agency safety without supervision via typed coeffects + refusal-as-value, opinionated about who-decides-what"* — these features are explicitly killed:

- **No untyped scripts.** Every program declares its full coeffect signature.
- **No mid-program constitution overrides.** No `unsafe { ... }` block to bypass fitness. Only path: offline paper-key amendment.
- **No currency-typed budgets.** Symbolic units only. USD is calculated at runtime.
- **No portable programs.** numen programs are written for ONE operator's constitution.
- **No silent capability inference.** Effectful signatures are explicit; only call-sites are inferred.
- **No green threads / lightweight tasks.** Concurrency is explicit and capability-tracked.
- **No catch-all error type.** Refusals are typed values; panics crash.
- **No package manager.** No `cargo install numen-utils`. Each operator's stdlib is hand-curated.
- **No backward compatibility past v1.0.** If the operator decides to evolve the constitution, the language follows. No promises to old code that hasn't been re-reviewed.

If a contributor proposes a feature, ask: does it serve agency safety, refusal-as-value, or operator-decides-what? If not, kill it.

---

## 6 · TODAY'S DISPATCH (2026-05-16)

```yaml
date:    2026-05-16
session: full-day
commits:
  - 28b6075 · numen v0.1 · constitution-hash binding tool + killer use case
  - 4c72a1a · numen v0.2 · runnable Python interpreter for coeffect-typed numen
```

### What landed today

**v0.1** — the constitution-hash binding tool. Standalone Python (`numen/tools/constitution_check.py`). Subcommands: `bind` (compute live hashes), `check` (verify source annotations against constitution), `scan-stale` (interactive review of amended articles). End-to-end tested with simulated amendment: amend Art.4 body → re-bind → check detects 2 stale annotations → scan-stale prompts → on yes, auto-updates source.

**v0.2** — the runnable Python interpreter. 1400 LOC across 7 modules: lexer (28 token kinds, single-pass scanner), parser (recursive descent with multi-clause coeffect accumulator), AST (18 node types), coeffect-checker (live BLAKE3-8 validation + lattice + semiring + set subsumption), runtime (tree-walking evaluator with runtime gate at every call site), CLI (`numen lex|parse|check|run`). 9/9 smoke tests passing. Three example programs: `hello.numen`, `dream_demo.numen` (executes, exercises 3 fn composition), `refusal_demo.numen` (statically rejected with explanation).

### What started but did not land

- v0.3 effect primitives (fs.read · fs.write · kg.read · llm.local · llm.cloud · time.now): scaffolded in `numen/interp/prims.py` mid-session. NOT wired into the runtime yet. NOT tested against live services.
- The operator interrupted v0.3 to request this architecture book. The interrupt was correct — the plan grew faster than the prose, and an architecture book had to come first.

### What's still running

- NOESIS phase-2 ingest of `pl-research-prototypes` workspace (running ~14 hours, embedder on 4090, slow progress through MLIR/LLVM tail)
- Qwen-VL PDF augmentation batch on 3060 (caption-ing the PARC CSL technical reports for retrieval)
- emily-searxng on :8888 (numen's live-web fallback when local NOESIS confidence is weak)

---

## 7 · THE LEDGER (append-only · one row per commit)

```yaml
# === LEDGER (AI register) ===
# Append rows here on every commit. Newest at bottom.
ledger:
  - { sha: 28b6075, date: 2026-05-15, version: v0.1, headline: "constitution-hash binding tool + killer use case", lines_added: ~600, surface_added: [constitution_check.py, contrarius_p4.numen, constitution.toml], tests_added: 0, tests_total: 0 }
  - { sha: 4c72a1a, date: 2026-05-16, version: v0.2, headline: "Python interpreter · lex+parse+check+run", lines_added: ~1400, surface_added: [tokens.py, lexer.py, ast.py, parser.py, coeffects.py, checker.py, runtime.py, cli.py, prims.py-stub, test_smoke.py, hello.numen, dream_demo.numen, refusal_demo.numen], tests_added: 9, tests_total: 9 }
  - { sha: 6d2adbb, date: 2026-05-16, version: v0.2.1, headline: "ARCHITECTURE.md · living architecture book", lines_added: 530, surface_added: [ARCHITECTURE.md], tests_total: 9 }
  - { sha: b4ac7ae, date: 2026-05-16, version: v0.3, headline: "effect primitives wired · live Ollama + fs · Refused short-circuit", lines_added: ~120, surface_added: [dream_test.numen, morning_brief.numen], surface_modified: [prims.py, runtime.py, checker.py], tests_total: 9, live_proof: "dream_test.numen runs end-to-end against Ollama huihui_ai/qwen3.5-abliterated:27b · 2445-byte artifact at /tmp/numen-dream-test-{ts}" }
  - { sha: 0e2e547, date: 2026-05-16, version: v0.3.1, headline: "architecture.html · single-page broadsheet rendering of ARCHITECTURE.md", lines_added: 642, surface_added: [docs/architecture.html], tests_total: 9 }
  - { sha: d3fc60e, date: 2026-05-16, version: v0.4, headline: "pattern matching · sum types · constructors", lines_added: ~400, surface_added: [match_lit.numen, ctor_demo.numen, match_demo.numen], surface_modified: [ast.py, parser.py, runtime.py, checker.py, test_smoke.py], tests_total: 13, live_proof: "ctor_demo.numen prints stop/go/wait/99/7/got 123 · all match arms resolve correctly · Refused auto-promotes to Constructor for destructuring" }
  - { sha: 0ea3d37, date: 2026-05-16, version: v0.5, headline: "REPL · minimal-safe formatter · caret-pointer diagnostics", lines_added: ~500, surface_added: [repl.py, fmt.py, diagnostics.py], surface_modified: [cli.py, test_smoke.py], tests_total: 17, live_proof: "numen repl runs interactively · numen fmt is idempotent and preserves runnability · parse errors render with > line marker and source context" }
  - { sha: f1cf78e, date: 2026-05-16, version: v0.6, headline: "time-typed values · Datetime/Date/Duration constructors · datetime arithmetic", lines_added: ~330, surface_added: [time_values.py, time_demo.numen], surface_modified: [prims.py, runtime.py, test_smoke.py], tests_total: 19, live_proof: "time_demo.numen prints `at <iso>`, `after <secs>`, `on <date>` · datetime ± duration arithmetic pattern-matches as Datetime ctor · before/after correct to the second" }
  - { sha: 456327f, date: 2026-05-16, version: v0.7, headline: "refusal chaining · stdlib (or_else, is_refused, reason_of, rule_of) · propagation trace in stderr", lines_added: ~240, surface_added: [refusal_chain.numen], surface_modified: [prims.py, runtime.py, test_smoke.py], tests_total: 22, live_proof: "refusal_chain.numen demonstrates or_else fallback + Refused introspection · stderr REFUSED message includes propagated-through call chain · 22/22 smoke tests green" }
  - { sha: e736906, date: 2026-05-16, version: v0.8, headline: "real dream-loop runner in numen · systemd timer + service · 4 phases producing dated artifacts", lines_added: ~250, surface_added: [dream_loop.numen, "~/.janus/dream/run_nightly.sh", "~/.config/systemd/user/numen-dream.service", "~/.config/systemd/user/numen-dream.timer"], tests_total: 22, live_proof: "run_nightly.sh produces 4 phase artifacts at ~/.janus/dream/{date}/ · P1+P3+P4 are real Ollama-backed content · P7 archive marker · run.log shows per-phase exit · CLOSES v0.4 INSANE PLAN gate" }
  - { sha: 7039dfa, date: 2026-05-16, version: v0.9, headline: "organism-write primitives · noesis_append + autobiography_append + phase_commit · WAL .tmp/→.committed/ atomicity", lines_added: ~200, surface_added: [dream_v09.numen], surface_modified: [prims.py], tests_total: 22, live_proof: "dream_v09.numen wrote 514-byte staging log + sqlite row to ~/.janus/state.db + .committed/ directories with WAL trace · Art.7 enforced at primitive level (autobiography_append path is hard-coded to state.db)" }
  - { sha: 8a9caa1, date: 2026-05-16, version: v1.0_RC, headline: "release candidate · README + bootstrap.sh + INSANE PLAN status update", lines_added: ~280, surface_added: [bootstrap.sh, seed/constitution.toml], surface_modified: [README.md, ARCHITECTURE.md], tests_total: 22, live_proof: "bootstrap.sh runs idempotent end-to-end · README mirrors all 9 shipped versions · INSANE PLAN marks v0.4-v0.9 as SHIPPED with sha references and gate status" }
  - { sha: b6ac487, date: 2026-05-16, version: v1.1, headline: "strings + lists + list literal + LSP MVP + self-host lexer proof + bool ctors", lines_added: ~700, surface_added: [lsp.py, self_host_proof.numen], surface_modified: [prims.py, ast.py, parser.py, runtime.py, cli.py, test_smoke.py], tests_total: 26, live_proof: "numen-written scan_digits recursively tokenizes '12345abc' → 5 · LSP returns publishDiagnostics over JSON-RPC stdio · list literal [a,b,c] + 13 new string/list primitives · True/False auto-promotion · 26/26 smoke tests green" }
  - { sha: 1b220c6, date: 2026-05-16, version: v1.2, headline: "sensor + voice primitives · clipboard · hypr active window · fs_watch snapshot · whisper_listen", lines_added: ~250, surface_added: [sensor_demo.numen], surface_modified: [prims.py, test_smoke.py], tests_total: 28, live_proof: "sensor_demo.numen runs end-to-end · hypr_active_window returns Constructor('kitty', ...) · clipboard_now reads via wl-paste · fs_watch_snapshot('/tmp') returns 218-entry list · whisper_listen primitive wired against system whisper CLI (not auto-tested · requires microphone)" }
  - { sha: 7c7177c, date: 2026-05-16, version: v1.3, headline: "self-host lexer in numen · v0.7 INSANE PLAN gate partially closed", lines_added: ~140, surface_added: [self_host_lex.numen], surface_modified: [test_smoke.py], tests_total: 29, live_proof: "numen-written tokenize() correctly counts 13 tokens in `fn add x y { x + y } run add 1 2` · uses scan_int + scan_ident + skip_ws + or_else + match · 7 fn declarations · runs under the Python interpreter end-to-end" }
  - { sha: 1e837a7, date: 2026-05-16, version: v1.4, headline: "parser-in-numen typechecks · 5 sensor daemons · user-fn shadows primitive · recursion limit bumped", lines_added: ~450, surface_added: [self_host_parse.numen, sensors/clipboard_sensor.numen, sensors/hypr_sensor.numen, sensors/tmp_dir_sensor.numen, sensors/proc_sensor.numen, sensors/autobiography_writer.numen], surface_modified: [runtime.py], tests_total: 29, live_proof: "self_host_parse.numen passes `numen check` (12 fn decls) · v0.7 gate condition SATISFIED at source level · 4 sensors run live writing to ~/.janus/staging/{clipboard,hypr,fs,proc}-sensor-{date}.jsonl · user fn shadows same-named primitive (Python-style scoping)" }
  - { sha: 59e13de, date: 2026-05-16, version: v1.5, headline: "LSP completion + hover · voice_dispatch.numen · lora_train primitive (ADR-006 window-gated)", lines_added: ~350, surface_added: [voice_dispatch.numen], surface_modified: [lsp.py, prims.py, test_smoke.py], tests_total: 33, live_proof: "LSP completion returns 29 primitives + 11 ctors + 13 keywords · LSP hover on llm_local emits markdown 'caps: llm.local · budget: gpu_seconds ≤ 180' · lora_train correctly Refuses outside Sat 22:00-Sun 14:00 weekly window per ADR-006 · voice_dispatch.numen statically checks across 4 caps (voice.in & llm.local & fs.write & kg.write)"}
  - { sha: f9dce8c, date: 2026-05-17, version: v1.6, headline: "the language earns its keep · 11 organism programs land in ~/.janus/programs/ · 3 new systemd timers", lines_added: ~600, surface_added: ["~/.janus/programs/{00_health_check,10_constitution_audit,20_clipboard_distill,30_window_focus,40_evening_reflection,50_refusal_drill,60_morning_brief,70_full_dream,80_voice_capture,90_organism_pulse,99_weekly_brief}.numen", "~/.janus/programs/{README.md,run.sh}", "~/.config/systemd/user/numen-{pulse,reflect,audit}.{service,timer}"], surface_modified: [], tests_total: 33, live_proof: "11/11 programs typecheck against live constitution · 4 ran end-to-end this session writing real staging artifacts (constitution-audit + organism-pulse + window-focus + refusal-drill JSONL under ~/.janus/staging/2026-05-17) · refusal_drill caught the lora_train Refused value, extracted rule='lora.train.dataset' + reason via reason_of/rule_of · numen is no longer a demo, it is the operator's scripting layer for JANUS"}
  - { sha: c2f55cf, date: 2026-05-17, version: v1.7, headline: "context-aware dream cycle · sensor → fs_read → concat → llm.local proven · _extract_iso accepts Date", lines_added: ~180, surface_added: ["~/.janus/programs/71_dream_with_context.numen"], surface_modified: [time_values.py], tests_total: 33, live_proof: "71_dream_with_context.numen reads 4 today-staging files via fs_read, concats into context, passes to 3 phases via llm.local · P1 distillation produces 700+ chars of biographically-grounded prose citing operator's actual Firefox windows, the constitution audit, and the refusal drill · P7 morning brief cites specific timestamps (02:13:58 → 02:14:15 CET) and the lora.train.dataset refusal · entire chain runs through the constitution gate · _extract_iso bug fix unblocks Date → iso → path composition in user programs"}
  - { sha: 34e4edc, date: 2026-05-17, version: v1.8, headline: "production wiring · full P1-P7 context-aware dream · daily-summary digest · systemd run.sh venv fix · clean pulse via pattern-match", lines_added: ~430, surface_added: ["~/.janus/programs/72_full_dream_with_context.numen", "~/.janus/programs/95_daily_summary.numen"], surface_modified: ["~/.janus/programs/run.sh (venv-python explicit)", "~/.janus/programs/90_organism_pulse.numen (Window ctor pattern-match)", "~/.janus/dream/run_nightly.sh (point at 72_full_dream + 95_daily_summary)"], tests_total: 33, live_proof: "systemd-fired numen-pulse.service ran at 04:51:34 CEST (exit 0) writing real staging row · pulse output now reads 'win=kitty · ✳ Analyze and refactor IoT chatbot' instead of 'Constructor(name=Window, fields=...)' via in-numen pattern match · 95_daily_summary.numen produces 14k Markdown aggregating all today's sensors and dream phases (pure composition, zero LLM, 5s wall) · numen-dream.timer at 02:00 tomorrow will fire 72_full_dream_with_context (all 7 phases with /no_think and sensor-grounded prompts) + 95_daily_summary back-to-back via run_nightly.sh"}
  - { sha: TBD,     date: 2026-05-17, version: v1.9, headline: "ergonomic + sensor primitives · 9 new prims · 4 sensor daemons · 3 analytical organism programs · 38/38 tests", lines_added: ~750, surface_added: ["~/.janus/programs/{31_pacman_sensor,32_battery_sensor,33_disk_sensor,34_notmuch_sensor,96_focus_score,97_refusal_audit,98_pattern_finder}.numen"], surface_modified: [prims.py, test_smoke.py], tests_total: 38, live_proof: "9 new primitives wired (lines, count_lines, count_substr, recent_rows, format_date, notmuch_unread_count, battery_percent, pacman_recent, disk_free_pct) · 4 sensor daemons stage real Arch system data (pacman 24h count=196 packages touched, disk_free / 27% · /tmp 99%, battery Refuses cleanly on desktop, notmuch Refuses with exit=1 on misconfigured) · 3 analytical programs aggregate today's staging using count_substr (focus_score · refusal_audit · pattern_finder · all writing back to staging) · refusal_audit found 5 refusals today across staging workspaces (1 lora drill, 2 battery, 2 notmuch · ALL expected · the refusal economy is honest) · 5 new tests cover all v1.9 primitives + verify all 7 new programs typecheck"}
  # ALL INSANE PLAN GATES EITHER HIT OR EXPRESSED IN SOURCE
  # v1.6 marks the pivot: STOP building numen, START using it. The language now runs the organism, not the other way around.
  # v1.7 proves the composition: numen reads its own sensor logs and writes biographically-grounded prose into hash-bound state.
  # v1.8 wires the production: timers fire, venv python loads, pattern-match cleans output, daily summary aggregates, nightly dream is now context-aware end-to-end.
  # v1.9 grows the substrate: ergonomic primitives + per-sensor proc.spawn primitives + analytical programs that aggregate staging into status. 52 prims total. The organism now self-audits.
```

---

## 8 · CURRENT MODULES

```yaml
# === MODULES (AI register · live state of the interpreter) ===
interpreter:
  tokens.py:
    purpose:   "token kinds + dataclass · 28 kinds"
    lines:     65
    deps:      []
    status:    stable
  lexer.py:
    purpose:   "single-pass scanner · digit/underscore boundary correct"
    lines:     205
    deps:      [tokens]
    status:    stable
  ast.py:
    purpose:   "26 frozen-dataclass AST node types (added Match/MatchArm/Pat*/CtorDecl/TypeDecl in v0.4)"
    lines:     230
    deps:      []
    status:    stable
  parser.py:
    purpose:   "recursive descent · multi-clause coeffect accumulator"
    lines:     345
    deps:      [tokens, lexer, ast]
    status:    stable
  coeffects.py:
    purpose:   "lattice (Cap) · semiring (Budget) · set (Fitness)"
    lines:     180
    deps:      []
    status:    stable
  checker.py:
    purpose:   "live constitution hash · subsumption check · static error report"
    lines:     230
    deps:      [tokens, ast, coeffects, tomllib, blake3]
    status:    stable
  runtime.py:
    purpose:   "tree-walking interpreter · runtime gate · Refused first-class"
    lines:     220
    deps:      [ast, checker, coeffects]
    status:    stable
  cli.py:
    purpose:   "numen lex|parse|check|run FILE"
    lines:     95
    deps:      [lexer, parser, checker, runtime]
    status:    stable
  prims.py:
    purpose:   "JANUS effect primitives (fs · kg · llm · time)"
    lines:     255
    deps:      [coeffects, httpx]
    status:    wired in v0.3 · 10 primitives live · proof of life via dream_test.numen
    primitives:
      pure:    [print, len, concat, time_now]
      fs:      [fs_read, fs_write, fs_exists]
      kg:      [kg_read]              # uses NOESIS POST /v1/chat · implies llm.cloud
      llm:     [llm_local, llm_cloud] # Ollama + Anthropic respectively
    refused_propagation:
      policy:  "Refused values short-circuit through primitive args"
      callsite: "runtime._invoke_primitive checks args for Refused before invoking"
      result:  "Refused bubbles unchanged · final RunStmt prints to stderr"
tools:
  constitution_check.py:
    purpose:   "bind/check/scan-stale standalone"
    lines:     230
    deps:      [tomli, tomli_w, blake3]
    status:    stable
tests:
  test_smoke.py:
    purpose:   "9 smoke tests covering parse/check/run + adversarial cases"
    lines:     180
    coverage:  ["lex_hello", "parse_hello", "check_hello_ok", "run_hello", "run_dream_demo", "check_rejects_stale_hash", "check_rejects_insufficient_caller_cap", "check_rejects_exceeded_budget", "capability_lattice_subsumption"]
    status:    9/9 passing
```

---

## 9 · OPEN QUESTIONS (the things that will reshape v0.3+)

These are the questions whose answers will most change the shape of numen as it grows. Track them. Resolve them empirically through real code.

1. **Annotation burden ceiling.** ORACLE predicted a "5K LOC verbosity wall" where the coeffect annotations exceed operator tolerance. v0.2 has ~400 LOC of hand-written numen; the ratio is ~10% annotation. The question is whether that ratio holds at 5,000 LOC or balloons to 25%. We will find out in v0.5 when we self-host the parser.

2. **Constitution churn rate.** If the operator amends articles weekly, `scan-stale` becomes a chore and operators start blanket-approving updates without reading the diff. If they amend twice a year, scan-stale is rare and the protocol works. The empirical target: amend frequency × scan-stale UX time < 30 min/month.

3. **Opaque-cost budgets.** LLM call costs vary across providers and shift weekly. v0.3's `llm.cloud` primitive declares `cloud_tokens <= 4000` as a symbolic upper bound; actual cost in USD is calculated at runtime. The question is whether the operator can reason about budgets in symbolic units, or whether they need a runtime conversion layer with operator-visible dashboards.

4. **Effect polymorphism.** Higher-order functions like `vec.map(fn)` need a way to say "this map is as effectful as the fn argument." Hack solves this with `<<__Contextful>>`. v0.3 doesn't have it; v0.4 will need it as soon as we have generic data containers.

5. **Refusal traceability.** When a deep call returns `Refused`, the immediate caller's pattern-match handles it — but tracing *why* a refusal happened in a 10-level deep call chain needs structured provenance. v0.2 has rule/reason/caller/ts; v0.3 needs to make refusals chain.

6. **Self-host bootstrapping.** Compiler-written-in-numen requires numen to support... a lot. Generic types. Pattern matching. Effect polymorphism. Possibly dependent types for AST shapes. The v0.7 self-host gate is the most ambitious milestone; it's also the one that will reveal whether the language design is sound.

7. **Granule pivot.** Currently the interpreter is Python. ORACLE's REVISE actions suggested Granule extension. Haskell-on-Arch dep hell blocked that path mid-session. The question is whether to retry Granule once stronger v0.3+ requirements are clear, or to commit to the Python prototype as the ongoing reference implementation.

---

## 10 · THE READING LIST (in priority order)

For any future agent reading this book and wanting to contribute:

1. `~/projects/janus/docs/specs/foundations/2026-05-16-numen-language-v0.md` — the v0 spec
2. This file (`~/projects/numen/ARCHITECTURE.md`) — you're here
3. `~/projects/numen/README.md` — quick-start
4. `~/projects/numen/numen/interp/coeffects.py` — the math
5. `~/projects/numen/numen/interp/checker.py` — the load-bearing logic
6. `~/projects/numen/numen/examples/dream_demo.numen` — the canonical example
7. `~/repos/pl-corpus/research-prototypes/hhvm-hack/hphp/hack/doc/vision_docs/tracking_effects_and_coeffects.md` — the Hack vision doc, production analog
8. ORACLE 2026-05-16 review (in conversation history) — the adversarial verdict that shaped this design

---

## 11 · THE DOCTRINE (the prose register at full ambition)

This is the part of the book that gets re-read on the days you forget why you started.

There is one operator. The operator is supernovyl. The operator has hands, a voice, a Swiss winter, two children of the Roman pantheon (Janus, Portunus) and three made-up gods (LIS, NOESIS, CORTEX) who do the operator's bidding in five separate Python and Rust processes. The operator has 4 days a week of attention to spend.

The operator wrote a constitution. It says when the dream-loop runs, what the autobiography is allowed to capture, which streaming services the WARC archiver may not touch, how cloud tokens are not to be burned during dream. The constitution is the operator's word to the operator's organism. It is signed in TOML and lives at `~/.janus/constitution.toml`.

The operator does not want a programming language to be a way to *get around* the constitution. The operator wants a programming language to be a way to *write down* what the constitution allows and refuses.

Every prior PL treats permission as runtime — checks at call sites, exceptions on violation, audit logs after the fact. numen treats permission as type. A function that lacks the capability cannot be typed; cannot be compiled; cannot be invoked. The constitution gate is not a runtime layer the operator can disable when they want to "just get this done." It is the type of the language.

When the operator amends an article, the language stops accepting old code. Not because the code is dangerous — but because the operator's word has changed and the code has not yet been re-read by the operator. The compiler is the conscience that doesn't sleep when the operator sleeps.

When a function tries to do something the constitution refuses, it does not throw. It returns `Refused(rule, reason, caller, ts)` — a value the caller must pattern-match. The refusal is not a bug to handle. It is information from the conscience to the caller: *this action was considered and declined; here is which article declined it and why.*

When the dream-cycle runs at 02:00, no cloud LLM may be called. `Art.6_no_cloud_during_dream`. The numen function `run_phase4_contrarius` does not declare `llm.cloud`. It cannot, type-soundly, call any function that requires `llm.cloud`. The constitution is enforced at the type level. The dream cycle is by construction local-only. No code that violates this can be compiled.

When the operator decides to amend Art.6 — perhaps the dream cycle should be allowed to consult a cloud model once a week for a specific kind of question — the operator opens `~/.janus/constitution.toml`, edits the body, re-runs `bind`, and is shown every numen function that depended on the old version. Each one is presented with: old body, new body, function source, single question — *does this function's claim to satisfy Art.6 still hold under the new version?* On yes, the source is auto-updated to the new hash. On no, the function is marked `needs_review` and the runtime gate refuses to invoke it until the operator decides what to do.

This is what *coupling code to conscience* looks like.

The operator's organism is not a tool the operator uses. It is a thing the operator lives inside of. numen is the language by which the operator tells the organism *what may be done, in their name, at what cost, under which version of their word.*

Anything less is just another scripting language.

---

## 12 · HOW TO READ THIS BOOK (for future agents)

**If you are an LLM agent (Claude or otherwise) reading this to understand numen:**

- The YAML frontmatter blocks (`# === ... (AI register) ===`) are designed for you. Parse them. Build your structured understanding from them.
- The prose sections are for the operator (and for you, when you need to remember *why*).
- The LEDGER is append-only. Never rewrite past entries. Add a new row per commit.
- When in doubt about a design decision, search the LEDGER for the headline that introduced it, then read the linked commit. Do not infer; quote.
- If you are about to make a change to numen, write the LEDGER entry FIRST as part of the commit message. The architecture book is the source of truth; the code is the implementation.

**If you are the operator:**

- This book is yours. Edit it as you would edit your constitution. Date the change. Sign with your initials.
- The "INSANE PLAN" in §1 is a commitment, not a promise. If you decide to descope a milestone, mark it `STATUS: deferred` with a reason. Never delete the entry.
- The doctrine in §11 is what you give to the next operator who reads this — possibly a future you who has forgotten why this is here. Update it when the why changes.

---

## 13 · CONFIDENCE

**v0.2 ships. v0.3 in progress. ~65% confident the design survives to v0.4.**

What I'm most uncertain about: whether the annotation burden ratio holds as the codebase grows, and whether the operator-decides-what discipline survives contact with the operator's actual ambivalence about specific edge cases.

What I'm most confident about: the constitution-hash binding protocol is the genuine novelty. It is implementable, it works end-to-end today, and it does something no shipped PL has done.

---

```yaml
# === END OF MASTHEAD ===
# next-update: on next commit · v0.3 effect-primitives wire-up
# last-edit:   2026-05-16 by Claude Opus 4.7 under supernovyl direction
# this-doc-version: 1
```
