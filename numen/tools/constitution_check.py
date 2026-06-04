"""numen constitution-hash-binding tool.

The genuine novel piece of numen (per ORACLE finding #5, ~65% conf) is making
the third coeffect axis the actual JANUS Constitution articles, where the
compiler can be re-typechecked when articles get revised.

This tool implements that protocol:

1. Reads the live constitution at ~/.janus/constitution.toml
2. Computes BLAKE3 hash (truncated to 8 hex chars) of each article body
3. Scans numen .gr source files for `satisfies Art.X @ "hash"` annotations
4. Three operations:
     - bind:   compute hashes from constitution, write back to constitution.toml `hash` fields
     - check:  verify all numen source annotations match current constitution hashes
     - scan-stale:  find functions whose declared @hash no longer matches; present operator
                    review prompt; on yes, update annotation to new hash

Usage:
    numen-constitution-check bind
    numen-constitution-check check [--root ~/projects/numen]
    numen-constitution-check scan-stale [--root ~/projects/numen]
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import tomli
import tomli_w
from blake3 import blake3  # pip install blake3

CONSTITUTION_PATH = Path.home() / ".janus" / "constitution.toml"

# Hash width is owned by the checker (single source of truth). Mirror it here in
# HEX chars so this tool and the checker can never drift apart.
from numen.interp.checker import HASH_BYTES

HASH_HEX = HASH_BYTES * 2  # blake3 hex chars = 2× byte length


@dataclass(slots=True)
class Article:
    id: str
    version: int
    body: str
    hash_declared: str

    @property
    def hash_live(self) -> str:
        """Compute hash from current body."""
        return blake3(self.body.encode("utf-8")).hexdigest(length=HASH_BYTES)


@dataclass(slots=True)
class Annotation:
    """A `satisfies Art.X @ "hash"` annotation found in source."""

    file: Path
    line: int
    article_id: str
    declared_hash: str
    raw_match: str


# Match: satisfies Art.X_some_name @ "hash" or satisfies ... & Art.Y @ "hash"
# Captures: article_id, declared_hash
ANNOTATION_RE = re.compile(
    r'(Art\.[A-Za-z0-9][A-Za-z0-9_]*)\s*@\s*"([0-9a-fA-F]{4,64})"'
)


def load_constitution(path: Path = CONSTITUTION_PATH) -> dict[str, Article]:
    if not path.exists():
        sys.exit(f"constitution not found at {path}")
    with path.open("rb") as f:
        data = tomli.load(f)
    out: dict[str, Article] = {}
    # TOML treats `[Art.4_xxx]` as nested: Art is a table, 4_xxx is a sub-table.
    # We accept either flat top-level "Art.X" keys (rare) or nested under "Art".
    art_table = data.get("Art", {}) if isinstance(data.get("Art"), dict) else {}
    for sub_key, val in art_table.items():
        if not isinstance(val, dict):
            continue
        full_id = f"Art.{sub_key}"
        out[full_id] = Article(
            id=full_id,
            version=int(val.get("version", 1)),
            body=val.get("body", ""),
            hash_declared=val.get("hash", ""),
        )
    # Also accept flat keys for back-compat
    for key, val in data.items():
        if not (
            isinstance(key, str) and key.startswith("Art.") and isinstance(val, dict)
        ):
            continue
        if key in out:
            continue
        out[key] = Article(
            id=key,
            version=int(val.get("version", 1)),
            body=val.get("body", ""),
            hash_declared=val.get("hash", ""),
        )
    return out


def cmd_bind(args: argparse.Namespace) -> int:
    """Compute live hashes for every article and write them back to the TOML."""
    path = Path(args.constitution).expanduser()
    with path.open("rb") as f:
        data = tomli.load(f)

    changed = 0
    n_articles = 0
    # Iterate both nested (data["Art"][sub_key]) and flat (data["Art.X"]) shapes
    article_targets: list[tuple[str, dict]] = []
    if isinstance(data.get("Art"), dict):
        for sub_key, val in data["Art"].items():
            if isinstance(val, dict):
                article_targets.append((f"Art.{sub_key}", val))
    for key, val in data.items():
        if isinstance(key, str) and key.startswith("Art.") and isinstance(val, dict):
            article_targets.append((key, val))

    for full_id, val in article_targets:
        n_articles += 1
        body = val.get("body", "")
        live = blake3(body.encode("utf-8")).hexdigest(length=HASH_BYTES)
        prior = val.get("hash", "")
        if prior != live:
            val["hash"] = live
            changed += 1
            print(f"  ✓ {full_id}  {prior or '(none)'} → {live}")
        else:
            print(f"  ⊙ {key}  {live}")

    if changed:
        with path.open("wb") as f:
            tomli_w.dump(data, f)
        print(f"\n{changed} of {n_articles} article hash(es) updated in {path}")
    else:
        print(f"\nAll {n_articles} article hashes already current.")
    return 0


def find_annotations(
    root: Path, exts: tuple[str, ...] = (".gr", ".numen")
) -> list[Annotation]:
    """Walk root directory, scan source files for satisfies-annotations."""
    annotations: list[Annotation] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix not in exts:
            continue
        try:
            for line_no, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), 1
            ):
                for match in ANNOTATION_RE.finditer(line):
                    annotations.append(
                        Annotation(
                            file=path,
                            line=line_no,
                            article_id=match.group(1),
                            declared_hash=match.group(2).lower(),
                            raw_match=match.group(0),
                        )
                    )
        except (OSError, UnicodeDecodeError):
            continue
    return annotations


def cmd_check(args: argparse.Namespace) -> int:
    """Verify that every annotation matches the live constitution. Exit 1 on mismatch."""
    constitution = load_constitution(Path(args.constitution).expanduser())
    annotations = find_annotations(Path(args.root).expanduser())
    if not annotations:
        print("no satisfies-annotations found")
        return 0

    n_ok = 0
    n_stale = 0
    n_unknown = 0
    for a in annotations:
        article = constitution.get(a.article_id)
        if article is None:
            print(f"  ✗ {a.file}:{a.line}  unknown article {a.article_id}")
            n_unknown += 1
            continue
        live = article.hash_live
        if a.declared_hash == live:
            n_ok += 1
            if args.verbose:
                print(f"  ⊙ {a.file}:{a.line}  {a.article_id} @ {a.declared_hash}")
        else:
            print(
                f"  ✗ {a.file}:{a.line}  {a.article_id} @ {a.declared_hash} STALE (live={live})"
            )
            n_stale += 1

    print(f"\n{n_ok} ok · {n_stale} stale · {n_unknown} unknown article")
    return 1 if (n_stale + n_unknown) > 0 else 0


def cmd_scan_stale(args: argparse.Namespace) -> int:
    """Interactive: find stale annotations, prompt operator review, update on yes."""
    constitution = load_constitution(Path(args.constitution).expanduser())
    annotations = find_annotations(Path(args.root).expanduser())
    stale = [
        a
        for a in annotations
        if (article := constitution.get(a.article_id)) is not None
        and a.declared_hash != article.hash_live
    ]

    if not stale:
        print("no stale annotations.")
        return 0

    print(f"{len(stale)} stale annotation(s) found:\n")
    updates: dict[Path, list[Annotation]] = {}

    for a in stale:
        article = constitution[a.article_id]
        print(f"\n─── {a.file}:{a.line} ───")
        print(f"  article: {a.article_id}")
        print(f"  declared hash: {a.declared_hash}  (compile-time)")
        print(f"  live hash:     {article.hash_live}  (current constitution)")
        print(
            f"  body now:      {article.body.strip()[:200]}…"
            if len(article.body) > 200
            else f"  body now:      {article.body.strip()}"
        )
        print()
        if args.yes:
            decision = "y"
        else:
            decision = (
                input(f"  Function still satisfies new {a.article_id}? [y/N/q] ")
                .strip()
                .lower()
            )
        if decision == "q":
            print("\nquit by operator.")
            return 2
        if decision == "y":
            updates.setdefault(a.file, []).append(a)
            print(f"  → will update {a.declared_hash} → {article.hash_live}")
        else:
            print(f"  → marked needs_review (no in-place update)")

    # Apply updates
    for file, file_annotations in updates.items():
        text = file.read_text(encoding="utf-8")
        for a in file_annotations:
            article = constitution[a.article_id]
            old_match = a.raw_match
            new_match = re.sub(
                r'@\s*"[0-9a-fA-F]+"',
                f'@ "{article.hash_live}"',
                old_match,
            )
            text = text.replace(old_match, new_match)
        file.write_text(text, encoding="utf-8")
        print(f"\n  wrote {len(file_annotations)} update(s) to {file}")

    return 0


def main() -> None:
    p = argparse.ArgumentParser(description="numen constitution-hash binding tool")
    p.add_argument(
        "--constitution",
        default=str(CONSTITUTION_PATH),
        help=f"path to constitution.toml (default {CONSTITUTION_PATH})",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_bind = sub.add_parser(
        "bind", help="compute live hashes for all articles, write back to TOML"
    )
    p_bind.set_defaults(func=cmd_bind)

    p_check = sub.add_parser(
        "check", help="verify all source annotations match constitution"
    )
    p_check.add_argument("--root", default=str(Path.home() / "projects/numen"))
    p_check.add_argument("--verbose", "-v", action="store_true")
    p_check.set_defaults(func=cmd_check)

    p_scan = sub.add_parser(
        "scan-stale", help="interactive update of stale annotations"
    )
    p_scan.add_argument("--root", default=str(Path.home() / "projects/numen"))
    p_scan.add_argument(
        "--yes", "-y", action="store_true", help="auto-accept all updates"
    )
    p_scan.set_defaults(func=cmd_scan_stale)

    args = p.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
