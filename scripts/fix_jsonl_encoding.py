"""
Fix encoding issues in submission_searcher.jsonl (and any other JSONL seed file).

Two problems are fixed in-place:

  1. Double-encoded UTF-8 (mojibake): e.g. `Ã¡` (U+00C3 U+00A1) → `á` (U+00E1).
     This happens when UTF-8 bytes are misread as Latin-1 and then re-encoded.

  2. Unescaped HTML numeric/named entities: e.g. `&#8220;` → `"`, `&#8217;` → `'`.

Usage:
    python scripts/fix_jsonl_encoding.py [seeds/submission_searcher.jsonl ...]

Default target: backend/seeds/submission_searcher.jsonl
"""

from __future__ import annotations

import html as html_mod
import json
import re
import shutil
import sys
from pathlib import Path

# String fields to fix in each JSONL record
FIELDS_TO_FIX = ["title", "description", "channel_name"]

# Matches 2-byte mojibake sequences (U+00C0–U+00DF followed by U+0080–U+00BF)
_MOJI_2 = re.compile(r"[\xc0-\xdf][\x80-\xbf]")
# Matches 3-byte mojibake sequences (for chars outside Basic Latin, e.g. €)
_MOJI_3 = re.compile(r"[\xe0-\xef][\x80-\xbf]{2}")


def _replace_moji(m: re.Match) -> str:
    try:
        return m.group(0).encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return m.group(0)


def fix_string(s: str) -> str:
    """Fix mojibake and HTML entities in a single string."""
    if not s:
        return s
    # Order matters: fix mojibake first (3-byte before 2-byte to avoid partial matches)
    s = _MOJI_3.sub(_replace_moji, s)
    s = _MOJI_2.sub(_replace_moji, s)
    s = html_mod.unescape(s)
    return s


def fix_record(record: dict) -> tuple[dict, bool]:
    """Return (fixed_record, was_changed)."""
    changed = False
    for field in FIELDS_TO_FIX:
        original = record.get(field)
        if not isinstance(original, str):
            continue
        fixed = fix_string(original)
        if fixed != original:
            record[field] = fixed
            changed = True
    return record, changed


def fix_file(path: Path, dry_run: bool = False) -> None:
    print(f"\nProcessing: {path}")

    lines = path.read_text(encoding="utf-8").splitlines()
    total = len(lines)
    changed_count = 0
    fixed_lines: list[str] = []

    for i, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            fixed_lines.append(line)
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"  [WARN] line {i}: JSON parse error – {exc}")
            fixed_lines.append(line)
            continue

        record, changed = fix_record(record)
        if changed:
            changed_count += 1
        fixed_lines.append(json.dumps(record, ensure_ascii=False))

    print(f"  Records changed: {changed_count}/{total}")

    if dry_run:
        print("  [DRY RUN] no changes written.")
        return

    backup = path.with_suffix(".jsonl.bak")
    shutil.copy2(path, backup)
    print(f"  Backup saved to: {backup.name}")

    path.write_text("\n".join(fixed_lines) + "\n", encoding="utf-8")
    print(f"  File updated.")


def main() -> None:
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    paths = [a for a in args if not a.startswith("--")]

    if not paths:
        # Default: fix submission_searcher.jsonl relative to this script's location
        default = Path(__file__).parent.parent / "seeds" / "submission_searcher.jsonl"
        paths = [str(default)]

    for path_str in paths:
        p = Path(path_str)
        if not p.exists():
            print(f"[ERROR] File not found: {p}")
            continue
        fix_file(p, dry_run=dry_run)

    print("\nDone.")


if __name__ == "__main__":
    main()
