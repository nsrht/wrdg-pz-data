"""Validate a staged WRDG PZ catalog and the existing ID contract."""
import argparse
import collections
from pathlib import Path

from merge_b42 import CDN, ID, BOOLEAN, NUMERIC, TEXT, is_png, read_json, safe_file, sha256

ROOT = Path(__file__).resolve().parents[1]
STRING_FIELDS = ("id", "name", "name_en", "name_tr", "category", "type", "display_category",
                 "icon", "icon_source", "wiki_url", "icon_url")


def validate(rows, baseline, icon_dir, manifest=None):
    errors = []
    ids = [r.get("id") for r in rows]
    duplicates = [k for k, n in collections.Counter(ids).items() if n > 1]
    if duplicates:
        errors.append(f"Duplicate catalog IDs: {duplicates[:10]}")
    old_ids = [r["id"] for r in baseline]
    if ids[:len(old_ids)] != old_ids:
        errors.append("Existing catalog ID sequence changed or items removed")
    old = {r["id"]: r for r in baseline}
    checked_icons = {}
    for row in rows:
        gid = row.get("id", "?")
        for k in STRING_FIELDS:
            if not isinstance(row.get(k), str):
                errors.append(f"{gid}: {k} must be text")
        if not ID.fullmatch(str(gid)):
            errors.append(f"{gid}: invalid id")
        aliases = row.get("aliases")
        if not isinstance(aliases, list) or any(not isinstance(x, str) for x in aliases):
            errors.append(f"{gid}: invalid aliases")
        if not row.get("name") or not row.get("name_en"):
            errors.append(f"{gid}: missing display name")
        if gid in old:
            prev = old[gid]
            # Stable fields used by the importer, search, and existing SEO pages.
            for k in ("name", "name_en", "aliases", "game_id", "category", "type", "wiki_url"):
                if row.get(k) != prev.get(k):
                    errors.append(f"{gid}: original {k} changed")
            if prev.get("name_tr") and row.get("name_tr") != prev["name_tr"]:
                errors.append(f"{gid}: existing Turkish name changed")
        elif not row.get("b42", {}).get("review_required") or row.get("b42", {}).get("hidden"):
            errors.append(f"{gid}: new item not marked for review or hidden")
        weight = row.get("weight")
        if weight is not None and (isinstance(weight, bool) or not isinstance(weight, (int, float))):
            errors.append(f"{gid}: invalid weight")
        icon = row.get("icon")
        if icon:
            if icon not in checked_icons:
                path = safe_file(icon_dir, icon)
                valid = is_png(path)
                if valid and icon.startswith("b42_"):
                    valid = icon.endswith("_" + sha256(path)[:16] + ".png")
                checked_icons[icon] = valid
            if not checked_icons[icon]:
                errors.append(f"{gid}: icon is missing or invalid: {icon}")
            if row.get("icon_source") == "b42-texturepack" and row.get("icon_url") != CDN + "icons/" + icon:
                errors.append(f"{gid}: B42 icon URL differs from its file")
        elif row.get("icon_url"):
            errors.append(f"{gid}: icon URL without icon")
        b42 = row.get("b42")
        if b42:
            if not ID.fullmatch(str(b42.get("source_id", ""))) or not isinstance(b42.get("stats"), dict):
                errors.append(f"{gid}: invalid b42 metadata")
                continue
            for k, v in b42["stats"].items():
                if k in NUMERIC:
                    ok = isinstance(v, (int, float)) and not isinstance(v, bool)
                elif k in BOOLEAN:
                    ok = isinstance(v, bool)
                elif k in TEXT:
                    ok = isinstance(v, str) or (isinstance(v, list) and all(isinstance(x, str) for x in v))
                else:
                    ok = False
                if not ok:
                    errors.append(f"{gid}: invalid b42.stats.{k}")
    if manifest:
        expected = {"items": len(rows), "items_with_icon": sum(bool(r.get("icon")) for r in rows),
                    "items_with_tr_name": sum(bool(r.get("name_tr")) for r in rows),
                    "icon_files": len(checked_icons)}
        for k, v in expected.items():
            if manifest.get(k) != v:
                errors.append(f"Manifest {k}: expected {v}, found {manifest.get(k)}")
    if errors:
        raise ValueError(f"{len(errors)} validation errors:\n" + "\n".join(errors[:40]))
    return {"items": len(rows), "existing_ids_preserved": len(old_ids),
            "unique_icon_files": len(checked_icons), "errors": 0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, default=ROOT / "build/catalog")
    p.add_argument("--baseline", type=Path, default=ROOT / "items.json")
    args = p.parse_args()
    print(validate(read_json(args.catalog / "items.json"), read_json(args.baseline),
                   args.catalog / "icons", read_json(args.catalog / "manifest.json")))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as e:
        raise SystemExit(str(e))
