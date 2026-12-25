"""The versions on screen (#34, #35): kanban-terminal's own, bottom right
(« KT v0.1.0 »), and the one of the project the idea file belongs to, top
right. The project's is looked for, in order:

  1. « - version: 1.2 » in the file's Rules section,
  2. pyproject.toml ([project] or [tool.poetry]), package.json, Cargo.toml
     in the file's folder,
  3. the last git tag (git describe --tags --abbrev=0).
"""
from __future__ import annotations

import json
import os
import re
import subprocess

from . import __version__

RULE = re.compile(r"^- version\s*:\s*(\S.*)$", re.I)
TOML = re.compile(r'^version\s*=\s*"([^"]+)"', re.M)


def app_version() -> str:
    return __version__


def rule_version(lines: list[str]) -> str | None:
    section = None
    for line in lines:
        if line.startswith("## "):
            section = line[3:].strip().lower()
        elif section in ("règles", "regles", "rules") and (m := RULE.match(line.strip())):
            return m.group(1).strip()
    return None


def project_version(path: str) -> str | None:
    """The version of the project the idea file ``path`` belongs to, None if none is found."""
    try:
        with open(path, encoding="utf-8") as f:
            if v := rule_version(f.read().split("\n")):
                return v
    except OSError:
        pass
    folder = os.path.dirname(os.path.abspath(path))
    for name in ("pyproject.toml", "Cargo.toml"):
        try:
            text = open(os.path.join(folder, name), encoding="utf-8").read()
        except OSError:
            continue
        # the version of the [project] / [package] / [tool.poetry] table, not a dependency's
        for table in re.split(r"^\[", text, flags=re.M):
            head = table.split("]", 1)[0]
            if head in ("project", "package", "tool.poetry") and (m := TOML.search(table)):
                return m.group(1)
    try:
        v = json.load(open(os.path.join(folder, "package.json"), encoding="utf-8")).get("version")
        if isinstance(v, str) and v:
            return v
    except (OSError, ValueError, AttributeError):
        pass
    try:
        out = subprocess.run(["git", "describe", "--tags", "--abbrev=0"], cwd=folder,
                             capture_output=True, text=True, timeout=2)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def label(v: str) -> str:
    """« 1.2 » → « v1.2 »; « v1.2 », « 2026-12 » stay as they are."""
    return f"v{v}" if v[:1].isdigit() and not re.fullmatch(r"\d{4}-.*", v) else v
