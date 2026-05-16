#!/usr/bin/env bash
# numen bootstrap · single-shot setup for a fresh operator.
#
# Prerequisites (NOT installed by this script — they need operator decisions):
#   - Python 3.13+ in a venv (e.g. ~/noesis/.venv via uv)
#   - Ollama running on :11434 (for llm.local primitive)
#   - (Optional) NOESIS HTTP on :8000 (for kg_read primitive)
#
# Idempotent: safe to re-run.

set -u
NUMEN_REPO="$(cd "$(dirname "$0")" && pwd)"
VENV_PY="${NUMEN_VENV_PY:-$HOME/noesis/.venv/bin/python}"

echo "═══ numen bootstrap ═══"
echo "repo:   $NUMEN_REPO"
echo "python: $VENV_PY"
echo

# 1. Ensure ~/.janus exists with the seed constitution
if [ ! -f "$HOME/.janus/constitution.toml" ]; then
    echo "─── seeding ~/.janus/constitution.toml ───"
    mkdir -p "$HOME/.janus"
    # If the operator has a constitution elsewhere we leave it alone; otherwise
    # we copy the seed from this repo.
    if [ -f "$NUMEN_REPO/seed/constitution.toml" ]; then
        cp "$NUMEN_REPO/seed/constitution.toml" "$HOME/.janus/constitution.toml"
    else
        echo "  ⚠ no seed at $NUMEN_REPO/seed/constitution.toml · operator must hand-create"
        echo "    or copy from ~/.janus/constitution.toml in a sibling install"
    fi
fi

# 2. Python deps for the interpreter
echo "─── installing Python deps (tomli, tomli_w, blake3, httpx) ───"
if [ -x "$VENV_PY" ]; then
    "$VENV_PY" -m pip install --quiet tomli tomli_w blake3 httpx pymupdf 2>&1 | tail -3
else
    echo "  ⚠ venv python not found at $VENV_PY"
    echo "    set NUMEN_VENV_PY env var or create one with: uv venv ~/noesis/.venv"
    exit 1
fi

# 3. Bind constitution hashes (idempotent — only writes if a hash changed)
echo "─── binding constitution hashes ───"
"$VENV_PY" "$NUMEN_REPO/numen/tools/constitution_check.py" \
    --constitution "$HOME/.janus/constitution.toml" bind | head -10

# 4. Run smoke tests
echo "─── running smoke tests ───"
cd "$NUMEN_REPO" || exit 2
"$VENV_PY" -m numen.tests.test_smoke | tail -25
SUITE_EXIT="${PIPESTATUS[0]}"

# 5. Install systemd units (dream-loop) — does NOT enable
SYSD_USER="$HOME/.config/systemd/user"
if [ -d "$SYSD_USER" ]; then
    echo "─── systemd units present at $SYSD_USER ───"
    ls -la "$SYSD_USER"/numen-dream.* 2>/dev/null
    echo "  to enable nightly dream-cycle:"
    echo "    systemctl --user daemon-reload"
    echo "    systemctl --user enable --now numen-dream.timer"
else
    echo "  (no systemd user dir · dream-loop must be invoked manually)"
fi

echo
if [ "$SUITE_EXIT" -eq 0 ]; then
    echo "✓ bootstrap complete · numen interpreter ready"
    echo "  try:"
    echo "    $VENV_PY -m numen.interp.cli repl"
    echo "    $VENV_PY -m numen.interp.cli run $NUMEN_REPO/numen/examples/hello.numen"
else
    echo "✗ smoke tests failed · check stderr above"
    exit "$SUITE_EXIT"
fi
