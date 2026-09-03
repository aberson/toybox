"""Repo hygiene: no operator home identity in the tracked tree.

Shape-based, not secret-based. A guard that grepped for the literal account name
would itself contain that name and fail its own assertion. Instead this asserts that
no Windows home path and no Claude project-dir slug in the tracked tree names a real
account -- only the documented placeholder. Consequence: it also catches a FUTURE
operator's account name, not just the one scrubbed here.

The scrub this guards removed 68 occurrences across 35 tracked files, in three
classes that each needed a different fix:

  * drive-letter home paths (42) -> ``$env:USERPROFILE``. NOT ``%USERPROFILE%``:
    four of them are inside executable ```powershell fences in
    .claude/skills/uat-ui/SKILL.md, and ``%USERPROFILE%`` is cmd.exe syntax that
    stays a LITERAL inside a PowerShell double-quoted string -- it would have made a
    directory actually named ``%USERPROFILE%`` and pointed a ``Remove-Item`` at it.
  * Claude project-dir slug ``c--Users-<name>-...`` (20) -> ``c--Users-x-...``.
    It carries the same account name with NO path separator, so no path-shaped
    pattern can see it. Both regexes below exist because of this class.
  * bare ``- **Operator:** <name>`` attribution (6) -> the public GitHub handle.
    Not a path at all: a path rule misses it and a bare-token rule would have
    rewritten six signed UAT attestations into nonsense.

Enumeration is ``git ls-files``, deliberately NOT a filesystem walk. A walk would
reach ``.venv`` (vendored packages legitimately ship example home paths) and the
gitignored ``data/`` tree, and the guard would fail forever on content never in git.

This file is part of the tree it walks and is NOT path-exempted -- an exemption goes
stale on rename -- so the negative fixtures below build their account token at
RUNTIME and no literal home segment appears in this source.

DECLARED GAPS: percent-encoded, double-escaped, drive-letter-less, POSIX ``/home/``
and WSL ``/mnt/c/`` forms are not detected; none is present today. It cannot see git
history, and a HEAD-clean tree says nothing about pushed commits.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]

#: The one sanctioned placeholder home segment.
ALLOWED_HOME_TOKENS = frozenset({"x"})

#: Windows home paths: any drive letter, either separator, any case of "users".
#: ``$env:USERPROFILE`` and ``%USERPROFILE%`` never match -- they carry no drive letter.
PATH_RE = re.compile(r"[A-Za-z]:[\\/]+(?i:users)[\\/]+(?!x(?:[\\/]|$))([A-Za-z0-9._$-]+)")

#: Claude project-dir slugs: the drive-dash-dash-Users-dash form.
SLUG_RE = re.compile(r"[A-Za-z]--(?i:users)-(?!x-)([A-Za-z0-9._$]+)")


def _tracked_files() -> list[str]:
    git = shutil.which("git")
    if git is None:  # pragma: no cover - git absent
        pytest.skip("git is unavailable; cannot enumerate the tracked tree")
    proc = subprocess.run(
        [git, "ls-files", "-z"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:  # pragma: no cover - not a work tree
        pytest.skip("git ls-files failed; cannot enumerate the tracked tree")
    return [p for p in proc.stdout.decode("utf-8").split("\0") if p]


def _violations_in(text: str, rel: str) -> list[str]:
    found: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for match in (*PATH_RE.finditer(line), *SLUG_RE.finditer(line)):
            if match.group(1).lower() not in ALLOWED_HOME_TOKENS:
                found.append(f"{rel}:{lineno}: {match.group(0)!r}")
    return found


def test_no_operator_home_identity_in_tracked_tree() -> None:
    """No tracked file names a real account in a home path or project slug."""
    violations: list[str] = []
    for rel in _tracked_files():
        try:
            raw = (PROJECT_ROOT / rel).read_bytes()
        except OSError:
            continue
        if b"\0" in raw:  # binary
            continue
        violations.extend(_violations_in(raw.decode("utf-8", errors="ignore"), rel))
    assert not violations, (
        "operator home identity in the tracked tree. In a PowerShell recipe use "
        "$env:USERPROFILE (not %USERPROFILE%, which does not expand there); in prose "
        "use a repo-relative path:\n" + "\n".join(violations)
    )


def test_guard_detects_a_planted_violation() -> None:
    """Red-on-garbage anchor: the patterns must actually fire.

    Without this, a typo that made both regexes match nothing would leave
    ``test_no_operator_home_identity_in_tracked_tree`` permanently, silently green.
    The account token is assembled at runtime so this file does not violate its own
    guard, which does not exempt itself.
    """
    who = "some" + "one"
    planted = [
        rf"C:\Users\{who}\dev\toybox",
        f"c:/Users/{who}/dev/toybox",
        f"C:/USERS/{who}",
        f"c--Users-{who}-dev",
        f"c--Users-{who}-dev-toybox",
        f"memory--c--users-{who}-dev--note",
    ]
    for line in planted:
        assert _violations_in(line, "planted"), line

    allowed = [
        r"$env:USERPROFILE\dev\toybox",
        r"%USERPROFILE%\dev",
        "c--Users-x-dev-toybox",
        r"C:\Users\x\dev",
        "http://<lan-ip>:4000/child",
        "- **Operator:** aberson",
        "documentation/plan/how-to-run.md",
    ]
    for line in allowed:
        assert not _violations_in(line, "allowed"), line
