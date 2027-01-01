#!/usr/bin/env python3
"""Build a local, validated Build 42 candidate for WRDG PZ Data.

By default reuses build/items_b42.json and build/icon_index.json.
Use --refresh to regenerate the inputs from an installed game.
Use --apply only after reviewing the generated catalog and report.
"""
import argparse
import collections
import datetime as dt
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from merge_b42 import CDN, merge, read_json, safe_file, sha256, write_json
from validate import validate

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
STAGE = BUILD / "catalog"


def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def write_report(directory, report):
    write_json(directory / "report.json", report)
    s = report["summary"]
    labels = [
        ("previous_items", "Mevcut katalog"), ("raw_items", "Ham B42 satırı"),
        ("unique_raw_ids", "Benzersiz ham kimlik"), ("duplicate_raw_ids", "Tekrarlanan ham kimlik"),
        ("conflicting_raw_ids", "Farklı tanımları olan ham kimlik"),
        ("matched_existing", "B42 ile eşleşen mevcut kayıt"), ("matched_id", "Doğrudan ID eşleşmesi"),
        ("matched_game_id", "Özel game_id eşleşmesi"), ("matched_alias", "Tekil alias eşleşmesi"),
        ("unmatched_existing", "Korunan, B42 eşleşmesi olmayan kayıt"),
        ("ambiguous_existing", "Belirsiz eşleşme"), ("changed_existing", "Değişen mevcut kayıt"),
        ("existing_hidden", "Mevcut katalogda gizli işaretli B42 eşya"),
        ("translations_added", "Eklenen resmi Türkçe ad"), ("new_candidates", "Yeni aday"),
        ("new_candidates_missing_tr", "Türkçe adı eksik yeni aday"),
        ("new_hidden_excluded", "Yeni adaylardan çıkarılan gizli kayıt"),
        ("new_included", "Kataloğa eklenen yeni aday"), ("previous_with_icon", "Önceki ikonlu kayıt"),
        ("candidate_with_icon", "Aday katalogda ikonlu kayıt"), ("candidate_with_b42_icon", "B42 ikonlu kayıt"),
        ("candidate_with_tr", "Türkçe adlı kayıt"), ("candidate_items", "Aday katalog toplamı"),
    ]
    lines = ["# WRDG PZ Data — B42 güncelleme raporu", "",
             "| Ölçüm | Sonuç |", "|---|---:|"]
    lines += [f"| {label} | {s[key]} |" for key, label in labels]
    lines += ["", "## Doğrulama", "", f"- Korunan mevcut ID: {report['validation']['existing_ids_preserved']}",
              f"- Geçerli benzersiz ikon: {report['validation']['unique_icon_files']}", "- Hata: 0",
              "", "## Teknik alan kapsamı", ""]
    lines += [f"- {key}: {count}" for key, count in list(report["stats_coverage"].items())[:25]]
    lines += ["", "## İncelenecek kayıtlar", "",
              f"- Yerel çeviri kaynağı: EN {len(report['translations_files']['EN'])}, TR {len(report['translations_files']['TR'])}",
              f"- Dönüştürülemeyen alan türleri: {len(report['unparsed_fields'])}",
              "- Ayrıntılar: report.json ve new_items.json.",
              "- Eşya tanımlarındaki mevcut değerler kullanıldı. Eksik değerler tahmin edilmedi.",
              "- Mevcut katalog ve GitHub bu çalıştırmada değiştirilmedi.", ""]
    (directory / "report.md").write_text("\n".join(lines), encoding="utf-8")


def build(args):
    BUILD.mkdir(exist_ok=True)
    if args.game_dir and not (args.game_dir / "media").is_dir():
        raise ValueError(f"Game media directory not found: {args.game_dir}")
    if args.translations_dir and not args.translations_dir.is_dir():
        raise ValueError(f"Translation directory not found: {args.translations_dir}")
    if args.refresh:
        if not args.game_dir:
            raise ValueError("--refresh requires --game-dir")
        fresh = BUILD / ("extract-" + stamp())
        fresh.mkdir()
        media = args.game_dir / "media"
        # Do not overwrite a previously successful extraction if refresh fails.
        subprocess.run([sys.executable, str(ROOT / "tools/extract_packs.py"), str(media / "texturepacks"),
                        str(fresh / "icons")], check=True)
        subprocess.run([sys.executable, str(ROOT / "tools/parse_items.py"), str(media / "scripts"),
                        str(fresh / "items_b42.json")], check=True)
        raw_path, index_path, raw_icons = fresh / "items_b42.json", fresh / "icon_index.json", fresh / "icons"
    else:
        source_dir = args.input_dir or BUILD
        raw_path, index_path, raw_icons = source_dir / "items_b42.json", source_dir / "icon_index.json", source_dir / "icons"
    for p in (raw_path, index_path):
        if not p.is_file():
            raise ValueError(f"Missing local extraction: {p}. Use --refresh --game-dir.")
    if not raw_icons.is_dir():
        raise ValueError(f"Missing extracted icon directory: {raw_icons}")

    previous = read_json(ROOT / "items.json")
    old_manifest = read_json(ROOT / "manifest.json")
    baseline_hash = sha256(ROOT / "items.json")
    manifest_hash = sha256(ROOT / "manifest.json")
    raw, index = read_json(raw_path), read_json(index_path)
    if not isinstance(raw, list) or not isinstance(index, dict) or not index:
        raise ValueError("Invalid or empty extraction inputs")
    if not isinstance(previous, list) or not previous:
        raise ValueError("Existing catalog is not a nonempty list")
    with tempfile.TemporaryDirectory(prefix="catalog-stage-", dir=BUILD) as temp:
        temp_path = Path(temp)
        working = temp_path / "catalog"
        working.mkdir()
        rows, new, report = merge(previous, raw, index, raw_icons, ROOT / "icons", working,
                                  args.game_dir, args.translations_dir, args.include_new)
        # Validate both the release candidate and the separately reviewed new items.
        manifest = dict(old_manifest)
        manifest.update({
            "schema_version": 2,
            "build_items": "42 (local script definitions + existing wiki catalog)",
            "build_icons": "42 (local texturepacks) + existing icon fallbacks",
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "items": len(rows), "items_with_icon": sum(bool(r.get("icon")) for r in rows),
            "items_with_tr_name": sum(bool(r.get("name_tr")) for r in rows),
            "icon_files": len({r["icon"] for r in rows if r.get("icon")}),
            "top_categories": collections.Counter(r.get("category", "") for r in rows).most_common(40),
            "cdn_items": CDN + "items.json", "cdn_icons": CDN + "icons/", "unique_ids": True,
            "notes": "Existing IDs, names, aliases, wiki links and media disambiguation retained. "
                     "B42 stats preserve source field names and units; unmatched records retained."
        })
        report["validation"] = validate(rows, previous, working / "icons", manifest)
        if not args.include_new:
            report["new_validation"] = validate(rows + new, previous, working / "icons")
        write_json(working / "items.json", rows)
        write_json(working / "manifest.json", manifest)
        write_json(working / "new_items.json", new)
        report["baseline_sha256"] = baseline_hash
        report["baseline_manifest_sha256"] = manifest_hash
        report["candidate_sha256"] = sha256(working / "items.json")
        report["candidate_manifest_sha256"] = sha256(working / "manifest.json")
        write_report(working, report)
        if STAGE.exists():
            STAGE.rename(BUILD / ("catalog-previous-" + stamp()))
        working.rename(STAGE)
    # Promote successfully extracted inputs for the next run without touching
    # the existing input files. Next --refresh can regenerate again.
    print((STAGE / "report.md").read_text(encoding="utf-8"))
    print(f"Candidate: {STAGE}")
    if args.refresh:
        print(f"Refreshed inputs retained at: {fresh}")


def apply():
    report = read_json(STAGE / "report.json")
    for p, k in ((ROOT / "items.json", "baseline_sha256"),
                 (ROOT / "manifest.json", "baseline_manifest_sha256"),
                 (STAGE / "items.json", "candidate_sha256"),
                 (STAGE / "manifest.json", "candidate_manifest_sha256")):
        if sha256(p) != report.get(k):
            raise ValueError(f"{p.name} changed since staging. Rebuild the candidate before applying.")
    rows = read_json(STAGE / "items.json")
    manifest = read_json(STAGE / "manifest.json")
    previous = read_json(ROOT / "items.json")
    result = validate(rows, previous, STAGE / "icons", manifest)
    names = sorted({r["icon"] for r in rows if r.get("icon")})
    root_icons = ROOT / "icons"
    root_icons.mkdir(exist_ok=True)
    for name in names:
        src = safe_file(STAGE / "icons", name)
        dest = root_icons / name
        if dest.exists() and (not safe_file(root_icons, name) or sha256(dest) != sha256(src)):
            raise ValueError(f"Existing icon differs: {name}; refusing to overwrite")
    backup = BUILD / "backups" / stamp()
    backup.mkdir(parents=True)
    for filename in ("items.json", "manifest.json"):
        shutil.copyfile(ROOT / filename, backup / filename)
    # Add icons first; never delete or replace old icons used by indexed pages.
    added = []
    try:
        for name in names:
            dest = root_icons / name
            if not dest.exists():
                shutil.copyfile(STAGE / "icons" / name, dest)
                added.append(name)
        for filename in ("items.json", "manifest.json"):
            temporary = ROOT / (filename + ".tmp")
            shutil.copyfile(STAGE / filename, temporary)
            temporary.replace(ROOT / filename)
    except Exception:
        for filename in ("items.json", "manifest.json"):
            shutil.copyfile(backup / filename, ROOT / filename)
        raise
    write_json(backup / "added_icons.json", added)
    print(f"Candidate applied locally. {result}; {len(added)} icon files added.")
    print(f"Backup: {backup}")
    print("Review git status and diff before publishing. No Git commit or push performed.")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        # PowerShell can use a non-Unicode legacy console.
        sys.stdout.reconfigure(errors="backslashreplace")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--game-dir", type=Path, help="ProjectZomboid directory (optional for local translation lookup)")
    p.add_argument("--translations-dir", type=Path, help="Optional explicit Translate directory, with TR/EN files")
    p.add_argument("--input-dir", type=Path, help="Directory of an earlier extraction (defaults to build)")
    p.add_argument("--refresh", action="store_true", help="Read the game files again (requires Pillow)")
    p.add_argument("--include-new", action="store_true", help="Include new non-hidden candidates in staged items.json")
    p.add_argument("--apply", action="store_true", help="Apply the reviewed candidate locally without publishing")
    args = p.parse_args()
    if args.refresh and args.input_dir:
        p.error("--refresh and --input-dir cannot be combined")
    if args.apply:
        if args.refresh or args.include_new or args.game_dir or args.translations_dir or args.input_dir:
            p.error("--apply is a separate step")
        apply()
    else:
        build(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
