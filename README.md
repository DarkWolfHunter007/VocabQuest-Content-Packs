# VocabQuest content packs

VocabQuest reads the [primary catalog](content/manifests.json) from `main` and uses [the root copy](manifests.json) as a fallback. Each entry points to `content/packs/<id>.json`. The app downloads eligible packs after unlock and caches them for offline play.

## Edit a pack

Use [Everyday English 1](content/packs/pack_everyday_1.json) as a working example. Edit the pack file, increase its integer `version` if already published, then run these commands from the repository root with Python 3.12. No external Python packages are required.

```sh
python3 scripts/validate_packs.py --write
python3 scripts/validate_packs.py
python3 -B -m unittest discover -s scripts -v
```

The first command checks every pack, then rebuilds both catalogs from the file contents. The second checks them without writing. Review the pack and both generated files in the same pull request. Merging to `main` makes content available to players.

See the [authoring guide](BUILD.md) for the schema, puzzle checks and Flutter integration test.

## Catalog

| Pack | Tier | Words | Crossword and search pairs |
| --- | --- | ---: | ---: |
| [Everyday English 1](content/packs/pack_everyday_1.json) | Easy | 20 | 4 |
| [Everyday English 2](content/packs/pack_everyday_2.json) | Medium | 20 | 4 |
| [Everyday English 3](content/packs/pack_everyday_3.json) | Hard | 20 | 4 |
| [Nature](content/packs/pack_nature_v1.json) | Easy | 6 | 1 |
| [Science](content/packs/pack_science_v1.json) | Medium | 6 | 1 |
| [Space](content/packs/pack_space_v1.json) | Medium | 6 | 1 |

The three original themed packs each have five crossword answers and one extra glossary term. The app builds playable word searches from the crossword answers, so that extra term is available only in the dictionary. New packs must teach each search target in its paired crossword.
