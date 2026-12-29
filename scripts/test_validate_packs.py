import json
import random
import string
import tempfile
import unittest
from pathlib import Path

from validate_packs import MAX_BYTES, catalog


class CatalogTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.packs = self.root / "content/packs"
        self.packs.mkdir(parents=True)
        self.primary = self.root / "content/manifests.json"
        self.alias = self.root / "manifests.json"
        source = Path(__file__).resolve().parents[1] / "content/packs/pack_everyday_1.json"
        self.pack = json.loads(source.read_text(encoding="utf-8"))
        self.path = self.save(self.pack)

    def save(self, pack):
        path = self.packs / (pack["id"] + ".json")
        path.write_bytes(json.dumps(pack, ensure_ascii=False).encode("utf-8"))
        return path

    def test_catalog_matches_actual_file_bytes_and_puzzles(self):
        rows = catalog(self.root, write=True)
        self.assertEqual(catalog(self.root), rows)
        self.assertEqual(self.primary.read_bytes(), self.alias.read_bytes())
        self.assertEqual(rows[0]["sizeBytes"], self.path.stat().st_size)
        self.assertEqual(rows[0]["wordCount"], len(self.pack["words"]))
        self.assertEqual(rows[0]["puzzleCount"], 2 * len(self.pack["crosswordPuzzles"]))

    def test_drift_in_either_catalog_fails(self):
        for target in [self.primary, self.alias]:
            with self.subTest(target=target):
                catalog(self.root, write=True)
                target.write_text("[]", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "stale"):
                    catalog(self.root)
                target.unlink()
                with self.assertRaisesRegex(ValueError, "missing"):
                    catalog(self.root)

    def test_bad_pack_cannot_overwrite_the_last_good_catalog(self):
        catalog(self.root, write=True)
        original = self.primary.read_bytes()
        for field, value in [
            ("version", True), ("version", 0), ("minAppVersion", "1.2"),
            ("minAppVersion", "1.0.0-beta"), ("difficulty", "Unknown"),
            ("words", {}), ("words", [None]), ("wordSearchPuzzles", []),
            ("isBuiltIn", True), ("crosswordPuzzles", 4),
        ]:
            with self.subTest(field=field, value=value):
                self.save({**self.pack, field: value})
                with self.assertRaises(ValueError):
                    catalog(self.root, write=True)
                self.assertEqual(self.primary.read_bytes(), original)
                self.assertEqual(self.alias.read_bytes(), original)

    def test_invalid_crossword_or_search_fails(self):
        for key, value, message in [
            ("levelId", "daily_12", "reserved"),
            ("clues", [], "clues"),
            ("targetWords", ["MOON"], "targetWords"),
        ]:
            with self.subTest(field=key):
                copy = json.loads(json.dumps(self.pack))
                copy["crosswordPuzzles"][0][key] = value
                self.save(copy)
                with self.assertRaisesRegex(ValueError, message):
                    catalog(self.root, write=True)
        self.pack["wordSearchPuzzles"][0]["wordsToFind"].pop()
        self.save(self.pack)
        with self.assertRaisesRegex(ValueError, "search must review"):
            catalog(self.root, write=True)

    def test_duplicate_level_ids_in_distinct_packs(self):
        self.save({**self.pack, "id": "pack_another"})
        with self.assertRaisesRegex(ValueError, "duplicate level"):
            catalog(self.root, write=True)

    def test_out_of_bounds_clue(self):
        self.pack["crosswordPuzzles"][0]["clues"][0]["startRow"] = -1
        self.save(self.pack)
        with self.assertRaisesRegex(ValueError, "startRow"):
            catalog(self.root, write=True)

    def test_duplicate_keys_and_oversized_files(self):
        self.path.write_bytes(b'{"id":"one","id":"two"}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            catalog(self.root, write=True)
        self.path.write_bytes(b" " * (MAX_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "exceeds"):
            catalog(self.root, write=True)

    def test_thousands_of_entries_partitioned_into_small_packs(self):
        self.path.unlink()
        distinct = set()
        for i in range(100):
            pack = json.loads(json.dumps(self.pack))
            pack["id"] = f"pack_{i:03}"
            # Vary spellings consistently across each test grid to preserve
            # intersections while checking 2,000 distinct synthetic entries.
            letters = string.ascii_uppercase
            mapping = str.maketrans(letters, "".join(random.Random(i).sample(letters, 26)))
            for word in pack["words"]:
                word["word"] = word["word"].translate(mapping)
                word["id"] = word["word"].lower()
                distinct.add(word["word"])
            for level in pack["crosswordPuzzles"] + pack["wordSearchPuzzles"]:
                level["levelId"] = f"p{i}_{level['levelId']}"
                for clue in level.get("clues", []):
                    clue["answer"] = clue["answer"].translate(mapping)
                key = "targetWords" if "clues" in level else "wordsToFind"
                level[key] = [word.translate(mapping) for word in level[key]]
            self.save(pack)
        self.assertEqual(len(distinct), 2000)
        generated = catalog(self.root, write=True)
        self.assertEqual(sum(row["wordCount"] for row in generated), 2000)
        self.assertEqual(len(generated), 100)
        self.assertEqual(catalog(self.root), generated)


if __name__ == "__main__":
    unittest.main()
