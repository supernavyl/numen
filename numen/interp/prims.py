"""numen runtime primitives — Python-backed implementations of effectful calls.

Each primitive declares a CoeffectTriple matching its `needs`/`costs`/`satisfies`
contract. The runtime gate checks the active context permits the primitive
before invoking it; if the constitution refuses (live hash mismatch, missing
capability, exceeded budget), the call returns Refused as a first-class value.

This is v0.3 — real services wired in. Network failures and Ollama timeouts
surface as Refused with diagnostic reason.
"""

from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from .coeffects import Budget, CapSet, CoeffectTriple, Fitness
from .paths import dream_dir, numen_home, staging_dir, state_db_path


# ─── default service endpoints ───

OLLAMA_BASE = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
NOESIS_BASE = os.environ.get("NOESIS_HOST", "http://localhost:8000")
DEFAULT_OLLAMA_TIMEOUT = 180.0
DEFAULT_NOESIS_TIMEOUT = 60.0


# ─── Refused (mirror of runtime.Refused so prims.py can return it standalone) ───


@dataclass(slots=True)
class Refused:
    rule: str
    reason: str
    caller: str = "numen-prim"
    ts: str = ""


def _refused(rule: str, reason: str) -> Refused:
    return Refused(rule=rule, reason=reason, ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"))


# ─── primitive table ───


@dataclass(slots=True)
class Primitive:
    name: str
    impl: Callable[..., Any]
    triple: CoeffectTriple


# Implementations ─────────────────────────────────────────────────────


def _prim_print(*args: Any) -> None:
    sys.stdout.write(" ".join(str(a) for a in args) + "\n")
    sys.stdout.flush()


def _prim_len(s: Any) -> int:
    return len(s)


def _prim_concat(a: Any, b: Any) -> str:
    return str(a) + str(b)


# v1.1 string primitives ────────────────────────────────────────────


def _prim_substr(s: Any, start: Any, end: Any) -> str | Refused:
    try:
        return str(s)[int(start) : int(end)]
    except (TypeError, ValueError) as e:
        return _refused("string.substr", f"bad args: {e}")


def _prim_char_at(s: Any, i: Any) -> str | Refused:
    try:
        text = str(s)
        idx = int(i)
        if idx < 0 or idx >= len(text):
            return _refused(
                "string.char_at", f"index {idx} out of bounds for len {len(text)}"
            )
        return text[idx]
    except (TypeError, ValueError) as e:
        return _refused("string.char_at", f"bad args: {e}")


def _prim_find_char(s: Any, c: Any, frm: Any = 0) -> int:
    """Return first index of c in s starting at frm, or -1 if not found."""
    try:
        return str(s).find(str(c), int(frm))
    except (TypeError, ValueError):
        return -1


def _prim_starts_with(s: Any, prefix: Any) -> bool:
    return str(s).startswith(str(prefix))


def _prim_is_digit(c: Any) -> bool:
    text = str(c)
    return len(text) == 1 and text.isdigit()


def _prim_is_alpha(c: Any) -> bool:
    text = str(c)
    return len(text) == 1 and text.isalpha()


# v1.1 list primitives ──────────────────────────────────────────────
# A numen List value is a Python list. The runtime evaluates list literals
# `[a, b, c]` to Python lists; primitives below operate on them.


def _prim_list_empty() -> list:
    return []


def _prim_push(lst: Any, item: Any) -> list:
    if not isinstance(lst, list):
        return [item]
    return lst + [item]


def _prim_head(lst: Any) -> Any:
    if not isinstance(lst, list) or not lst:
        return _refused("list.head", "head of empty list")
    return lst[0]


def _prim_tail(lst: Any) -> Any:
    if not isinstance(lst, list) or not lst:
        return _refused("list.tail", "tail of empty list")
    return lst[1:]


def _prim_is_empty(lst: Any) -> bool:
    if not isinstance(lst, list):
        return False
    return len(lst) == 0


def _prim_list_length(lst: Any) -> int:
    if not isinstance(lst, list):
        return 0
    return len(lst)


# v1.9 ergonomic primitives ────────────────────────────────────────
# Composable helpers so user numen can do real text/file analytics
# without round-tripping through Python. Each is pure where possible;
# the IO-touching ones declare proper caps in the PRIMITIVES table.


def _prim_lines(s: Any) -> list:
    """Split a string into a list of lines (strips trailing empty line)."""
    text = str(s)
    if text.endswith("\n"):
        text = text[:-1]
    if text == "":
        return []
    return text.split("\n")


def _prim_count_lines(s: Any) -> int:
    """Return number of \\n-delimited lines in a string."""
    text = str(s)
    if text == "":
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def _prim_count_substr(haystack: Any, needle: Any) -> int:
    """Return number of non-overlapping occurrences of needle in haystack."""
    return str(haystack).count(str(needle))


def _prim_recent_rows(workspace: Any, n: Any) -> str | Refused:
    """Read today's staging file for `workspace` · return last n lines as str.

    Convenience over fs_read + lines + tail. Path is fixed to
    {NUMEN_HOME}/staging/{workspace}-{today}.jsonl per the v0.9 staging contract.
    """
    import datetime as _dt

    try:
        count = int(n)
    except (TypeError, ValueError):
        return _refused("staging.recent_rows", f"non-integer n: {n!r}")
    if count < 0:
        return _refused("staging.recent_rows", f"negative n: {count}")
    today = _dt.date.today().isoformat()
    path = staging_dir() / f"{str(workspace)}-{today}.jsonl"
    if not path.exists():
        return _refused(
            "staging.recent_rows", f"no staging file for {workspace} today: {path}"
        )
    try:
        with path.open("r", encoding="utf-8") as f:
            all_lines = f.readlines()
        tail = all_lines[-count:] if count > 0 else []
        return "".join(tail)
    except OSError as e:
        return _refused("staging.recent_rows", f"read failed: {e}")


def _prim_format_date(dt: Any, fmt: Any) -> str | Refused:
    """Format a Datetime or Date constructor using a Python strftime string.

    Accepts %Y %m %d %H %M %S %w %a %b · whitelisted to avoid arbitrary
    code paths through the format string. Returns Refused if dt isn't a
    parseable Datetime/Date or fmt uses an unsupported directive.
    """
    import datetime as _dt
    import re as _re

    from .time_values import _extract_iso, _dt_from_iso

    iso = _extract_iso(dt)
    if iso is None:
        return _refused("time.format_date", f"not a Datetime/Date: {dt!r}")
    parsed = _dt_from_iso(iso)
    if parsed is None:
        # Date-only fallback (no time component)
        try:
            parsed = _dt.datetime.fromisoformat(iso)
        except ValueError:
            return _refused("time.format_date", f"unparseable iso: {iso!r}")
    allowed = {"Y", "m", "d", "H", "M", "S", "w", "a", "b", "j", "U"}
    fmt_s = str(fmt)
    for m in _re.finditer(r"%(.)", fmt_s):
        if m.group(1) not in allowed and m.group(1) != "%":
            return _refused(
                "time.format_date",
                f"unsupported format directive %{m.group(1)} · allowed: {sorted(allowed)}",
            )
    try:
        return parsed.strftime(fmt_s)
    except (ValueError, TypeError) as e:
        return _refused("time.format_date", f"strftime failed: {e}")


# Per-sensor proc.spawn primitives ──────────────────────────────────
# Each named sensor is its own primitive so the coeffect remains honest
# (no generic shell_capture that would defeat the cap system). All
# declare proc.spawn at registration time.


def _prim_notmuch_unread_count() -> Any:
    """Return notmuch's `tag:unread` count, or Refused if notmuch missing."""
    import shutil as _shutil
    import subprocess as _sub

    if _shutil.which("notmuch") is None:
        return _refused("notmuch.unread", "notmuch not on PATH")
    try:
        r = _sub.run(["notmuch", "count", "tag:unread"], capture_output=True, timeout=5)
        if r.returncode != 0:
            return _refused("notmuch.unread", f"notmuch exit {r.returncode}")
        return int(r.stdout.decode("utf-8", errors="replace").strip())
    except (_sub.SubprocessError, OSError, ValueError) as e:
        return _refused("notmuch.unread", f"notmuch failed: {e}")


def _prim_battery_percent() -> Any:
    """Return battery % as int via upower, or Refused if no battery / no upower."""
    import shutil as _shutil
    import subprocess as _sub
    import re as _re

    if _shutil.which("upower") is None:
        return _refused("upower.battery", "upower not on PATH")
    try:
        # Find first battery device
        r = _sub.run(["upower", "-e"], capture_output=True, timeout=3)
        if r.returncode != 0:
            return _refused("upower.battery", f"upower -e exit {r.returncode}")
        devices = r.stdout.decode("utf-8", errors="replace").splitlines()
        battery = next((d.strip() for d in devices if "BAT" in d), None)
        if battery is None:
            return _refused("upower.battery", "no BAT device found")
        r2 = _sub.run(["upower", "-i", battery], capture_output=True, timeout=3)
        if r2.returncode != 0:
            return _refused("upower.battery", f"upower -i exit {r2.returncode}")
        m = _re.search(
            r"percentage:\s+(\d+)%", r2.stdout.decode("utf-8", errors="replace")
        )
        if not m:
            return _refused("upower.battery", "could not parse percentage")
        return int(m.group(1))
    except (_sub.SubprocessError, OSError) as e:
        return _refused("upower.battery", f"upower failed: {e}")


def _prim_pacman_recent(hours: Any = 24) -> Any:
    """Return list of package names installed/upgraded in last `hours` per pacman log."""
    import datetime as _dt
    import re as _re

    log_path = Path("/var/log/pacman.log")
    if not log_path.exists():
        return _refused("pacman.recent", f"{log_path} not present")
    try:
        h = int(hours)
    except (TypeError, ValueError):
        return _refused("pacman.recent", f"non-integer hours: {hours!r}")
    cutoff = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=h)
    try:
        with log_path.open("r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except OSError as e:
        return _refused("pacman.recent", f"read failed: {e}")
    # log format: [YYYY-MM-DDTHH:MM:SS+ZZZZ] [ALPM] installed/upgraded pkg-name
    rx = _re.compile(
        r"\[(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4})\] \[ALPM\] "
        r"(installed|upgraded) ([^\s]+)"
    )
    out: list = []
    for m in rx.finditer(content):
        try:
            when = _dt.datetime.fromisoformat(m.group(1))
            if when < cutoff:
                continue
        except ValueError:
            continue
        out.append([m.group(2), m.group(3)])
    return out


def _prim_disk_free_pct(path: Any = "/") -> Any:
    """Return free disk percentage on the filesystem containing path."""
    import shutil as _shutil

    try:
        usage = _shutil.disk_usage(str(path))
        if usage.total == 0:
            return _refused("disk.free", f"zero total bytes at {path}")
        return int(100 * usage.free / usage.total)
    except OSError as e:
        return _refused("disk.free", f"{e}")


# v1.2 sensor + voice primitives ────────────────────────────────────


def _prim_clipboard_now() -> str | Refused:
    """Read the current clipboard contents · Wayland (wl-paste) or X11 (xclip)."""
    import shutil as _shutil
    import subprocess as _sub

    for cmd in (
        ["wl-paste", "--no-newline"],
        ["xclip", "-selection", "clipboard", "-o"],
    ):
        bin_name = cmd[0]
        if _shutil.which(bin_name) is None:
            continue
        try:
            r = _sub.run(cmd, capture_output=True, timeout=2)
            if r.returncode == 0:
                return r.stdout.decode("utf-8", errors="replace")
        except (_sub.SubprocessError, OSError) as e:
            return _refused("clipboard.read", f"{bin_name} failed: {e}")
    return _refused(
        "clipboard.read", "neither wl-paste nor xclip available · install one"
    )


def _prim_hypr_active_window() -> Any:
    """Return the active Hyprland window's class+title via hyprctl IPC."""
    import json as _json
    import shutil as _shutil
    import subprocess as _sub

    if _shutil.which("hyprctl") is None:
        return _refused(
            "hypr.active_window", "hyprctl not on PATH (Hyprland not running?)"
        )
    try:
        r = _sub.run(["hyprctl", "activewindow", "-j"], capture_output=True, timeout=2)
        if r.returncode != 0:
            return _refused("hypr.active_window", f"hyprctl exit {r.returncode}")
        data = _json.loads(r.stdout)
        # Return a compact dict-as-Constructor for pattern matching.
        from .runtime import Constructor

        return Constructor(
            name="Window",
            fields=(
                str(data.get("class", "")),
                str(data.get("title", "")),
                str(data.get("address", "")),
            ),
        )
    except (_sub.SubprocessError, OSError, _json.JSONDecodeError) as e:
        return _refused("hypr.active_window", f"hyprctl/parse failed: {e}")


def _prim_fs_watch_snapshot(path: Any) -> Any:
    """Return a list of (filename, mtime) tuples for files in `path`.

    Snapshot-based rather than streaming — numen primitives are synchronous
    and the dream-cycle pattern is poll-then-diff anyway. Use this with a
    prior snapshot to compute change deltas.
    """
    p = Path(str(path)).expanduser()
    if not p.exists() or not p.is_dir():
        return _refused("fs.watch", f"not a directory: {p}")
    out: list = []
    try:
        for entry in p.iterdir():
            try:
                st = entry.stat()
                out.append([entry.name, int(st.st_mtime)])
            except OSError:
                continue
        out.sort()
        return out
    except OSError as e:
        return _refused("fs.watch", f"scan failed: {e}")


def _prim_lora_train(corpus_path: Any, model: Any, rank: Any = 8) -> str | Refused:
    """v1.5 · LoRA fine-tune trigger · weekly-window stub.

    Per ADR-006 (dream-cycle compute budget), LoRA training happens in a
    weekly Saturday 22:00 → Sunday 14:00 window, not in nightly cycles.
    This primitive validates the trigger CONDITION (window + dataset)
    and Refuses with an explicit reason when the trigger isn't satisfied.

    A future v1.6 will wire to unsloth / TRL for real fine-tuning. v1.5
    ships the SHAPE: a primitive with the right cap + budget signature
    that operators can call from numen and pattern-match on the result.
    """
    import datetime as _dt
    from pathlib import Path as _Path

    # Validate window: must be Saturday 22:00 ≤ now < Sunday 14:00 local
    now = _dt.datetime.now()
    is_sat_evening = now.weekday() == 5 and now.hour >= 22
    is_sun_morning = now.weekday() == 6 and now.hour < 14
    if not (is_sat_evening or is_sun_morning):
        return _refused(
            "lora.train.window",
            "outside weekly LoRA window (Sat 22:00 → Sun 14:00). "
            "Per ADR-006, daily fine-tunes were rejected as dataset-insufficient. "
            "Reschedule via systemd timer or wait.",
        )
    # Validate dataset path
    cp = _Path(str(corpus_path)).expanduser()
    if not cp.exists():
        return _refused("lora.train.dataset", f"corpus not found: {cp}")
    return _refused(
        "lora.train.deferred",
        f"v1.5 ships the trigger shape · real fine-tune is v1.6 work · model={model} rank={rank} corpus={cp}",
    )


def _prim_whisper_listen(seconds: Any = 5) -> str | Refused:
    """Record audio for N seconds via parec, transcribe via whisper.

    Returns the transcribed text or Refused. Uses the local Whisper installation
    (verified at ~/ENTER/bin/whisper in the v1.2 toolchain audit). Audio is
    written to a temp wav file then transcribed; both files are cleaned up.

    NOTE: this primitive blocks for at least `seconds` seconds. Whisper
    transcription adds another 2-10s depending on model size.
    """
    import os as _os
    import shutil as _shutil
    import subprocess as _sub
    import tempfile as _tmp

    if _shutil.which("parec") is None:
        return _refused("voice.in", "parec not available (PulseAudio/PipeWire needed)")
    if _shutil.which("whisper") is None:
        return _refused("voice.in", "whisper CLI not on PATH")
    try:
        n_secs = max(1, int(seconds))
    except (TypeError, ValueError):
        n_secs = 5

    tmp_dir = Path(_tmp.mkdtemp(prefix="numen-voice-"))
    try:
        wav_path = tmp_dir / "in.wav"
        # parec → wav · 16 kHz mono signed-16 (Whisper-friendly)
        rec = _sub.run(
            [
                "parec",
                "--format=s16le",
                "--rate=16000",
                "--channels=1",
                "--file-format=wav",
                str(wav_path),
            ],
            timeout=n_secs + 2,
            capture_output=True,
        )
        # parec returns 137/143 (SIGKILL/SIGTERM) on timeout — we expect that
        if not wav_path.exists() or wav_path.stat().st_size < 1000:
            return _refused("voice.in", "audio capture produced no usable data")
        # whisper transcribe — base.en model is fast and adequate for short clips
        wh = _sub.run(
            [
                "whisper",
                str(wav_path),
                "--model",
                "base.en",
                "--output_format",
                "txt",
                "--output_dir",
                str(tmp_dir),
                "--language",
                "en",
                "--fp16",
                "False",
            ],
            timeout=120,
            capture_output=True,
        )
        txt_path = tmp_dir / "in.txt"
        if txt_path.exists():
            return txt_path.read_text(encoding="utf-8").strip()
        return _refused(
            "voice.in", f"whisper produced no txt · stderr: {wh.stderr.decode()[:200]}"
        )
    except (_sub.TimeoutExpired, OSError) as e:
        return _refused("voice.in", f"voice.listen failed: {e}")
    finally:
        try:
            _shutil.rmtree(tmp_dir, ignore_errors=True)
        except OSError:
            pass


def _prim_at(lst: Any, i: Any) -> Any:
    try:
        if not isinstance(lst, list):
            return _refused("list.at", "not a list")
        idx = int(i)
        if idx < 0 or idx >= len(lst):
            return _refused(
                "list.at", f"index {idx} out of bounds for length {len(lst)}"
            )
        return lst[idx]
    except (TypeError, ValueError) as e:
        return _refused("list.at", f"bad args: {e}")


def _prim_time_now() -> Any:
    """v0.6 · returns Datetime(iso) constructor, not a raw string."""
    from .time_values import prim_time_now

    return prim_time_now()


def _prim_fs_read(path: str) -> str | Refused:
    p = Path(str(path)).expanduser()
    if not p.exists():
        return _refused("fs.read", f"file not found: {p}")
    try:
        return p.read_text(encoding="utf-8")
    except OSError as e:
        return _refused("fs.read", f"read failed: {e}")


def _prim_fs_write(path: str, content: str) -> str | Refused:
    p = Path(str(path)).expanduser()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(content), encoding="utf-8")
        return str(p)
    except OSError as e:
        return _refused("fs.write", f"write failed: {e}")


def _prim_fs_exists(path: str) -> bool:
    return Path(str(path)).expanduser().exists()


def _prim_kg_read(question: str, max_depth: int = 1) -> str | Refused:
    """Ask NOESIS — RAG-augmented synthesis via POST /v1/chat.

    NOTE: NOESIS chat does retrieval + cloud-LLM synthesis. This primitive
    therefore implicitly uses BOTH kg.read AND llm.cloud caps. The declared
    coeffect triple in PRIMITIVES reflects that. Pure retrieval-without-
    synthesis is not exposed via HTTP; only via MCP. v0.4 will add a
    `kg_retrieve` primitive once NOESIS exposes one.
    """
    try:
        r = httpx.post(
            f"{NOESIS_BASE}/v1/chat",
            json={
                "question": str(question),
                "max_depth": int(max_depth),
                "require_sandbox": False,
            },
            timeout=DEFAULT_NOESIS_TIMEOUT,
        )
        if r.status_code != 200:
            return _refused("kg.read", f"NOESIS HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        return str(data.get("answer", "")).strip()
    except (httpx.HTTPError, ValueError) as e:
        return _refused("kg.read", f"NOESIS query failed: {type(e).__name__}: {e}")


def _prim_llm_local(model: str, prompt: str, max_tokens: int = 1024) -> str | Refused:
    """Call Ollama generate endpoint. Returns response text or Refused.

    `think: False` at the API top level (Ollama 0.3+) disables Qwen3-family
    visible reasoning · the `/no_think` prompt prefix the dream-loop has been
    relying on is the older Qwen-specific token that does NOT reliably
    suppress thinking on abliterated variants — the response field comes back
    empty while the model burns the token budget inside the separate
    `thinking` field. Verified 2026-05-17 against huihui_ai/qwen3.5-abliterated:27b.

    Fallback path: if `response` is still empty for non-Qwen3 thinking models,
    return the `thinking` content prefixed with a tag so the operator sees
    something rather than nothing.
    """
    try:
        r = httpx.post(
            f"{OLLAMA_BASE}/api/generate",
            json={
                "model": str(model),
                "prompt": str(prompt),
                "stream": False,
                "think": False,  # disables Qwen3 reasoning mode at the API level
                "keep_alive": "5m",
                "options": {"temperature": 0.4, "num_predict": int(max_tokens)},
            },
            timeout=DEFAULT_OLLAMA_TIMEOUT,
        )
        if r.status_code != 200:
            return _refused("llm.local", f"Ollama HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        response = str(data.get("response", "")).strip()
        if response:
            return response
        thinking = str(data.get("thinking", "")).strip()
        if thinking:
            return f"[thinking-only · response empty · done_reason={data.get('done_reason')}]\n{thinking}"
        return ""
    except (httpx.HTTPError, ValueError) as e:
        return _refused("llm.local", f"Ollama call failed: {type(e).__name__}: {e}")


def _prim_llm_cloud(prompt: str, max_tokens: int = 1024) -> str | Refused:
    """Call Anthropic API. Returns response text or Refused.

    Reads CLAUDE_API_KEY or ANTHROPIC_API_KEY from env. If neither is set,
    returns Refused (the operator can wire this via claude-vault later).
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_API_KEY")
    if not api_key:
        return _refused(
            "llm.cloud",
            "no ANTHROPIC_API_KEY in env — operator must `claude-vault get ANTHROPIC_API_KEY` first",
        )
    try:
        r = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-6",
                "max_tokens": int(max_tokens),
                "messages": [{"role": "user", "content": str(prompt)}],
            },
            timeout=DEFAULT_OLLAMA_TIMEOUT,
        )
        if r.status_code != 200:
            return _refused(
                "llm.cloud", f"Anthropic HTTP {r.status_code}: {r.text[:200]}"
            )
        data = r.json()
        content = data.get("content") or []
        if content and isinstance(content[0], dict):
            return str(content[0].get("text", "")).strip()
        return ""
    except (httpx.HTTPError, ValueError) as e:
        return _refused("llm.cloud", f"Anthropic call failed: {type(e).__name__}: {e}")


# ─── declared coeffect triples per primitive ───
#
# These are the contracts the runtime gate enforces. A primitive with cap
# `fs.write` cannot be invoked from a function context that lacks `fs.write`
# (or a supertype like `fs` or `io`).


def _triple(
    *,
    caps: tuple[str, ...] = (),
    budget: dict[str, int] | None = None,
    fitness: tuple[tuple[str, str], ...] = (),
) -> CoeffectTriple:
    return CoeffectTriple(
        caps=CapSet.of(*caps),
        budget=Budget(budget or {}),
        fitness=Fitness.of(*fitness),
    )


def _prim_noesis_append(workspace: str, text: str) -> str | Refused:
    """v0.9 · append a staging-log entry under {NUMEN_HOME}/staging/<workspace>-{date}.jsonl.

    This is the kg.write primitive. Per ADR-004, staging logs are the ONLY
    daytime writes; promotion to the permanent knowledge graph happens at
    dream-cycle P2. The primitive only handles the append; promotion is a
    separate primitive that the dream-loop invokes.
    """
    import datetime as _dt
    import json as _json

    date = _dt.date.today().isoformat()
    staging = staging_dir()
    try:
        staging.mkdir(parents=True, exist_ok=True)
        target = staging / f"{workspace}-{date}.jsonl"
        record = {
            "ts": _dt.datetime.now(_dt.timezone.utc).isoformat(),
            "workspace": str(workspace),
            "text": str(text),
        }
        with target.open("a", encoding="utf-8") as f:
            f.write(_json.dumps(record, ensure_ascii=False) + "\n")
        return str(target)
    except OSError as e:
        return _refused("kg.write", f"staging append failed: {e}")


def _prim_autobiography_append(entry: str) -> str | Refused:
    """v0.9 · append to {NUMEN_HOME}/state.db autobiography table.

    Implements Art.7 (no autobiography outside state.db) by ALWAYS writing
    only to the canonical path. The path is fixed by the numen home layout,
    not parameterizable.
    """
    import datetime as _dt
    import sqlite3 as _sqlite

    db_path = state_db_path()
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = _sqlite.connect(str(db_path))
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS autobiography "
                "(ts TEXT NOT NULL, entry TEXT NOT NULL)"
            )
            ts = _dt.datetime.now(_dt.timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO autobiography (ts, entry) VALUES (?, ?)",
                (ts, str(entry)),
            )
            conn.commit()
        finally:
            conn.close()
        return str(db_path)
    except (OSError, _sqlite.Error) as e:
        return _refused("autobiography.append", f"autobiography write failed: {e}")


def _prim_phase_commit(date: str, phase: str, content: str) -> str | Refused:
    """v0.9 · ADR-004 WAL-discipline: write to {phase}.tmp/ then rename.

    Implements the atomic phase commit per ADR-004. Each dream-cycle phase
    calls this to land its output. Idempotent re-run is supported because
    the .tmp/ stage is always recreatable; only the final rename is atomic.
    """
    import shutil as _shutil

    day_dir = dream_dir() / str(date)
    tmp_dir = day_dir / f"{phase}.tmp"
    committed_dir = day_dir / f"{phase}.committed"
    try:
        if committed_dir.exists():
            # Already committed today · idempotent re-run is a no-op
            return str(committed_dir)
        tmp_dir.mkdir(parents=True, exist_ok=True)
        (tmp_dir / "output.md").write_text(str(content), encoding="utf-8")
        # Append a WAL entry · prior phases' WAL must already exist
        wal_path = day_dir / "wal.jsonl"
        import json as _json
        import datetime as _dt

        with wal_path.open("a", encoding="utf-8") as f:
            f.write(
                _json.dumps(
                    {
                        "ts": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                        "phase": str(phase),
                        "action": "tmp_written",
                    }
                )
                + "\n"
            )
        # Atomic rename
        _shutil.move(str(tmp_dir), str(committed_dir))
        with wal_path.open("a", encoding="utf-8") as f:
            f.write(
                _json.dumps(
                    {
                        "ts": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                        "phase": str(phase),
                        "action": "committed",
                    }
                )
                + "\n"
            )
        return str(committed_dir)
    except OSError as e:
        return _refused("dream.phase_commit", f"phase commit failed: {e}")


def _prim_maven_verify(claim: str, ctx: str, tmax: int = 3) -> str | Refused:
    """MAVEN adversarial verification loop · subprocesses to maven.cli.

    Per HARMONY Day-5 integration: replaces single-agent CONTRARIUS at dream
    Phase P4 with the MAVEN Skeptic-Responder-Researcher-Judge loop
    (arxiv 2605.07646). Local-only — `Art.6_no_cloud_during_dream` forbids
    cloud LLM calls in the 02:00-06:30 window, so the cloud-judge flag is
    intentionally NOT exposed here and the subprocess never receives --cloud.

    Returns the MAVEN verdict text (stdout of `python -m maven.cli run`) or
    Refused on subprocess failure / non-completion.
    """
    import os as _os
    import subprocess as _sub
    import sys as _sys

    # The verifier runs in its own interpreter. Default to the current Python;
    # override with NUMEN_VERIFIER_PYTHON to point at a dedicated venv.
    venv_py = Path(
        _os.environ.get("NUMEN_VERIFIER_PYTHON", _sys.executable)
    ).expanduser()
    runtime = numen_home() / "runtime"
    if not venv_py.exists():
        return _refused("maven.verify", f"verifier python not found at {venv_py}")
    if not (runtime / "maven").exists():
        return _refused("maven.verify", f"maven runtime not found at {runtime}/maven")

    cmd = [
        str(venv_py),
        "-m",
        "maven.cli",
        "run",
        str(claim),
        "--ctx",
        str(ctx),
        "--tmax",
        str(int(tmax)),
    ]
    env = {**_os.environ, "PYTHONPATH": str(runtime)}
    try:
        r = _sub.run(cmd, capture_output=True, text=True, timeout=1800, env=env)
        # cli.py exit 0 = ACCEPTED/FAST_PATH · exit 1 = EXHAUSTED · both valid completions
        if r.returncode not in (0, 1):
            return _refused(
                "maven.verify",
                f"maven exit {r.returncode}: {r.stderr.strip()[:200]}",
            )
        return r.stdout.strip() or "(maven returned empty stdout)"
    except _sub.TimeoutExpired:
        return _refused("maven.verify", "maven timeout >30 min")
    except (_sub.SubprocessError, OSError) as e:
        return _refused("maven.verify", f"subprocess failed: {type(e).__name__}: {e}")


def _prim_is_refused(x: Any) -> bool:
    """True iff x is a Refused (the Python dataclass) OR Constructor('Refused', ...)."""
    from .runtime import Constructor

    if isinstance(x, Refused):
        return True
    if isinstance(x, Constructor) and x.name == "Refused":
        return True
    return False


def _prim_or_else(maybe: Any, fallback: Any) -> Any:
    """If maybe is Refused (raw or Constructor), return fallback; else return maybe."""
    if _prim_is_refused(maybe):
        return fallback
    return maybe


def _prim_reason_of(x: Any) -> str:
    """Extract the reason string from a Refused. Returns '' for non-Refused."""
    from .runtime import Constructor

    if isinstance(x, Refused):
        return str(x.reason)
    if isinstance(x, Constructor) and x.name == "Refused" and x.fields:
        inner = x.fields[0]
        if isinstance(inner, Refused):
            return str(inner.reason)
    return ""


def _prim_rule_of(x: Any) -> str:
    """Extract the rule string from a Refused. Returns '' for non-Refused."""
    from .runtime import Constructor

    if isinstance(x, Refused):
        return str(x.rule)
    if isinstance(x, Constructor) and x.name == "Refused" and x.fields:
        inner = x.fields[0]
        if isinstance(inner, Refused):
            return str(inner.rule)
    return ""


def _time_prims() -> dict[str, "Primitive"]:
    """v0.6 time-typed primitives. Imported lazily to avoid circular deps."""
    from .time_values import (
        prim_after,
        prim_before,
        prim_days_ago,
        prim_hours_ago,
        prim_iso,
        prim_parse_dt,
        prim_today,
        prim_weeks_ago,
    )

    return {
        "today": Primitive("today", lambda: prim_today(), _triple()),
        "days_ago": Primitive("days_ago", lambda n: prim_days_ago(n), _triple()),
        "hours_ago": Primitive("hours_ago", lambda n: prim_hours_ago(n), _triple()),
        "weeks_ago": Primitive("weeks_ago", lambda n: prim_weeks_ago(n), _triple()),
        "before": Primitive("before", lambda dt, dur: prim_before(dt, dur), _triple()),
        "after": Primitive("after", lambda dt, dur: prim_after(dt, dur), _triple()),
        "parse_dt": Primitive("parse_dt", lambda s: prim_parse_dt(s), _triple()),
        "iso": Primitive("iso", lambda dt: prim_iso(dt), _triple()),
    }


PRIMITIVES: dict[str, Primitive] = {
    "print": Primitive("print", _prim_print, _triple()),
    "len": Primitive("len", _prim_len, _triple()),
    "concat": Primitive("concat", _prim_concat, _triple()),
    "time_now": Primitive("time_now", _prim_time_now, _triple()),
    "fs_read": Primitive(
        "fs_read", _prim_fs_read, _triple(caps=("fs.read",), budget={"gpu_seconds": 0})
    ),
    "fs_write": Primitive(
        "fs_write",
        _prim_fs_write,
        _triple(caps=("fs.write",), budget={"gpu_seconds": 0}),
    ),
    "fs_exists": Primitive("fs_exists", _prim_fs_exists, _triple(caps=("fs.read",))),
    "kg_read": Primitive(
        "kg_read",
        _prim_kg_read,
        _triple(
            caps=("kg.read", "llm.cloud"),
            budget={"gpu_seconds": 30, "cloud_tokens": 2000},
        ),
    ),
    "llm_local": Primitive(
        "llm_local",
        _prim_llm_local,
        _triple(caps=("llm.local",), budget={"gpu_seconds": 180}),
    ),
    "llm_cloud": Primitive(
        "llm_cloud",
        _prim_llm_cloud,
        _triple(caps=("llm.cloud",), budget={"cloud_tokens": 4000}),
    ),
    **_time_prims(),
    # v0.7 stdlib helpers · pure, no caps required. The is_refused/or_else
    # functions DO NOT short-circuit on Refused args (they need to see them).
    # Implemented as Primitives but bypass the Refused-propagation gate
    # because they need to introspect Refused values directly.
    "is_refused": Primitive("is_refused", _prim_is_refused, _triple()),
    "or_else": Primitive("or_else", _prim_or_else, _triple()),
    "reason_of": Primitive("reason_of", _prim_reason_of, _triple()),
    "rule_of": Primitive("rule_of", _prim_rule_of, _triple()),
    # v0.9 organism-write primitives · staging logs · autobiography · WAL phase commits.
    "noesis_append": Primitive(
        "noesis_append",
        _prim_noesis_append,
        _triple(caps=("kg.write",), budget={"gpu_seconds": 1}),
    ),
    "autobiography_append": Primitive(
        "autobiography_append",
        _prim_autobiography_append,
        _triple(caps=("fs.write",), budget={"gpu_seconds": 1}),
    ),
    "phase_commit": Primitive(
        "phase_commit",
        _prim_phase_commit,
        _triple(caps=("fs.write",), budget={"gpu_seconds": 1}),
    ),
    "maven_verify": Primitive(
        "maven_verify",
        _prim_maven_verify,
        _triple(
            caps=("llm.local", "proc.spawn", "fs.write", "kg.read"),
            budget={"gpu_seconds": 1800},
        ),
    ),
    # v1.1 string primitives · pure, no caps.
    "substr": Primitive("substr", _prim_substr, _triple()),
    "char_at": Primitive("char_at", _prim_char_at, _triple()),
    "find_char": Primitive("find_char", _prim_find_char, _triple()),
    "starts_with": Primitive("starts_with", _prim_starts_with, _triple()),
    "is_digit": Primitive("is_digit", _prim_is_digit, _triple()),
    "is_alpha": Primitive("is_alpha", _prim_is_alpha, _triple()),
    # v1.1 list primitives · pure.
    "list_empty": Primitive("list_empty", _prim_list_empty, _triple()),
    "push": Primitive("push", _prim_push, _triple()),
    "head": Primitive("head", _prim_head, _triple()),
    "tail": Primitive("tail", _prim_tail, _triple()),
    "is_empty": Primitive("is_empty", _prim_is_empty, _triple()),
    "list_length": Primitive("list_length", _prim_list_length, _triple()),
    "at": Primitive("at", _prim_at, _triple()),
    # v1.2 sensor + voice primitives. Each declares the appropriate cap; the
    # constitution gate enforces them. voice.in budgets gpu_seconds because
    # Whisper transcription burns GPU even though parec capture itself doesn't.
    "clipboard_now": Primitive(
        "clipboard_now",
        _prim_clipboard_now,
        _triple(caps=("fs.read",)),  # clipboard reads count as fs.read scope
    ),
    "hypr_active_window": Primitive(
        "hypr_active_window",
        _prim_hypr_active_window,
        _triple(caps=("proc.spawn",)),  # hyprctl is a subprocess
    ),
    "fs_watch_snapshot": Primitive(
        "fs_watch_snapshot",
        _prim_fs_watch_snapshot,
        _triple(caps=("fs.read",)),
    ),
    "whisper_listen": Primitive(
        "whisper_listen",
        _prim_whisper_listen,
        _triple(caps=("voice.in",), budget={"gpu_seconds": 30}),
    ),
    "lora_train": Primitive(
        "lora_train",
        _prim_lora_train,
        _triple(caps=("llm.local",), budget={"gpu_seconds": 14400}),  # 4-hour window
    ),
    # v1.9 ergonomic primitives ────────────────────────────────────
    "lines": Primitive("lines", _prim_lines, _triple()),
    "count_lines": Primitive("count_lines", _prim_count_lines, _triple()),
    "count_substr": Primitive("count_substr", _prim_count_substr, _triple()),
    "recent_rows": Primitive(
        "recent_rows", _prim_recent_rows, _triple(caps=("fs.read",))
    ),
    "format_date": Primitive("format_date", _prim_format_date, _triple()),
    # v1.9 per-sensor proc.spawn primitives ────────────────────────
    "notmuch_unread_count": Primitive(
        "notmuch_unread_count",
        _prim_notmuch_unread_count,
        _triple(caps=("proc.spawn",), budget={"gpu_seconds": 1}),
    ),
    "battery_percent": Primitive(
        "battery_percent",
        _prim_battery_percent,
        _triple(caps=("proc.spawn",), budget={"gpu_seconds": 1}),
    ),
    "pacman_recent": Primitive(
        "pacman_recent",
        _prim_pacman_recent,
        _triple(caps=("fs.read",)),
    ),
    "disk_free_pct": Primitive(
        "disk_free_pct",
        _prim_disk_free_pct,
        _triple(caps=("fs.read",)),
    ),
}

# Primitives that must NOT short-circuit on Refused arguments.
# These primitives' whole purpose is to introspect Refused values.
INTROSPECTIVE_PRIMITIVES: frozenset[str] = frozenset(
    {"is_refused", "or_else", "reason_of", "rule_of"}
)


# Compatibility export for runtime.py — it imports PRIMITIVES.
__all__ = ["PRIMITIVES", "Primitive", "Refused"]
