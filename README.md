# tiktok-time-travel

Level pipeline for a spot-the-anachronism photo game: modern objects hidden in period
photographs. You describe scenes as data; the pipeline writes the prompts, generates the
images, has a vision model find each object and draw its box, lets a person approve or fix
the result, and exports game-ready level files.

```
content (YAML)  →  plan  →  generate  →  AI QA + boxes  →  human review  →  export
```

## Setup

```bash
pip install -r requirements.txt
export GEMINI_API_KEY=...        # from aistudio.google.com; or a network secret in cloud sessions
python -m ttt models             # check the key and see which image models you can use
```

## Everyday commands

```bash
python -m ttt validate                     # check content for mistakes (run after every edit)
python -m ttt plan   --era 1940s --show    # see object assignments and full prompts; no API calls
python -m ttt run    --era 1940s --budget 5   # generate + QA, stop after $5
python -m ttt status --era 1940s           # what is done, what needs attention, spend so far
python -m ttt sheet  --era 1940s           # one image with the best candidate of every scene + boxes
python -m ttt qa     --era 1940s           # re-check existing images after changing QA rules/model
python -m ttt prompts --era 1940s          # prompts/1940s.md: paste into ChatGPT/Gemini by hand
python -m ttt import  --era 1940s ~/Downloads/chatgpt/   # hand-made images (named <scene>.png) -> QA + boxes
python -m ttt review                       # http://localhost:8765 : approve / redraw boxes / redo
python -m ttt run    --era 1940s           # regenerates only scenes you marked redo
python -m ttt export --era 1940s           # approved levels -> dist/
python -m ttt music  --era 1940s --cocos game/assets/resources/music   # AI background music (Lyria)
```

Useful flags: `run --scene 03-diner` (one scene), `run --keep-passing` (after wording-only
prompt edits, keep images that already passed), `--model gemini-2.5-flash-image` (try a
cheaper model), `--provider fake` (offline placeholder images, free; good for testing).

Everything is idempotent: rerunning never regenerates a scene that already has a passing or
approved image for its current prompt. Editing a scene's text changes its prompt, so it is
generated again; older images stay and are marked as stale in review.

## Adding content

| To add | Edit | Notes |
|---|---|---|
| A scene | `content/scenes/<era>/<nn-name>.yaml` | List `objects:` with `where:` to curate, or leave them out and set `tags:` + `count:` to let the planner pick unused objects. |
| An object | `content/objects.yaml` | `since` is the year it became real; it can only appear in eras that end before that. Its look must be unmistakably modern in a grainy B&W photo. |
| Music | `music:` in `content/eras/<id>.yaml` | A shared `style` plus one prompt per track. Rerun `music`; only changed prompts are regenerated (~$0.08 a track with `lyria-3.5`). |
| An era | `content/eras/<id>.yaml` | Style, rules and the list of ambiguous items for that period. Then add `content/scenes/<id>/`. |

`validate` enforces: 5-8 objects per scene, every object is a true anachronism for the era,
and no object is used twice in one era. The planner raises a clear error when the object
library runs out for a scene's tags, which means it is time to add objects.

## Output

```
dist/manifest.json                     eras -> level list (game loads this first)
dist/levels/<era>/<scene>.json         image, objects with boxes [x, y, w, h] in 0-1, names, facts
dist/images/<era>/<scene>.webp         1536 px wide, plus .thumb.webp
```

Set `export.base_url` in `pipeline.yaml` to the CDN address before uploading `dist/`, so the
game can fetch new levels without an app update.

## The game

`game/` is a Cocos Creator 3.8.8 project that plays the exported levels. See
[game/README.md](game/README.md) for opening it locally. To refresh its levels:

```bash
python -m ttt export --era 1940s --cocos game/assets/resources/levels --include-passing
```

## Layout

```
pipeline.yaml        models, sizes, QA thresholds, prices
content/             eras, objects, scenes (the only thing you edit day to day)
ttt/                 pipeline code (planner, providers, runner, review UI, export)
work/                generated candidates, QA results, review decisions (gitignored)
dist/                export output (gitignored)
tests/               python -m pytest
game/                Cocos Creator project (scripts, exported levels, its own tests)
```
