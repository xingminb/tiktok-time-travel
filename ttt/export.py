"""Turn approved scenes into game-ready levels.

dist/
  manifest.json                    every era and its level ids (the game reads this first)
  levels/<era>/<scene>.json        image urls + object boxes (normalized 0-1) + names/facts
  images/<era>/<scene>.webp        full image
  images/<era>/<scene>.thumb.webp  thumbnail for level select
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from .content import Library
from .planner import load_plan
from .runner import candidates, load_review, read_json, write_json

LEVEL_FORMAT = 1


class ExportError(RuntimeError):
    pass


def _url(base: str, rel: str) -> str:
    return f"{base.rstrip('/')}/{rel}" if base else rel


def _save_webp(src: Path, dst: Path, width: int, quality: int) -> tuple[int, int]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        im.save(dst, "WEBP", quality=quality, method=6)
        return im.width, im.height


def export_era(cfg: dict, root: Path, era_id: str, log=print) -> dict:
    root = Path(root)
    lib = Library(root / cfg["paths"]["content"])
    work, dist = root / cfg["paths"]["work"], root / cfg["paths"]["dist"]
    ec = cfg["export"]
    era = lib.era(era_id)
    plan = load_plan(work, era_id)
    scenes = {s.id: s for s in lib.scenes(era_id)}
    exported, skipped = [], []

    for sid, entry in plan["scenes"].items():
        sdir = work / era_id / sid
        review = load_review(sdir)
        if review["status"] != "approved":
            skipped.append((sid, review["status"]))
            continue
        cands = {c["file"]: c for c in candidates(sdir)}
        cand = cands.get(review.get("candidate"))
        if cand is None:
            raise ExportError(f"{sid}: approved candidate '{review.get('candidate')}' not found")
        qa_boxes = {o["id"]: o["box"] for o in (cand.get("qa") or {}).get("objects", [])}
        edited = review.get("boxes", {})
        objects = []
        for a in entry["objects"]:
            box = edited.get(a["id"]) or qa_boxes.get(a["id"])
            if not box:
                raise ExportError(f"{sid}: no box for '{a['id']}'; draw it in review first")
            o = lib.objects[a["id"]]
            objects.append({"id": o.id, "name": o.name, "fact": o.fact, "since": o.since,
                            "box": [round(v, 4) for v in box]})

        img_rel = f"images/{era_id}/{sid}.webp"
        thumb_rel = f"images/{era_id}/{sid}.thumb.webp"
        w, h = _save_webp(sdir / cand["file"], dist / img_rel, ec["width"], ec["quality"])
        _save_webp(sdir / cand["file"], dist / thumb_rel, ec["thumb_width"], ec["quality"])
        s = scenes[sid]
        level = {
            "format": LEVEL_FORMAT, "id": sid, "era": era_id, "year": s.year, "title": s.title,
            "image": {"src": _url(ec["base_url"], img_rel), "thumb": _url(ec["base_url"], thumb_rel),
                      "width": w, "height": h},
            "objects": objects,
            "traps": review.get("traps", []),
            "source": {"candidate": cand["file"], "model": cand.get("model"),
                       "prompt_hash": cand.get("prompt_hash")},
        }
        write_json(dist / "levels" / era_id / f"{sid}.json", level)
        exported.append(sid)
        log(f"  exported {sid} ({w}x{h}, {len(objects)} objects)")

    mpath = dist / "manifest.json"
    manifest = read_json(mpath, {"format": LEVEL_FORMAT, "eras": {}})
    manifest["eras"][era_id] = {
        "label": era.label,
        "levels": [{"id": sid, "url": _url(ec["base_url"], f"levels/{era_id}/{sid}.json"),
                    "title": scenes[sid].title} for sid in sorted(exported)],
    }
    manifest["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(mpath, manifest)
    return {"exported": exported, "skipped": skipped, "manifest": str(mpath)}
