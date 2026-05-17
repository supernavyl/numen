"""numen time values — first-class temporal types.

v0.6 introduces three temporal types as built-in constructors:

  Datetime(iso_string)    — a point in time, ISO-8601 representation
  Date(iso_date_string)   — a calendar day (no time component)
  Duration(seconds)       — a time interval, normalized to seconds

These are real Constructor values (per v0.4 sum-type machinery), so they
pattern-match cleanly:

  match time_now() {
    Datetime(s) => log(s),
    _           => log("clock unavailable")
  }

Time-typed primitives that REPLACE the v0.3 string-returning versions:
  time_now      → Datetime(iso)
  today         → Date(yyyy-mm-dd)
  days_ago      → Duration(seconds)
  hours_ago     → Duration(seconds)
  weeks_ago     → Duration(seconds)
  before        → Datetime(iso)  (datetime - duration)
  after         → Datetime(iso)  (datetime + duration)
  parse_dt      → Datetime | Refused (parse ISO string)
  iso           → String (datetime → iso)

The Refused short-circuit propagation from v0.3 still applies — a bad
input bubbles up cleanly.
"""

from __future__ import annotations

import datetime
import time
from dataclasses import dataclass
from typing import Any

# Use the runtime's Constructor type for full pattern-match compatibility.
# Imported lazily to avoid circular import at module load.


def _ctor(name: str, *fields: Any) -> Any:
    from .runtime import Constructor  # late binding · avoids cycle

    return Constructor(name=name, fields=tuple(fields))


def _refused(rule: str, reason: str) -> Any:
    from .prims import _refused as base_refused

    return base_refused(rule, reason)


# ─── helpers · raw datetimes inside the Constructors ───


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _now_dt() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).astimezone()


def _dt_from_iso(s: str) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(s))
    except ValueError:
        return None


def _extract_iso(ctor_val: Any) -> str | None:
    """If `ctor_val` is a Constructor("Datetime", iso) or ("Date", iso), return iso."""
    from .runtime import Constructor

    if (
        isinstance(ctor_val, Constructor)
        and ctor_val.name in ("Datetime", "Date")
        and ctor_val.fields
    ):
        return str(ctor_val.fields[0])
    if isinstance(ctor_val, str):
        return ctor_val
    return None


def _extract_seconds(ctor_val: Any) -> int | None:
    """If `ctor_val` is a Constructor("Duration", seconds), return seconds."""
    from .runtime import Constructor

    if (
        isinstance(ctor_val, Constructor)
        and ctor_val.name == "Duration"
        and ctor_val.fields
    ):
        try:
            return int(ctor_val.fields[0])
        except (TypeError, ValueError):
            return None
    if isinstance(ctor_val, int):
        return ctor_val
    return None


# ─── primitive implementations ───


def prim_time_now() -> Any:
    return _ctor("Datetime", _now_iso())


def prim_today() -> Any:
    return _ctor("Date", datetime.date.today().isoformat())


def prim_days_ago(n: Any) -> Any:
    try:
        return _ctor("Duration", int(n) * 86400)
    except (TypeError, ValueError):
        return _refused("time.days_ago", f"non-integer arg: {n!r}")


def prim_hours_ago(n: Any) -> Any:
    try:
        return _ctor("Duration", int(n) * 3600)
    except (TypeError, ValueError):
        return _refused("time.hours_ago", f"non-integer arg: {n!r}")


def prim_weeks_ago(n: Any) -> Any:
    try:
        return _ctor("Duration", int(n) * 86400 * 7)
    except (TypeError, ValueError):
        return _refused("time.weeks_ago", f"non-integer arg: {n!r}")


def prim_before(dt: Any, dur: Any) -> Any:
    iso = _extract_iso(dt)
    secs = _extract_seconds(dur)
    if iso is None or secs is None:
        return _refused("time.before", f"bad args: dt={dt!r} dur={dur!r}")
    base = _dt_from_iso(iso)
    if base is None:
        return _refused("time.before", f"unparseable datetime: {iso!r}")
    return _ctor("Datetime", (base - datetime.timedelta(seconds=secs)).isoformat())


def prim_after(dt: Any, dur: Any) -> Any:
    iso = _extract_iso(dt)
    secs = _extract_seconds(dur)
    if iso is None or secs is None:
        return _refused("time.after", f"bad args: dt={dt!r} dur={dur!r}")
    base = _dt_from_iso(iso)
    if base is None:
        return _refused("time.after", f"unparseable datetime: {iso!r}")
    return _ctor("Datetime", (base + datetime.timedelta(seconds=secs)).isoformat())


def prim_parse_dt(s: Any) -> Any:
    dt = _dt_from_iso(str(s))
    if dt is None:
        return _refused("time.parse_dt", f"not ISO-8601: {s!r}")
    return _ctor("Datetime", dt.isoformat())


def prim_iso(dt: Any) -> Any:
    iso = _extract_iso(dt)
    if iso is None:
        return _refused("time.iso", f"not a Datetime ctor: {dt!r}")
    return iso
