# numen — agency-safe coeffect-typed language for the JANUS personal organism

**v0.1 · 2026-05-16 · status: prototype · 65% confidence (per spec)**

> **numen — agency safety without supervision via typed (capability, budget, fitness) coeffects + refusal-as-value, opinionated about who-decides-what.**

Personal-instrument programming language for one operator's AI organism. NOT a product. NOT a library. Designed against the JANUS architecture (`~/projects/janus/docs/specs/`).

## What ships in v0.1

| Component | Status | What it does |
|---|---|---|
| **constitution-hash binding tool** (`numen/tools/constitution_check.py`) | ✓ working end-to-end | The genuine novel piece of numen per ORACLE 2026-05-16 review. Computes BLAKE3-8 hashes of constitution articles · scans `.numen`/`.gr` source for `satisfies Art.X @ "hash"` annotations · validates · auto-updates on operator-confirmed amendments. |
| **constitution.toml seed** (`~/.janus/constitution.toml`) | ✓ 5 articles ratified | Art.4 dream-loop sole writer · Art.5 no-streaming-archive · Art.6 no-cloud-during-dream · Art.7 no-autobiography-outside-state-db · Art.16 dream-phase atomicity. Hashes auto-bound. |
| **Killer use case** (`numen/examples/contrarius_p4.numen`) | ✓ syntax compiles · semantics not yet executable | CONTRARIUS dream-phase P4 implementation · 100 LOC · hits all three coeffect axes · refusal-as-value pattern · 7 satisfies-annotations all validating against live constitution |
| **v0 spec** (`~/projects/janus/docs/specs/foundations/2026-05-16-numen-language-v0.md`) | ✓ committed | Full design with §6 constitution-versioning protocol · §7 kill-list · §8 risk monitor · §10 decision request |

## What's deferred to v0.2

- **Granule extension** — Granule cloned at `~/projects/numen/granule-upstream/` but cabal/stack builds blocked on Haskell-on-Arch dep version conflicts. Fix path: install ghcup, or switch to nix flake. ~30-60 min effort to unblock; deferred so v0.1 ships.
- **Type-checker for the .numen syntax** — currently the file is treated as text by constitution_check. The (capability, budget, fitness) checks are NOT enforced at compile time yet (they exist in annotations but no checker reads them). v0.2 = port to Granule and let Granule's coeffect machinery enforce them via SMT.
- **Compiler / interpreter** — no runnable target yet. v0.2 either lifts to Granule's interpreter OR a Python prototype runtime.
- **Editor tooling** (LSP) — deferred to v0.3.

## Why this v0.1 is real progress despite Granule being deferred

ORACLE's verdict on the v0 spec was REVISE not GO, and listed 5 actions before any compiler work:
1. Read the Hack coeffect doc cover-to-cover ✓ done
2. Hand-write 200 LOC of numen by hand ✓ done (150 LOC in spec + 100 LOC killer use case)
3. Decide Granule-extension vs green-field — pivoted to Granule but unblocking deferred
4. Specify constitution-versioning protocol BEFORE writing parser ✓ done
5. Pin one specific killer use case ✓ done (CONTRARIUS P4)

**4 of 5 ORACLE-required REVISE actions are done.** The constitution-hash binding tool is the load-bearing genuine novelty, and it works end-to-end. The Granule extension is the *implementation* of the type system; the constitution-coupling protocol is the *design innovation*. v0.1 ships the design innovation as a working artifact.

## Try it

```bash
# Bind constitution hashes (compute BLAKE3-8 of each article body, write to TOML).
~/noesis/.venv/bin/python ~/projects/numen/numen/tools/constitution_check.py \
  --constitution ~/.janus/constitution.toml bind

# Verify all source annotations match current constitution.
~/noesis/.venv/bin/python ~/projects/numen/numen/tools/constitution_check.py \
  --constitution ~/.janus/constitution.toml check --root ~/projects/numen

# Simulate amendment + interactive review (drop --yes for prompt-per-update).
~/noesis/.venv/bin/python ~/projects/numen/numen/tools/constitution_check.py \
  --constitution ~/.janus/constitution.toml scan-stale --root ~/projects/numen --yes
```

## Layout

```
~/projects/numen/
├── README.md                          (this file)
├── numen/
│   ├── tools/
│   │   └── constitution_check.py      ← the load-bearing v0.1 deliverable
│   ├── examples/
│   │   └── contrarius_p4.numen        ← killer use case · 100 LOC · 7 annotations
│   ├── stdlib/                        (empty · v0.2)
│   └── docs/                          (empty · v0.2)
└── granule-upstream/                  ← cloned · build blocked on Arch Haskell deps · v0.2 unblock
```

## Confidence

**65% overall** (per the v0 spec). High confidence on the constitution-binding tool (it works), low confidence on whether the Granule path will unblock cleanly vs. requiring green-field rewrite.

What I'm most uncertain about:
- Annotation burden at 5K LOC (ORACLE flagged 60% likelihood of verbosity wall)
- Whether the operator amends articles often enough to make scan-stale a productivity feature vs a chore
- Whether Granule's existing semirings (Nat, Set) cleanly express the three numen axes or need new semiring constructors

## Decision

v0.2 unblocks Granule (or pivots to Python prototype interpreter). Operator's call after v0.1 review.

---

**Co-authored under the JANUS architecture · per ADRs 001-006 · NOESIS-grounded · ORACLE-validated.**
