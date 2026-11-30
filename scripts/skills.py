#!/usr/bin/env python3
"""Validate the kit's skills and keep ``docs/SKILLS.md`` in sync.

    python3 scripts/skills.py check [--strict] [--root DIR]
    python3 scripts/skills.py catalog [--check] [--out FILE] [--root DIR]

``check`` enforces what OpenCode actually depends on: one directory per skill, a
``SKILL.md`` with frontmatter, a kebab-case id and a non-empty description. A
skill without a description is never advertised to the model, so it is an error,
not a warning.

``--strict`` additionally requires ``license`` and ``metadata.maintainers``,
which only matter once a skill leaves this repository.

``catalog`` renders the skill table from the frontmatter; ``--check`` fails if
the committed file is stale. Single source of truth is the frontmatter.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "config" / "skills"
CATALOG = ROOT / "docs" / "SKILLS.md"

# OpenCode derives the id from the path; these are the portable ids it documents.
ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TOP_LEVEL = re.compile(r"^([A-Za-z_][A-Za-z0-9_./-]*):[ \t]*(.*)$")
FOLDED = (">", "|", ">-", "|-")
# The description is sent to the model for every skill, on every step.
DESCRIPTION_WARN = 300


class Finding:
    def __init__(self, level: str, where: str, message: str) -> None:
        self.level = level
        self.where = where
        self.message = message

    def __str__(self) -> str:
        return f"{self.level:5}  {self.where}  {self.message}"


def frontmatter(text: str) -> tuple[list[str], int] | None:
    """Return the frontmatter body and its end line, or None when missing."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for index, line in enumerate(lines[1:], start=2):
        if line.strip() == "---":
            return lines[1 : index - 1], index
    return None


def fields(body: list[str]) -> dict[str, str]:
    """Parse top-level ``key: value`` pairs, joining folded scalars.

    A minimal parser on purpose: the kit has no YAML dependency and the
    frontmatter is a fixed, small shape.
    """
    out: dict[str, str] = {}
    key: str | None = None
    for line in body:
        if line[:1] in (" ", "\t"):
            if key and line.strip():
                out[key] = f"{out.get(key, '')} {line.strip()}".strip()
            continue
        match = TOP_LEVEL.match(line)
        if not match:
            key = None
            continue
        key = match.group(1)
        value = match.group(2).strip()
        out[key] = "" if value in FOLDED else value.strip("\"'")
    return out


def rel(path: Path) -> str:
    """Repository-relative POSIX path when possible, else the path as given."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def skill_files(root: Path) -> list[tuple[str, Path]]:
    """Yield ``(id, path)`` for flat skills and directory skills alike."""
    found = [(path.stem, path) for path in sorted(root.glob("*.md"))]
    found += [(path.parent.name, path) for path in sorted(root.glob("*/SKILL.md"))]
    return found


def check(root: Path, strict: bool) -> list[Finding]:
    findings: list[Finding] = []
    skills = skill_files(root)
    if not skills:
        findings.append(Finding("ERROR", str(root), "no skills found"))
        return findings

    for skill_id, path in skills:
        where = rel(path)
        if not ID.match(skill_id):
            findings.append(
                Finding("ERROR", where, f"id {skill_id!r} is not kebab-case")
            )

        parsed = frontmatter(path.read_text(encoding="utf-8"))
        if parsed is None:
            findings.append(Finding("ERROR", where, "no frontmatter"))
            continue
        body, _end = parsed
        values = fields(body)
        reported = where

        if not values.get("name"):
            findings.append(Finding("ERROR", reported, "missing name"))
        elif values["name"] != skill_id:
            findings.append(
                Finding(
                    "WARN",
                    reported,
                    f"name {values['name']!r} differs from id {skill_id!r}",
                )
            )

        description = values.get("description", "")
        if not description:
            findings.append(
                Finding(
                    "ERROR",
                    reported,
                    "empty description; the skill is never advertised",
                )
            )
        elif len(description) > DESCRIPTION_WARN:
            findings.append(
                Finding(
                    "WARN",
                    reported,
                    f"description is {len(description)} chars (> {DESCRIPTION_WARN})",
                )
            )

        if strict:
            raw = "\n".join(body)
            if not values.get("license"):
                findings.append(Finding("ERROR", reported, "missing license"))
            if not re.search(r"^\s+maintainers:", raw, re.MULTILINE):
                findings.append(
                    Finding("ERROR", reported, "missing metadata.maintainers")
                )
    return findings


def render_catalog(root: Path) -> str:
    rows = []
    for skill_id, path in skill_files(root):
        parsed = frontmatter(path.read_text(encoding="utf-8"))
        values = fields(parsed[0]) if parsed else {}
        description = values.get("description", "").replace("|", "\\|").strip()
        link = rel(path)
        rows.append(f"| [`{skill_id}`](../{link}) | {description} |")

    return "\n".join(
        [
            "# Skills",
            "",
            "<!-- Generated by `python3 scripts/skills.py catalog`. Do not edit by hand. -->",
            "",
            "One row per `config/skills/*/SKILL.md`, taken from its frontmatter.",
            "Edit the skill, then regenerate; `--check` fails when this file is stale.",
            "Every skill is installed into `~/.config/opencode/skills` by the installer,",
            "so an agent can load it by id from any project.",
            "",
            "| Skill | When it applies |",
            "|---|---|",
            *rows,
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("check", "catalog"))
    parser.add_argument("--root", type=Path, default=SKILLS, help="skills directory")
    parser.add_argument(
        "--strict", action="store_true", help="also require license and maintainers"
    )
    parser.add_argument(
        "--check", action="store_true", help="fail when the catalog is stale"
    )
    parser.add_argument("--out", type=Path, default=CATALOG, help="catalog path")
    args = parser.parse_args()

    if args.command == "check":
        findings = check(args.root, args.strict)
        for finding in findings:
            print(finding)
        errors = sum(f.level == "ERROR" for f in findings)
        warnings = len(findings) - errors
        print(
            f"{len(skill_files(args.root))} skills, {errors} errors, {warnings} warnings"
        )
        return 1 if errors else 0

    rendered = render_catalog(args.root)
    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.exists() else ""
        if current == rendered:
            print(f"{args.out} is up to date")
            return 0
        print(f"{args.out} is stale; run: python3 scripts/skills.py catalog")
        return 1

    args.out.write_text(rendered, encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
