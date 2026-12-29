#!/usr/bin/env python3
"""Build or verify both VocabQuest catalogs from the pack JSON files."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024
MAX_WORDS = 2000
MAX_PUZZLES = 500
MAX_CLUES = 200
PACK_ID = re.compile(r"[a-z0-9_]{1,64}")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")
RESERVED = re.compile(r"(beginner|easy|medium|hard|expert|daily)_")
TIERS = {"beginner", "easy", "medium", "hard", "expert"}
METADATA = ("id", "version", "name", "description", "category", "difficulty")

# These three first editions shipped with one extra glossary term in the
# search metadata. The app derives actual hunts from the crossword answers.
LEGACY_EXTRAS = {
    ("pack_science_v1", 1, "science_ws_1"): {"COSMOS"},
    ("pack_nature_v1", 1, "nature_ws_1"): {"MEADOW"},
    ("pack_space_v1", 1, "space_ws_1"): {"QUASAR"},
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def text(obj, field, limit=120):
    value = obj.get(field)
    require(isinstance(value, str) and value.strip(), f"missing or empty {field}")
    # Dart String.length counts UTF-16 code units.
    require(len(value.encode("utf-16-le")) <= 2 * limit, f"{field} exceeds {limit} characters")
    return value


def integer(obj, field, low=1, high=2**31 - 1):
    value = obj.get(field)
    require(type(value) is int and low <= value <= high, f"{field} must be an integer in {low}..{high}")
    return value


def items(obj, field, limit):
    values = obj.get(field)
    require(isinstance(values, list) and 1 <= len(values) <= limit, f"expected 1..{limit} entries in {field}")
    require(all(isinstance(value, dict) for value in values), f"{field} entries must be objects")
    return values


def targets(obj, field):
    words = obj.get(field)
    require(isinstance(words, list) and 1 <= len(words) <= MAX_CLUES, f"invalid {field}")
    require(all(isinstance(word, str) for word in words), f"{field} must contain strings")
    require(len(set(words)) == len(words), f"duplicate target in {field}")
    return set(words)


def check_crossword(puzzle, glossary):
    width = integer(puzzle, "gridWidth", 3, 30)
    height = integer(puzzle, "gridHeight", 3, 30)
    answers, occupied, edges, grid = set(), set(), set(), {}
    for clue in items(puzzle, "clues", MAX_CLUES):
        answer = text(clue, "answer", 20)
        require(answer in glossary, f"unknown answer {answer!r}")
        require(answer not in answers, f"duplicate answer {answer!r}")
        answers.add(answer)
        text(clue, "clue", 1000)
        integer(clue, "number")
        direction = text(clue, "direction")
        require(direction in ("across", "down"), f"invalid direction for {answer}")
        dr, dc = (0, 1) if direction == "across" else (1, 0)
        row = integer(clue, "startRow", 0, height - 1)
        col = integer(clue, "startCol", 0, width - 1)
        cells = [(row + i * dr, col + i * dc) for i in range(len(answer))]
        for cell, letter in zip(cells, answer):
            require(cell[0] < height and cell[1] < width, f"{answer} runs off the grid")
            require((cell, direction) not in occupied, f"parallel overlap at {cell}")
            occupied.add((cell, direction))
            require(grid.setdefault(cell, letter) == letter, f"letter clash at {cell}")
        edges.update(zip(cells, cells[1:]))

    require(targets(puzzle, "targetWords") == answers, "targetWords must match the clues")
    for r, c in grid:
        for adjacent in [(r + 1, c), (r, c + 1)]:
            if adjacent in grid:
                require(((r, c), adjacent) in edges, f"unclued letters touching at {(r, c)}")

    # All adjacent cells are now known to share a clue.
    remaining = set(grid)
    stack = [remaining.pop()]
    while stack:
        r, c = stack.pop()
        for adjacent in [(r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]:
            if adjacent in remaining:
                remaining.remove(adjacent)
                stack.append(adjacent)
    require(not remaining, "disconnected crossword")
    return answers


def check_pack(path, level_ids):
    size = path.stat().st_size
    require(size <= MAX_BYTES, f"pack exceeds {MAX_BYTES} bytes")
    pack = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    require(isinstance(pack, dict), "pack must be a JSON object")
    pid = text(pack, "id", 64)
    require(PACK_ID.fullmatch(pid) and pid == path.stem, "unsafe ID or filename differs from ID")
    require(pack.get("isBuiltIn", False) is False, "remote pack cannot be built in")
    version = integer(pack, "version")
    text(pack, "name")
    text(pack, "category")
    text(pack, "description", 1000)
    require(text(pack, "difficulty").lower() in TIERS, "unknown pack difficulty")
    minimum = text(pack, "minAppVersion")
    require(VERSION.fullmatch(minimum), "minAppVersion must be X.Y.Z")

    glossary, word_ids = set(), set()
    for word in items(pack, "words", MAX_WORDS):
        term = text(word, "word", 20)
        require(re.fullmatch("[A-Z]{2,20}", term), f"{term!r} must use 2..20 uppercase letters")
        wid = text(word, "id")
        require(term not in glossary and wid not in word_ids, f"duplicate word or word ID for {term}")
        glossary.add(term)
        word_ids.add(wid)
        require(len(text(word, "definition", 1000).strip()) >= 5, f"short definition for {term}")
        text(word, "partOfSpeech")
        text(word, "phonetic")
        text(word, "exampleSentence", 1000)
        text(word, "category")
        require(text(word, "difficulty").lower() in TIERS, f"unknown difficulty for {term}")
        tags = word.get("tags", [])
        require(isinstance(tags, list) and all(isinstance(t, str) for t in tags), f"bad tags for {term}")

    crosswords = items(pack, "crosswordPuzzles", MAX_PUZZLES)
    searches = items(pack, "wordSearchPuzzles", MAX_PUZZLES)
    require(len(crosswords) == len(searches), "each crossword needs a matching search")
    require(len(crosswords) + len(searches) <= MAX_PUZZLES, "too many puzzles")
    taught = set()
    for number, (cw, search) in enumerate(zip(crosswords, searches), 1):
        for puzzle in (cw, search):
            level = text(puzzle, "levelId")
            require(not RESERVED.match(level), f"reserved level ID {level!r}")
            require(level not in level_ids, f"duplicate level ID {level!r}")
            level_ids.add(level)
            require(integer(puzzle, "levelNumber") == number, f"{level} should be level {number}")
            text(puzzle, "title")
            require(text(puzzle, "difficulty").lower() in TIERS, f"unknown difficulty for {level}")
            if "targetSecondsGoal" in puzzle:
                integer(puzzle, "targetSecondsGoal")
        try:
            answers = check_crossword(cw, glossary)
            size_limit = integer(search, "gridSize", 4, 25)
            if "requiredCrosswordStars" in search:
                integer(search, "requiredCrosswordStars", 0)
            words = targets(search, "wordsToFind")
            require(words <= glossary, "unknown search word")
            require(max(map(len, words)) <= size_limit, "search word longer than grid")
            extra = LEGACY_EXTRAS.get((pid, version, search["levelId"]), set())
            require(words == answers | extra, "search must review exactly the crossword answers")
            taught.update(answers | extra)
        except ValueError as error:
            raise ValueError(f"level {number}: {error}") from error
    require(glossary == taught, f"no crossword for {sorted(glossary - taught)}")

    entry = {key: pack[key] for key in METADATA}
    entry.update(wordCount=len(glossary), puzzleCount=len(crosswords) + len(searches),
                 minAppVersion=minimum, sizeBytes=size)
    return entry


def check_versions(root, base, entries):
    def previous(path):
        return subprocess.check_output(["git", "show", f"{base}:{path}"], cwd=root)

    require(re.fullmatch("[0-9a-f]{40}", base), "base must be a full commit SHA")
    old = json.loads(previous("content/manifests.json"))
    versions = {entry["id"]: entry["version"] for entry in entries}
    for entry in old:
        pid = entry["id"]
        if pid not in versions:
            continue
        path = f"content/packs/{pid}.json"
        if previous(path) != (root / path).read_bytes():
            require(versions[pid] > entry["version"], f"{pid} changed without a version increase")


def catalog(root, write=False, base=None):
    levels = set()
    entries = []
    for path in sorted((root / "content/packs").glob("*.json")):
        try:
            entries.append(check_pack(path, levels))
        except (ValueError, RecursionError) as error:
            raise ValueError(f"{path}: {error}") from error
    require(entries, "content/packs contains no JSON files")
    if base:
        check_versions(root, base, entries)
    output = (json.dumps(entries, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    require(len(output) <= MAX_BYTES, "manifest exceeds the app download limit")
    for path in (root / "content/manifests.json", root / "manifests.json"):
        if write:
            path.write_bytes(output)
        else:
            require(path.is_file() and path.read_bytes() == output,
                    f"{path} missing or stale. Run python3 scripts/validate_packs.py --write")
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("."))
    parser.add_argument("--write", action="store_true", help="regenerate both catalog files")
    parser.add_argument("--base", help="check pack version increases against a full Git commit SHA")
    args = parser.parse_args()
    try:
        entries = catalog(args.root, args.write, args.base)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 1
    words = sum(entry["wordCount"] for entry in entries)
    puzzles = sum(entry["puzzleCount"] for entry in entries)
    print(f"OK: {len(entries)} packs, {words} word entries, {puzzles} puzzles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
