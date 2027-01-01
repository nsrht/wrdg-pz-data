import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from merge_b42 import CDN, merge
from parse_items import parse_file
from validate import validate


def png(path):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" +
                     chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) +
                     chunk(b"IDAT", zlib.compress(b"\0\x11\x22\x33")) + chunk(b"IEND", b""))


def item(gid, **extra):
    row = dict(id=gid, aliases=[], name=gid, name_en=gid, name_tr="", category="original",
               type="legacy", display_category="", weight=None, icon="", icon_source="",
               wiki_url="https://example.org/" + gid, icon_url="")
    row.update(extra)
    return row


def source(gid, **extra):
    return dict(_full_id=gid, _source_file="fixture.txt", ItemType="base:fixture",
                DisplayCategory="Test", **extra)


class CatalogTests(unittest.TestCase):
    def test_merge_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            icons, old, stage = [path / x for x in ("raw", "old", "stage")]
            for d in (icons, old, stage):
                d.mkdir()
            png(icons / "Item_A.png")
            png(old / "legacy.png")
            lang = path / "Translate" / "TR"
            lang.mkdir(parents=True)
            (lang / "ItemName_TR.txt").write_text('ItemName_Base.A = "Deneme",\nItemName_Base.New = "Yeni",\n', encoding="utf-8")
            baseline = [
                item("Base.A"),
                item("Base.Media", name_tr="Parça 1"),
                item("Base.Media__2", game_id="Base.Media", name_tr="Parça 2"),
                item("Base.Missing", icon="legacy.png", icon_source="b41-texturepack", icon_url=CDN+"icons/legacy.png"),
                item("Base.Alias", aliases=["Base.Other"]),
                item("Base.Conflicted"),
                item("Base.Ambiguous", aliases=["Base.Multi1", "Base.Multi2"]),
            ]
            raw = [source("Base.A", Weight="0.2", Icon="A", Calories="12", HungerChange="-0.1", IsCookable="true"),
                   source("Base.Media", Weight="1", Icon="A"), source("Base.Other", Weight="2"),
                   source("Base.New", Icon="A"), source("Base.Hidden", hidden="true"),
                   source("Base.Conflicted", Weight="2"), source("Base.Conflicted", Weight="3"),
                   source("Base.Multi1"), source("Base.Multi2")]
            index = {"Item_A": {"file": "Item_A.png", "pack": "fixture"}}
            rows, new, report = merge(baseline, raw, index, icons, old, stage, translation_dir=path / "Translate")
            self.assertEqual([r["id"] for r in rows], [r["id"] for r in baseline])
            self.assertEqual(report["summary"]["matched_existing"], 4)
            self.assertEqual(report["summary"]["conflicting_raw_ids"], 1)
            self.assertEqual([r["id"] for r in new], ["Base.New"])
            self.assertEqual(rows[0]["name_tr"], "Deneme")
            self.assertEqual(new[0]["name_tr"], "Yeni")
            self.assertEqual(rows[0]["item_type"], "base:fixture")
            self.assertEqual(rows[0]["weight"], 0.2)
            self.assertIs(rows[0]["b42"]["stats"]["IsCookable"], True)
            self.assertEqual(rows[1]["name_tr"], "Parça 1")
            self.assertEqual(rows[2]["name_tr"], "Parça 2")
            self.assertEqual(rows[2]["b42"]["source_id"], "Base.Media")
            self.assertEqual(rows[3]["icon"], "legacy.png")
            self.assertEqual(rows[4]["b42"]["match"], "alias")
            self.assertNotIn("b42", rows[5])
            self.assertNotIn("b42", rows[6])
            self.assertEqual(validate(rows + new, baseline, stage / "icons")["errors"], 0)
            self.assertEqual(len(new[0]["icon"]), len(rows[0]["icon"]))
            (stage / "icons" / rows[0]["icon"]).write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                validate(rows, baseline, stage / "icons")

    def test_parse_direct_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.txt"
            path.write_text("""module Base {
            /* item Fake { Weight=999, } */
            item Demo {
              ItemType=base:test, Weight=0.2,
              fluid { Weight=500, }
              Icon=Demo,
              Tags=base:x;base:y,
              // Type=obsolete,
            }
            }""", encoding="utf-8")
            out = parse_file(path)
            self.assertEqual(len(out), 1)
            self.assertEqual(out[0]["_full_id"], "Base.Demo")
            self.assertEqual(out[0]["Weight"], "0.2")
            self.assertEqual(out[0]["ItemType"], "base:test")
            self.assertEqual(out[0]["Icon"], "Demo")


if __name__ == "__main__":
    unittest.main()
