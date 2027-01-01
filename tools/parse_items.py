"""
Parse all PZ item definitions from media/scripts/*.txt.

Each .txt has:
    module ModuleName {
        item ItemName {
            DisplayName = ...,
            Type = ...,
            Icon = ...,
            ...
        }
        ...
    }

Recipes, models, sounds etc also live in modules but use different prefixes.
We collect only `item NAME { ... }` blocks.

Output: data/items.json
"""

import json
import re
import sys
from pathlib import Path


ITEM_RE = re.compile(r"\bitem\s+([A-Za-z0-9_]+)\s*\{", re.MULTILINE)
MODULE_RE = re.compile(r"\bmodule\s+([A-Za-z0-9_]+)\s*\{", re.MULTILINE)


# Comments are removed before scanning; quoted strings are left untouched.
COMMENT_RE = re.compile(r'("(?:\\.|[^"\\])*")|/\*.*?\*/|//[^\n]*', re.DOTALL)


def strip_comments(text):
    return COMMENT_RE.sub(lambda m: m.group(1) if m.group(1) is not None else
                          " " + "\n" * m.group(0).count("\n"), text)


def find_matching_brace(text, open_idx):
    """Given index of '{', return index of matching '}'."""
    depth = 0
    quoted = escaped = False
    for i in range(open_idx, len(text)):
        c = text[i]
        if quoted:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                quoted = False
            continue
        if c == '"':
            quoted = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def parse_kv_block(block):
    """Parse 'Key = Value,' lines into a dict. Multiple same-key lines become a list."""
    out = {}
    depth = 0
    quoted = escaped = False
    start = 0
    segments = []
    # Only top-level values belong to the item itself; nested blocks can contain
    # identically named fields (for example fluid/container values).
    for i, ch in enumerate(block):
        if quoted:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quoted = False
            continue
        if ch == '"':
            quoted = True
        elif ch in "{[(":
            depth += 1
        elif ch in "}])":
            depth -= 1
        elif ch in ",\n" and depth == 0:
            segments.append(block[start:i])
            start = i + 1
    segments.append(block[start:])
    for line in segments:
        line = line.strip()
        if "{" in line or "=" not in line:
            continue
        k, v = (part.strip() for part in line.split("=", 1))
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k):
            continue
        if k in out:
            if isinstance(out[k], list):
                out[k].append(v)
            else:
                out[k] = [out[k], v]
        else:
            out[k] = v
    return out


def parse_file(path):
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    text = strip_comments(text)
    items = []

    # Find all module blocks
    for m_module in MODULE_RE.finditer(text):
        module_name = m_module.group(1)
        brace_open = text.find("{", m_module.end() - 1)
        if brace_open < 0:
            continue
        brace_close = find_matching_brace(text, brace_open)
        if brace_close < 0:
            continue
        module_body = text[brace_open + 1:brace_close]

        # Find items within this module
        for m_item in ITEM_RE.finditer(module_body):
            item_name = m_item.group(1)
            i_open = module_body.find("{", m_item.end() - 1)
            if i_open < 0:
                continue
            i_close = find_matching_brace(module_body, i_open)
            if i_close < 0:
                continue
            item_body = module_body[i_open + 1:i_close]
            kv = parse_kv_block(item_body)
            kv["_name"] = item_name
            kv["_module"] = module_name
            kv["_full_id"] = f"{module_name}.{item_name}"
            kv["_source_file"] = path.name
            items.append(kv)

    return items


def main():
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <scripts_dir> <output_json>")
        sys.exit(1)
    scripts_dir = Path(sys.argv[1])
    out_path = Path(sys.argv[2])

    txt_files = sorted(scripts_dir.rglob("*.txt"))
    print(f"Scanning {len(txt_files)} script files in {scripts_dir}")
    if not txt_files:
        raise SystemExit(f"No script files found in {scripts_dir}")
    failed = 0

    all_items = []
    for p in txt_files:
        try:
            items = parse_file(p)
            all_items.extend(items)
        except Exception as e:
            failed += 1
            print(f"  {p.name}: FAILED -- {e}")

    print(f"Total items parsed: {len(all_items)}")
    if failed or not all_items:
        raise SystemExit(f"Item extraction incomplete: {failed} script(s) failed")

    # Quick stats (some keys appear twice in scripts -> list value, take first)
    def first(v):
        return v[0] if isinstance(v, list) else v

    cats = {}
    types = {}
    with_icon = 0
    for it in all_items:
        c = first(it.get("DisplayCategory", "?"))
        cats[c] = cats.get(c, 0) + 1
        t = first(it.get("ItemType", it.get("Type", "?")))
        types[t] = types.get(t, 0) + 1
        if it.get("Icon"):
            with_icon += 1
    print(f"With Icon=: {with_icon}")
    print(f"Top types: {sorted(types.items(), key=lambda x: -x[1])[:8]}")
    print(f"Top categories: {sorted(cats.items(), key=lambda x: -x[1])[:8]}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_items, f, indent=2, ensure_ascii=False)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
