#!/usr/bin/env python3
"""Zero-dependency validator for the skills repository.

Checks:
1. Every skill directory has SKILL.md with valid frontmatter (name matches dir,
   non-empty third-person description <= 1024 chars, non-empty allowed-tools).
2. README.md lists every skill in skills/ once (no missing, extra, or duplicate rows).
3. Reference .md files are direct siblings of SKILL.md (no nested subdirectories).
4. Relative Markdown links outside code blocks resolve to existing files inside
   the repository, and any #heading anchors exist in the target document.
5. Python scripts under scripts/ and skills/ parse cleanly without writing bytecode.
6. Offline unittest suites under scripts/tests and skills/*/tests pass (unless --skip-tests).
"""

import argparse
import ast
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
INLINE_CODE_RE = re.compile(r"(`+)([^`\n]+?)\1")
HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
SECOND_PERSON_RE = re.compile(
    r"(?:(?<=^)|(?<=[.!?]\s))I\b"
    r"|\bI(?:'m|'ve|'ll|'d)\b"
    r"|(?i:\b(?:my|mine|myself|you|you're|you've|you'll|you'd|your|yours|yourself)\b)"
)
SCALAR_INDICATOR_RE = re.compile(r"^[>|][+-]?\d*$")


def strip_code_fences(md_text: str) -> str:
    """Remove fenced code blocks (backtick or tilde, >=3 chars, optionally indented)."""
    out: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in md_text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        if fence_char is None:
            m = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
            if m:
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
                continue
            out.append(line)
        else:
            if re.match(rf"^[ \t]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", line):
                fence_char = None
                fence_len = 0
    return "\n".join(out)


def strip_code(md_text: str) -> str:
    return INLINE_CODE_RE.sub("", strip_code_fences(md_text))


def strip_quoted(text: str) -> str:
    """Strip quoted example user utterances (double-quoted or standalone single-quoted)."""
    text = re.sub(r'"[^"]*"', "", text)
    return re.sub(r"(?<!\w)'[^']*'(?!\w)", "", text)


def _strip_inline_comment(val: str) -> str:
    in_single = False
    in_double = False
    for idx, ch in enumerate(val):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double and (idx == 0 or val[idx - 1].isspace()):
            return val[:idx].rstrip()
    return val.rstrip()


def _unquote_yaml_scalar(val: str) -> str:
    val = _strip_inline_comment(val).strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    return val


def parse_frontmatter(text: str) -> dict[str, str] | None:
    """Parse top-level YAML frontmatter scalars (including > / | block scalars and CRLF)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", normalized, re.S)
    if not m:
        return None

    lines = m.group(1).splitlines()
    fields: dict[str, str] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        km = re.match(r"^([A-Za-z0-9_-]+):[ \t]*(.*)$", line)
        if not km:
            i += 1
            continue
        key, raw_val = km.group(1), km.group(2)
        stripped_val = _strip_inline_comment(raw_val).strip()

        if SCALAR_INDICATOR_RE.match(stripped_val):
            block_lines: list[str] = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block_lines.append("")
                    i += 1
                elif nxt[0] in (" ", "\t"):
                    block_lines.append(nxt.strip())
                    i += 1
                else:
                    break
            fields[key] = re.sub(r"\s+", " ", " ".join(block_lines)).strip()
            continue

        parts = [_unquote_yaml_scalar(raw_val)] if raw_val.strip() else []
        i += 1
        while i < len(lines) and lines[i] and lines[i][0] in (" ", "\t"):
            cont = _strip_inline_comment(lines[i]).strip()
            if cont:
                parts.append(cont)
            i += 1
        fields[key] = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()

    return fields


def _slugify_heading(raw_heading: str) -> str:
    # Strip inline markdown formatting (links, code ticks, emphasis)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", raw_heading)
    text = text.replace("`", "")
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[ \t]+", "-", text)
    return text


def extract_heading_anchors(md_text: str) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for line in strip_code_fences(md_text).splitlines():
        hm = HEADING_RE.match(line)
        if not hm:
            continue
        base = _slugify_heading(hm.group(2))
        if not base:
            continue
        seen = counts.get(base, 0)
        counts[base] = seen + 1
        anchors.add(base if seen == 0 else f"{base}-{seen}")
    return anchors


def extract_markdown_links(md_text: str) -> list[str]:
    """Extract link destinations outside code blocks, supporting balanced parens, <...>, and titles."""
    cleaned = strip_code(md_text)
    destinations: list[str] = []
    i = 0
    n = len(cleaned)
    while i < n:
        bracket = cleaned.find("](", i)
        if bracket == -1:
            break
        j = bracket + 2
        while j < n and cleaned[j].isspace():
            j += 1
        if j >= n:
            break
        if cleaned[j] == "<":
            end = cleaned.find(">", j + 1)
            if end == -1:
                i = j + 1
                continue
            dest = cleaned[j + 1 : end].strip()
            close = cleaned.find(")", end + 1)
            i = close + 1 if close != -1 else end + 1
            if dest:
                destinations.append(dest)
            continue

        depth = 0
        start = j
        in_title: str | None = None
        end = -1
        while j < n:
            ch = cleaned[j]
            if in_title:
                if ch == "\\" and j + 1 < n:
                    j += 2
                    continue
                if ch == in_title:
                    in_title = None
            else:
                if ch in ('"', "'") and j > start and cleaned[j - 1].isspace():
                    in_title = ch
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    if depth == 0:
                        end = j
                        break
                    depth -= 1
                elif ch == "\n":
                    break
            j += 1
        if end == -1:
            i = start + 1
            continue
        raw = cleaned[start:end].strip()
        # Drop optional title ("..." or '...') separated by whitespace
        dest = re.split(r'\s+(?:["\'])', raw, maxsplit=1)[0].strip()
        if dest:
            destinations.append(dest)
        i = end + 1
    return destinations


def check_links(
    md_path: pathlib.Path,
    root: pathlib.Path,
    errors: list[str],
    anchor_cache: dict[pathlib.Path, set[str]],
) -> None:
    rel_src = md_path.relative_to(root)
    try:
        content = md_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"cannot read {rel_src}: {exc}")
        return

    for link in extract_markdown_links(content):
        if link.startswith(("http://", "https://", "mailto:")):
            continue
        target_part, sep, anchor = link.partition("#")
        target_part = target_part.split("?", 1)[0]
        target_part = urllib.parse.unquote(target_part)

        if not target_part:
            target_path = md_path.resolve()
        else:
            target_path = (md_path.parent / target_part).resolve()
            if not target_path.is_relative_to(root):
                errors.append(f"link escapes repository in {rel_src}: {link}")
                continue
            if not target_path.is_file():
                errors.append(f"broken link in {rel_src}: {link}")
                continue

        if sep and anchor and target_path.suffix.lower() == ".md":
            if target_path not in anchor_cache:
                try:
                    anchor_cache[target_path] = extract_heading_anchors(target_path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError):
                    anchor_cache[target_path] = set()
            if anchor.lower() not in anchor_cache[target_path]:
                errors.append(f"broken anchor in {rel_src}: {link}")


def check_repo(skip_tests: bool, root: pathlib.Path = ROOT) -> int:
    root = root.resolve()
    skills_dir = root / "skills"
    readme_path = root / "README.md"
    errors: list[str] = []
    anchor_cache: dict[pathlib.Path, set[str]] = {}

    if not skills_dir.is_dir():
        print(f"\nValidation FAILED:\n  - missing skills directory: {skills_dir}", file=sys.stderr)
        return 1
    if not readme_path.is_file():
        print(f"\nValidation FAILED:\n  - missing README.md: {readme_path}", file=sys.stderr)
        return 1

    skill_dirs = sorted(
        p for p in skills_dir.iterdir()
        if p.is_dir() and p.name != "__pycache__" and not p.name.startswith(".")
    )
    skill_names = {p.name for p in skill_dirs}

    # 1. README table completeness (outside code blocks, no duplicates)
    try:
        readme_text = readme_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"cannot read README.md: {exc}")
        readme_text = ""

    readme_links = re.findall(r"\[`([^`]+)`\]\(skills/([^/]+)/SKILL\.md\)", strip_code_fences(readme_text))
    readme_names: set[str] = set()
    duplicates: set[str] = set()
    for label, folder in readme_links:
        if label != folder:
            errors.append(f"README.md skill label/path mismatch: `{label}` -> skills/{folder}/SKILL.md")
        if folder in readme_names:
            duplicates.add(folder)
        readme_names.add(folder)
    if duplicates:
        errors.append(f"duplicate skills listed in README.md: {', '.join(sorted(duplicates))}")
    missing = sorted(skill_names - readme_names)
    extra = sorted(readme_names - skill_names)
    if missing:
        errors.append(f"skills missing from README.md: {', '.join(missing)}")
    if extra:
        errors.append(f"nonexistent skills listed in README.md: {', '.join(extra)}")

    # 2. Root docs links
    for root_md in ("README.md", "AGENTS.md", "GLOSSARY.md"):
        p = root / root_md
        if p.exists():
            check_links(p, root, errors, anchor_cache)

    # 3. Per-skill checks
    for d in skill_dirs:
        sm = d / "SKILL.md"
        if not sm.is_file():
            errors.append(f"{d.relative_to(root)}: missing SKILL.md")
            continue
        try:
            sm_text = sm.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"cannot read {sm.relative_to(root)}: {exc}")
            continue

        fm = parse_frontmatter(sm_text)
        if fm is None:
            errors.append(f"{sm.relative_to(root)}: missing YAML frontmatter")
            continue
        if fm.get("name") != d.name:
            errors.append(f"{sm.relative_to(root)}: frontmatter name {fm.get('name')!r} != directory {d.name!r}")
        desc = fm.get("description", "")
        if not desc:
            errors.append(f"{sm.relative_to(root)}: empty description")
        elif len(desc) > 1024:
            errors.append(f"{sm.relative_to(root)}: description is {len(desc)} chars (max 1024)")
        if SECOND_PERSON_RE.search(strip_quoted(desc)):
            errors.append(f"{sm.relative_to(root)}: description should use third person: {desc!r}")
        if not fm.get("allowed-tools"):
            errors.append(f"{sm.relative_to(root)}: missing or empty allowed-tools in frontmatter")

        for f in sorted(d.rglob("*")):
            if not f.is_file() or "__pycache__" in f.parts:
                continue
            rel = f.relative_to(d)
            if f.suffix.lower() == ".md":
                if len(rel.parts) > 1:
                    errors.append(f"{f.relative_to(root)}: markdown reference must be a direct sibling of SKILL.md")
                check_links(f, root, errors, anchor_cache)

    # 4. Python syntax check via ast.parse (writes no bytecode)
    scripts_dir = root / "scripts"
    py_files = sorted(
        p for p in [
            *(scripts_dir.rglob("*.py") if scripts_dir.is_dir() else []),
            *skills_dir.rglob("*.py"),
        ]
        if "__pycache__" not in p.parts
    )
    for py_file in py_files:
        try:
            ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except (SyntaxError, OSError, UnicodeDecodeError) as exc:
            errors.append(f"syntax error in {py_file.relative_to(root)}: {exc}")

    # 5. Offline unit tests
    test_dirs = sorted(
        p for p in [
            *( [scripts_dir / "tests"] if (scripts_dir / "tests").is_dir() else [] ),
            *skills_dir.glob("*/tests"),
        ]
        if p.is_dir()
    )
    if not skip_tests:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        for tdir in test_dirs:
            print(f"Running tests in {tdir.relative_to(root)}...", flush=True)
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(tdir), "-v"],
                env=env,
                cwd=str(root),
            )
            if proc.returncode != 0:
                errors.append(f"unit tests failed in {tdir.relative_to(root)}")

    if errors:
        print("\nValidation FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"\nOK: {len(skill_dirs)} skills, {len(py_files)} Python files"
        + (f", {len(test_dirs)} test suites passed" if not skip_tests else " (tests skipped)"),
        flush=True,
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-tests", action="store_true", help="skip running unittest suites")
    args = ap.parse_args()
    return check_repo(skip_tests=args.skip_tests)


if __name__ == "__main__":
    sys.exit(main())
