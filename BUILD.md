# Build and review a VocabQuest pack

## 1. Choose vocabulary and a stable identity

Start with [Everyday English 1](content/packs/pack_everyday_1.json). Twenty words in four sets of five make a convenient review unit. Split larger collections into independently downloadable packs. A thousand words at that size means 50 packs. Each file must stay within 2 MiB, 2,000 glossary entries and 500 puzzles including both modes. Each full catalog must also fit within 2 MiB.

Use `content/packs/<id>.json`. Choose an ID of 1–64 lowercase ASCII letters, digits and underscores. Keep it stable because unlocks and downloads use the ID. Preserve existing level IDs and order when adding levels so existing players keep the same progression. Avoid duplicate headwords across packs because the app indexes the dictionary by spelling.

For each word, write a short definition that distinguishes it from plausible alternatives. Include an example that demonstrates the intended sense. Review the difficulty, pronunciation, part of speech and classroom suitability with a human reader. The Python checks cover structure and layout. The app also filters blocked terms when validating a download.

## 2. Fill in the JSON

Save UTF-8 with LF line endings. The working example above shows a complete, validated layout. Do not include comments or duplicate keys.

### Pack fields

| Field | Requirement |
| --- | --- |
| `id` | Match the filename without the extension. |
| `version` | Positive integer. Start at 1. Increment whenever a published file changes, including corrections. |
| `minAppVersion` | Minimum compatible app release as `X.Y.Z`, such as `1.0.0`. Exclude build numbers and prerelease suffixes. |
| `name`, `category`, `description` | Player-facing labels and a short description. Short fields allow 120 UTF-16 code units and descriptions allow 1,000. |
| `difficulty` | Beginner, Easy, Medium, Hard or Expert. The tier check ignores case. |
| `isBuiltIn` | Set to `false`. |
| `words` | One glossary entry per spelling and ID. |
| `crosswordPuzzles`, `wordSearchPuzzles` | Two nonempty arrays in play order, paired by position. |

### Word fields

```json
{
  "id": "adapt",
  "word": "ADAPT",
  "partOfSpeech": "v.",
  "phonetic": "/əˈdæpt/",
  "definition": "To change how you act when conditions change.",
  "exampleSentence": "We had to adapt our plans when the rain started.",
  "difficulty": "medium",
  "category": "Everyday English",
  "tags": ["everyday", "verb"]
}
```

Use 2–20 uppercase A–Z letters. The definition must have at least five characters. Both the definition and example allow up to 1,000 UTF-16 code units. Tags are an optional list of strings. Choose the word's tier independently from the pack's overall difficulty.

### Paired puzzle fields

Both puzzles need a `levelId`, a one-based `levelNumber`, `title` and `difficulty`. Give each level a unique ID across the entire catalog and both modes. Avoid the reserved prefixes `beginner_`, `easy_`, `medium_`, `hard_`, `expert_` and `daily_`. For example, pair `travel_cw_1` with `travel_ws_1`. Both have level number 1.

For a crossword, supply `gridWidth` and `gridHeight` from 3 to 30, plus 1–200 `clues`. Each clue needs a positive `number`, a `direction` of `across` or `down`, a `clue`, an `answer` from the glossary and zero-based `startRow` and `startCol`. Keep each answer inside the grid. Across and down clues must agree on shared letters. All words must connect. The validator also rejects parallel overlaps and touching letters that form an unclued word.

Set `targetWords` to the unique answers. Use the same set in the paired search's `wordsToFind`. Set `gridSize` from 4 to 25, at least as long as the longest word. All glossary words need a crossword. The validator preserves the existing version 1 exceptions for COSMOS, MEADOW and QUASAR. If revising one of those three packs, teach the additional term in a crossword too.

Optional `targetSecondsGoal` must be positive. The search's optional `requiredCrosswordStars` must be nonnegative. The app derives hunts and progression from its crossword data. Check actual play before promising specific timers or unlock thresholds.

## 3. Generate and validate the catalogs

Run from this repository root with Python 3.12. On Windows `py -3.12` can replace `python3`.

```sh
python3 scripts/validate_packs.py --write
python3 scripts/validate_packs.py
python3 -B -m unittest discover -s scripts -v
```

The generator orders the packs by filename and writes identical primary and fallback catalogs. Each entry copies the pack metadata and adds `wordCount`, `puzzleCount` and the exact file length as `sizeBytes`. Review both generated files. Removing or renaming a source file removes its old catalog entry.

The pull request workflow checks that every changed, published pack has a higher version than its base. To check locally, supply the full base commit SHA to `python3 scripts/validate_packs.py --base <sha>`.

## 4. Check in the app and publish

With the app and this repository checked out as siblings, run the following from the app root on the development version that includes the integration test.

```sh
flutter test --dart-define=VOCABQUEST_PACK_ROOT=../VocabQuest-Content-Packs test/content_pipeline_test.dart
```

The integration test opens both catalogs and every listed pack, checks the target app's compatibility, and runs its actual text and puzzle validator. For packs requiring a newer app, run the test against that app release. Older clients may predate minimum-version filtering.

Review the crossword and hunt on a device. Confirm the clue teaches the answer, the level is playable, the next level unlocks correctly and a downloaded pack works offline. Submit the pack and both manifests together for review. The app reads `main` over HTTPS from `content/manifests.json`, falls back to `manifests.json`, and fetches `content/packs/<id>.json`. A merge publishes those files to players. To roll back a bad pack, restore its earlier content and use a new, higher version.
