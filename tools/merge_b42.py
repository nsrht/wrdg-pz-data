"""Merge a local Build 42 extraction into the existing WRDG catalog.

All writes go to the supplied staging directory. No network access.
"""
import collections
import hashlib
import json
import math
import re
import shutil
import struct
import zlib
from pathlib import Path
from urllib.parse import quote

CDN = "https://cdn.jsdelivr.net/gh/nsrht/wrdg-pz-data@main/"
ID = re.compile(r"^[A-Za-z0-9_]+\.[A-Za-z0-9_-]+$")
# Keep game units and field names. Missing values are never treated as zero.
NUMERIC = set("""
Weight WeightEmpty WeaponWeight WeightModifier HungerChange ThirstChange Calories
Carbohydrates Lipids Proteins DaysFresh DaysTotallyRotten MinutesToCook MinutesToBurn
UnhappyChange BoredomChange StressChange EnduranceChange fatigueChange
FoodSicknessChange PoisonPower AlcoholPower Insulation WindResistance WaterResistance
ScratchDefense BiteDefense BulletDefense CorpseSicknessDefense NeckProtectionModifier
ConditionMax ConditionLowerChanceOneIn ConditionLowerStandard ConditionLowerOffroad
Capacity MaxCapacity MaxItemSize WeightReduction RunSpeedModifier CombatSpeedModifier
VisionModifier HearingModifier DiscomfortModifier MinDamage MaxDamage MaxHitcount
MinRange MaxRange CriticalChance CritDmgMultiplier Swingtime MinimumSwingtime
DoorDamage TreeDamage WeaponLength KnockdownMod PushBackMod MinAngle Aimingtime
Reloadtime RecoilDelay HitChance MaxAmmo ClipSize JamGunChance Projectilecount
LightDistance LightStrength SoundRadius BandagePower UseDelta MetalValue
NumberOfPages LvlSkillTrained NumLevelsTrained Sharpness FireFuelRatio
FireStartingEnergy FireStartingChance TransferRate RainFactor MaxHitPoints
BrakeForce brakeForce wheelFriction engineLoudness suspensionDamping suspensionCompression
painReduction fluReduction ReduceInfectionPower
""".split())
BOOLEAN = set("""
IsCookable DangerousUncooked GoodHot BadCold BadInMicrowave CantBeFrozen CantEat
CanHaveHoles TwoHandWeapon IsAimedFirearm IsAimedHandWeapon Ranged CanStoreWater
CanBandage Medical RequiresEquippedBothHands UseWhileEquipped ConditionAffectsCapacity
CanStack IsWaterSource UsesBattery IsPortable IsTelevision CanBeWrite
Packaged CannedFood RemoveUnhappinessWhenCooked RemoveNegativeEffectOnCooked
""".split())
TEXT = set("""
SkillTrained book_subject magazine_subject FoodType EatType FabricType BodyLocation
SubCategory DamageCategory AmmoType MagazineType Tags Categories LearnedRecipes
Researchablerecipes ResearchableRecipes ReplaceOnUse ReplaceOnDeplete ReplaceOnCooked
ReplaceOnRotten EvolvedRecipeName EvolvedRecipe FishingLure AnimalFeedType
AttachmentType ContainerName VehicleType MechanicsItem PartType Material FireMode
""".split())
UNPARSEABLE = object()


def read_json(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        return json.load(f)


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, separators=(",", ":"), allow_nan=False)
        f.write("\n")


def sha256(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()


def single_string(value):
    if isinstance(value, list):
        s = [single_string(x) for x in value]
        return s[0] if s and all(x == s[0] for x in s) else ""
    return value.strip() if isinstance(value, str) else ""


def typed(key, value):
    if isinstance(value, list):
        if key in TEXT:
            values = [single_string(v) for v in value]
            return list(dict.fromkeys(x.strip() for v in values for x in (v.split(";") if key in {"Tags", "LearnedRecipes", "Researchablerecipes", "ResearchableRecipes"} else [v]) if x.strip())) or UNPARSEABLE
        value = single_string(value)
    if key in NUMERIC:
        if isinstance(value, bool):
            return UNPARSEABLE
        try:
            n = float(value)
            if not math.isfinite(n):
                return UNPARSEABLE
            return int(n) if n.is_integer() else n
        except (ValueError, TypeError, OverflowError):
            return UNPARSEABLE
    if key in BOOLEAN:
        if isinstance(value, bool):
            return value
        return {"true": True, "false": False}.get(str(value).strip().lower(), UNPARSEABLE)
    if key in TEXT:
        if key in {"Tags", "LearnedRecipes", "Researchablerecipes", "ResearchableRecipes"}:
            return [s.strip() for s in single_string(value).split(";") if s.strip()] or UNPARSEABLE
        return single_string(value) or UNPARSEABLE
    return UNPARSEABLE


def hidden(row):
    value = row.get("hidden", row.get("Hidden", ""))
    if isinstance(value, bool):
        return value
    if isinstance(value, list):
        return any(str(v).strip().lower() in {"true", "1"} for v in value)
    return str(value).strip().lower() in {"true", "1"}


def catalog_ids(row):
    return {x for x in (row.get("id"), row.get("game_id"), *(row.get("aliases") or []))
            if isinstance(x, str) and ID.fullmatch(x)}


def load_raw(rows):
    groups = collections.defaultdict(list)
    for row in rows:
        if not isinstance(row, dict) or not ID.fullmatch(str(row.get("_full_id", ""))):
            raise ValueError("Invalid row or _full_id in items_b42.json")
        groups[row["_full_id"]].append(row)
    result, duplicates, conflicts = {}, {}, {}
    for gid, entries in sorted(groups.items()):
        signatures = {json.dumps({k: v for k, v in r.items() if k != "_source_file"},
                                 sort_keys=True, ensure_ascii=False) for r in entries}
        if len(entries) > 1:
            duplicates[gid] = len(entries)
        if len(signatures) != 1:
            conflicts[gid] = [str(r.get("_source_file", "")) for r in entries]
        else:
            result[gid] = sorted(entries, key=lambda r: str(r.get("_source_file", "")))[0]
    return result, duplicates, conflicts


class Translations:
    def __init__(self, game_dir, extra_dir, raw_ids):
        self.names = {"EN": collections.defaultdict(set), "TR": collections.defaultdict(set)}
        self.short_count = collections.Counter(x.split(".", 1)[1] for x in raw_ids)
        self.files = {"EN": [], "TR": []}
        roots = []
        if game_dir:
            roots.append(Path(game_dir) / "media" / "lua" / "shared" / "Translate")
        if extra_dir:
            roots.append(Path(extra_dir))
        paths = set()
        for root in roots:
            if root.is_dir():
                paths.update(p for p in root.rglob("*") if p.is_file()
                             and "itemname" in p.stem.lower() and p.suffix.lower() in {".txt", ".json"})
        for p in sorted(paths):
            language = next((part.upper() for part in reversed(p.parts)
                             if part.upper() in self.names), None)
            if language is None:
                suffix = p.stem.rsplit("_", 1)[-1].upper()
                language = suffix if suffix in self.names else None
            if not language:
                continue
            try:
                s = p.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                s = p.read_text(encoding="cp1254" if language == "TR" else "cp1252", errors="replace")
            pairs = []
            if p.suffix.lower() == ".json":
                def visit(obj):
                    if isinstance(obj, dict):
                        for k, v in obj.items():
                            if isinstance(v, dict):
                                visit(v)
                            elif isinstance(v, str):
                                pairs.append((k, v))
                try:
                    visit(json.loads(s))
                except ValueError:
                    continue
            else:
                pairs = re.findall(r'(?m)["\']?(ItemName_[A-Za-z0-9_.-]+)["\']?\s*=\s*"((?:\\.|[^"\\])*)"', s)
            for key, value in pairs:
                key = key.removeprefix("ItemName_")
                value = value.replace(r'\"', '"').replace(r"\\", "\\").strip()
                if value and "\ufffd" not in value and re.fullmatch(r"[A-Za-z0-9_.-]+", key):
                    self.names[language][key].add(value)
            self.files[language].append(p.name)

    def get(self, language, gid):
        names = self.names[language]
        values = names.get(gid, set())
        if not values and self.short_count[gid.split(".", 1)[1]] == 1:
            values = names.get(gid.split(".", 1)[1], set())
        return next(iter(values)) if len(values) == 1 else ""


def safe_file(directory, name):
    if not isinstance(name, str) or not name or name != Path(name).name or "/" in name or "\\" in name:
        return None
    parent = Path(directory).resolve()
    path = parent / name
    return path if path.is_file() and path.resolve().parent == parent else None


def is_png(path):
    if not path:
        return False
    try:
        with path.open("rb") as f:
            if f.read(8) != b"\x89PNG\r\n\x1a\n":
                return False
            first, has_data = True, False
            while True:
                header = f.read(8)
                if len(header) != 8:
                    return False
                length, kind = struct.unpack(">I4s", header)
                if length > 32 * 1024 * 1024:
                    return False
                data, crc = f.read(length), f.read(4)
                if len(data) != length or len(crc) != 4 or zlib.crc32(kind + data) != struct.unpack(">I", crc)[0]:
                    return False
                if first:
                    if kind != b"IHDR" or length != 13 or not all(struct.unpack(">II", data[:8])):
                        return False
                    first = False
                if kind == b"IDAT":
                    has_data = True
                if kind == b"IEND":
                    return has_data and length == 0 and not f.read(1)
    except OSError:
        return False



class Icons:
    def __init__(self, index, raw_dir, prior_dir, out):
        self.index = index
        self.fold = collections.defaultdict(list)
        for name in index:
            self.fold[name.casefold()].append(name)
        self.raw_dir, self.prior_dir, self.out = raw_dir, prior_dir, out
        self.cache = {}
        out.mkdir(parents=True, exist_ok=True)

    def resolve(self, value):
        value = single_string(value)
        if not value:
            return None, "no_icon"
        value = value.removesuffix(".png")
        keys = [value] if value.startswith("Item_") else ["Item_" + value, value]
        chosen = next((k for k in keys if k in self.index), None)
        if not chosen:
            for k in keys:
                options = self.fold.get(k.casefold(), [])
                if len(options) > 1:
                    return None, "ambiguous_case"
                if options:
                    chosen = options[0]
                    break
        if not chosen:
            return None, "no_index_match"
        info = self.index[chosen]
        name = info.get("file") if isinstance(info, dict) else None
        if chosen in self.cache:
            return self.cache[chosen]
        path = safe_file(self.raw_dir, name)
        if not is_png(path):
            return None, "missing_or_invalid_png"
        digest = sha256(path)[:16]
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", chosen)[:70].strip("_").lower() or "item"
        filename = f"b42_{stem}_{digest}.png"
        dest = self.out / filename
        if not dest.exists():
            shutil.copyfile(path, dest)
        self.cache[chosen] = filename, "b42"
        return self.cache[chosen]

    def keep(self, name):
        if not name:
            return
        path = safe_file(self.prior_dir, name)
        if not is_png(path):
            raise ValueError(f"Existing catalog icon missing/invalid: {name}")
        dest = self.out / name
        if not dest.exists():
            shutil.copyfile(path, dest)


def merge(previous, raw_rows, icon_index, raw_dir, prior_dir, stage, game_dir=None,
          translation_dir=None, include_new=False):
    raw, duplicates, conflicts = load_raw(raw_rows)
    if not raw:
        raise ValueError("No valid local item definitions")
    translations = Translations(game_dir, translation_dir, set(raw) | set(conflicts))
    icons = Icons(icon_index, raw_dir, prior_dir, stage / "icons")
    owners = collections.defaultdict(set)
    for row in previous:
        for gid in catalog_ids(row):
            owners[gid].add(row["id"])
    existing = {row["id"] for row in previous}
    if len(existing) != len(previous):
        raise ValueError("Existing catalog has duplicate ids")
    changes, misses, ambiguous, new_rows, skipped_hidden = [], [], [], [], []
    bad_fields, coverage, counts = collections.Counter(), collections.Counter(), collections.Counter()
    missing_icons = collections.defaultdict(list)

    def enrich(row, source, method, *, new=False):
        gid = source["_full_id"]
        stats = {}
        for k in sorted(NUMERIC | BOOLEAN | TEXT):
            if k in source:
                val = typed(k, source[k])
                if val is UNPARSEABLE:
                    bad_fields[k] += 1
                else:
                    stats[k] = val
        item_type = single_string(source.get("ItemType") or source.get("Type"))
        display_category = single_string(source.get("DisplayCategory"))
        b42 = {"source_id": gid, "source_file": str(source.get("_source_file", "")).replace("\\", "/").split("/")[-1],
               "match": method, "hidden": hidden(source), "stats": stats}
        if new or row.get("b42", {}).get("review_required"):
            b42["review_required"] = True
        row["b42"] = b42
        if item_type:
            row["item_type"] = item_type
        if display_category:
            row["display_category"] = display_category
        if "Weight" in stats:
            row["weight"] = stats["Weight"]
        translated = False
        # Shared game_id records have deliberately disambiguated names. Never fill
        # their blanks with a generic media item name.
        if not row.get("name_tr") and (new or (gid == row["id"] and len(owners[gid]) == 1)):
            name = translations.get("TR", gid)
            if name:
                row["name_tr"] = name
                translated = True
        filename, reason = icons.resolve(source.get("Icon"))
        if filename:
            row.update(icon=filename, icon_source="b42-texturepack", icon_url=CDN + "icons/" + quote(filename))
        else:
            missing_icons[reason].append(gid)
        return translated, reason

    def find(row):
        gid = row.get("game_id") or row["id"]
        if gid in conflicts or row["id"] in conflicts:
            return None, "conflicting_raw_id"
        if gid in raw:
            return raw[gid], "game_id" if gid != row["id"] else "id"
        aliases = [a for a in row.get("aliases", []) if a in raw or a in conflicts]
        if len(aliases) == 1 and aliases[0] in raw and len(owners[aliases[0]]) == 1:
            return raw[aliases[0]], "alias"
        if aliases:
            return None, "ambiguous_alias"
        return None, "not_found"

    merged = []
    for original in previous:
        row = dict(original)
        source, method = find(row)
        if source:
            counts["matched_" + method] += 1
            translated, reason = enrich(row, source, method)
            if translated:
                counts["translations_added"] += 1
            if row["b42"]["hidden"]:
                counts["existing_hidden"] += 1
            changed = sorted(k for k in set(original) | set(row) if original.get(k) != row.get(k))
            if changed:
                changes.append({"id": row["id"], "source_id": source["_full_id"], "fields": changed})
        else:
            # Keep original record even when absent, but don't claim current B42 stats.
            if "b42" in row:
                row["b42"] = dict(row["b42"], status="unverified_current_build")
            misses.append({"id": row["id"], "reason": method})
            if method != "not_found":
                ambiguous.append(row["id"])
        if row.get("icon_source") != "b42-texturepack" or not (stage / "icons" / row.get("icon", "")).is_file():
            icons.keep(row.get("icon"))
        merged.append(row)

    for gid, src in sorted(raw.items()):
        if gid in owners or gid in existing:
            continue
        if hidden(src):
            skipped_hidden.append(gid)
            continue
        short = gid.split(".", 1)[1]
        name_en = translations.get("EN", gid) or short
        row = {"id": gid, "aliases": [], "name": name_en, "name_en": name_en,
               "name_tr": "", "category": single_string(src.get("DisplayCategory")),
               "type": "", "display_category": "", "weight": None, "icon": "",
               "icon_source": "", "wiki_url": "", "icon_url": ""}
        enrich(row, src, "new", new=True)
        new_rows.append(row)
    if include_new:
        merged.extend(new_rows)

    for row in merged:
        if row.get("b42", {}).get("status") != "unverified_current_build":
            coverage.update(row.get("b42", {}).get("stats", {}).keys())
    count_b42 = sum(r.get("icon_source") == "b42-texturepack" and bool(r.get("icon")) for r in merged)
    all_icons = sum(bool(r.get("icon")) for r in merged)
    summary = {
        "previous_items": len(previous), "raw_items": len(raw_rows), "unique_raw_ids": len(raw) + len(conflicts),
        "conflicting_raw_ids": len(conflicts), "duplicate_raw_ids": len(duplicates),
        "matched_existing": len(previous) - len(misses), "matched_id": counts["matched_id"],
        "matched_game_id": counts["matched_game_id"], "matched_alias": counts["matched_alias"],
        "unmatched_existing": len(misses), "ambiguous_existing": len(ambiguous),
        "changed_existing": len(changes), "existing_hidden": counts["existing_hidden"],
        "translations_added": counts["translations_added"], "new_candidates": len(new_rows),
        "new_candidates_missing_tr": sum(not r["name_tr"] for r in new_rows),
        "new_hidden_excluded": len(skipped_hidden), "new_included": len(new_rows) if include_new else 0,
        "previous_with_icon": sum(bool(r.get("icon")) for r in previous),
        "candidate_items": len(merged), "candidate_with_icon": all_icons, "candidate_with_b42_icon": count_b42,
        "candidate_with_tr": sum(bool(r.get("name_tr")) for r in merged),
    }
    report = {"summary": summary, "translations_files": translations.files, "stats_coverage": dict(coverage.most_common()),
              "unparsed_fields": dict(bad_fields.most_common()), "changed": changes, "unmatched": misses,
              "duplicate_raw_ids": duplicates, "conflicting_raw_ids": conflicts, "new_hidden_excluded": skipped_hidden,
              "new_ids": [r["id"] for r in new_rows],
              "unmatched_icons": {k: sorted(set(v)) for k, v in missing_icons.items()}}
    return merged, new_rows, report
