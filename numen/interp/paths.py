"""numen filesystem layout — portable, env-overridable defaults.

numen keeps its organism state (constitution, staging logs, autobiography db,
dream artifacts, operator programs) under a single home directory. By default
that is ``~/.numen``, but every install can relocate it with the ``NUMEN_HOME``
environment variable. Nothing in the language hard-codes an operator-specific
path; the defaults below are the only source of truth.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Environment variable that overrides the numen home directory.
NUMEN_HOME_ENV = "NUMEN_HOME"

#: Default home directory when ``NUMEN_HOME`` is unset.
DEFAULT_NUMEN_HOME = Path.home() / ".numen"


def numen_home() -> Path:
    """Return the numen home directory (``$NUMEN_HOME`` or ``~/.numen``)."""
    override = os.environ.get(NUMEN_HOME_ENV)
    if override:
        return Path(override).expanduser()
    return DEFAULT_NUMEN_HOME


def constitution_path() -> Path:
    """Return the default constitution path under the numen home."""
    return numen_home() / "constitution.toml"


def staging_dir() -> Path:
    """Return the staging-log directory under the numen home."""
    return numen_home() / "staging"


def state_db_path() -> Path:
    """Return the autobiography sqlite db path under the numen home."""
    return numen_home() / "state.db"


def dream_dir() -> Path:
    """Return the dream-cycle artifact directory under the numen home."""
    return numen_home() / "dream"


def programs_dir() -> Path:
    """Return the operator-programs directory under the numen home."""
    return numen_home() / "programs"
