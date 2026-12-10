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
from .runner import best_candidate, candidates, load_review, read_json, write_json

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


def _collect(lib: Library, work: Path, era_id: str, include_passing: bool):
    """Yield (scene_id, candidate, objects, traps) for every exportable scene, plus skips.

    Approved scenes use the reviewer's candidate and edited boxes. With include_passing,
    scenes not yet reviewed (but not rejected) fall back to their best QA-passing image:
    handy for playtesting before review, never for a release.
    """
    plan = load_plan(work, era_id)
    out, skipped = [], []
    for sid, entry in plan["scenes"].items():
        sdir = work / era_id / sid
        review = load_review(sdir)
        if review["status"] == "approved":
            cand = {c["file"]: c for c in candidates(sdir)}.get(review.get("candidate"))
            if cand is None:
                raise ExportError(f"{sid}: approved candidate '{review.get('candidate')}' not found")
            edited = review.get("boxes", {})
        elif include_passing and review["status"] != "rejected":
            cand = best_candidate(sdir, prefer_hash=entry.get("prompt_hash"))
            if not cand or not cand["qa"]["passed"]:
                skipped.append((sid, "no passing image"))
                continue
            edited = {}
        else:
            skipped.append((sid, review["status"]))
            continue
        qa_boxes = {o["id"]: o["box"] for o in (cand.get("qa") or {}).get("objects", [])}
        objects = []
        for a in entry["objects"]:
            box = edited.get(a["id"]) or qa_boxes.get(a["id"])
            if not box:
                raise ExportError(f"{sid}: no box for '{a['id']}'; draw it in review first")
            o = lib.objects[a["id"]]
            objects.append({"id": o.id, "name": o.name, "fact": o.fact, "since": o.since,
                            "box": [round(v, 4) for v in box]})
        out.append((sid, sdir / cand["file"], cand, objects, review.get("traps", [])))
    return out, skipped


def _level(scene, era_id: str, image: dict, objects: list, traps: list, cand: dict) -> dict:
    return {
        "format": LEVEL_FORMAT, "id": scene.id, "era": era_id, "year": scene.year,
        "title": scene.title, "image": image, "objects": objects, "traps": traps,
        "source": {"candidate": cand["file"], "model": cand.get("model"),
                   "prompt_hash": cand.get("prompt_hash")},
    }


def export_era(cfg: dict, root: Path, era_id: str, log=print, include_passing: bool = False) -> dict:
    """Web/CDN layout under dist/: webp images with urls (export.base_url)."""
    root = Path(root)
    lib = Library(root / cfg["paths"]["content"])
    work, dist = root / cfg["paths"]["work"], root / cfg["paths"]["dist"]
    ec = cfg["export"]
    era = lib.era(era_id)
    scenes = {s.id: s for s in lib.scenes(era_id)}
    items, skipped = _collect(lib, work, era_id, include_passing)
    exported = []
    for sid, src, cand, objects, traps in items:
        img_rel = f"images/{era_id}/{sid}.webp"
        thumb_rel = f"images/{era_id}/{sid}.thumb.webp"
        w, h = _save_webp(src, dist / img_rel, ec["width"], ec["quality"])
        _save_webp(src, dist / thumb_rel, ec["thumb_width"], ec["quality"])
        image = {"src": _url(ec["base_url"], img_rel), "thumb": _url(ec["base_url"], thumb_rel),
                 "width": w, "height": h}
        write_json(dist / "levels" / era_id / f"{sid}.json",
                   _level(scenes[sid], era_id, image, objects, traps, cand))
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


def export_cocos(cfg: dict, root: Path, era_id: str, out_dir: Path, log=print,
                 include_passing: bool = False) -> dict:
    """Cocos Creator layout: everything under assets/resources/levels, loaded with resources.load.

    <out_dir>/manifest.json, <out_dir>/<era>/<scene>.json, <out_dir>/<era>/img/<scene>.jpg.
    Paths inside the JSON are resources-relative and have no extension, as resources.load wants.
    """
    root, out_dir = Path(root), Path(out_dir)
    lib = Library(root / cfg["paths"]["content"])
    work = root / cfg["paths"]["work"]
    ec = cfg["export"]
    era = lib.era(era_id)
    scenes = {s.id: s for s in lib.scenes(era_id)}
    items, skipped = _collect(lib, work, era_id, include_passing)
    res_prefix = _resources_prefix(out_dir)
    exported = []
    # Drop levels of this era that are no longer exportable (e.g. rejected since last export).
    era_dir = out_dir / era_id
    keep = {sid for sid, *_ in items}
    if era_dir.exists():
        for p in (list(era_dir.glob("*.json")) + list((era_dir / "img").glob("*.jpg"))
                  + list((era_dir / "img" / "thumb").glob("*.jpg"))):
            if p.stem not in keep:
                p.unlink()
    for sid, src, cand, objects, traps in items:
        dst = era_dir / "img" / f"{sid}.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            im = im.convert("RGB")
            if im.width > ec["width"]:
                im = im.resize((ec["width"], round(im.height * ec["width"] / im.width)), Image.LANCZOS)
            im.save(dst, "JPEG", quality=ec.get("jpeg_quality", 85), optimize=True, progressive=True)
            w, h = im.size
            _write_thumb(im, era_dir / "img" / "thumb" / f"{sid}.jpg", ec)
        image = {"src": f"{res_prefix}{era_id}/img/{sid}", "width": w, "height": h}
        write_json(era_dir / f"{sid}.json", _level(scenes[sid], era_id, image, objects, traps, cand))
        exported.append(sid)
        log(f"  exported {sid} ({w}x{h}, {len(objects)} objects)")

    mpath = out_dir / "manifest.json"
    manifest = read_json(mpath, {"format": LEVEL_FORMAT, "eras": {}})
    manifest["eras"][era_id] = {
        "label": era.label,
        "levels": [{"id": sid, "path": f"{res_prefix}{era_id}/{sid}", "title": scenes[sid].title}
                   for sid in sorted(exported)],
    }
    manifest["generated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(mpath, manifest)
    return {"exported": exported, "skipped": skipped, "manifest": str(mpath)}


def _write_thumb(im, dst: Path, ec: dict) -> None:
    """Small copy for the game's album (img/thumb/<scene>.jpg), so it need not load every full image."""
    tw = ec.get("thumb_width", 360)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.resize((tw, round(im.height * tw / im.width)), Image.LANCZOS).save(
        dst, "JPEG", quality=ec.get("jpeg_quality", 85), optimize=True)


def _resources_prefix(out_dir: Path) -> str:
    """'.../assets/resources/levels' -> 'levels/' (the path resources.load expects)."""
    parts = out_dir.resolve().parts
    if "resources" not in parts:
        raise ExportError(f"{out_dir} is not inside an assets/resources folder")
    rel = parts[len(parts) - parts[::-1].index("resources"):]
    return "/".join(rel) + "/" if rel else ""
