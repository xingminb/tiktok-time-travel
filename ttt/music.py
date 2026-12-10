"""Background music: one AI-generated track per entry in an era's `music.tracks`.

Layout under work/music/<era>/:
  <track>.mp3     generated audio (or .wav)
  <track>.json    prompt hash, model, cost, lyrics/structure text the model returned
Idempotent like the image runner: a track is generated again only when its prompt changes
(or with force). `--cocos DIR` copies the current tracks to DIR/<era>/ for the game.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

from .content import Library
from .providers import make_provider
from .runner import Budget, now, write_json

EXT = {"audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/wav": "wav", "audio/x-wav": "wav"}


def track_prompt(music: dict, track: dict) -> str:
    return " ".join(p.strip() for p in (track["prompt"], music.get("style", "")) if p and p.strip())


def _hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:12]


def _current(d: Path, tid: str, h: str) -> Path | None:
    meta = d / f"{tid}.json"
    if not meta.exists():
        return None
    m =json.loads(meta.read_text(encoding="utf-8"))
    f = d / m.get("file", "")
    return f if m.get("prompt_hash") == h and f.exists() else None


def generate_music(cfg: dict, root: Path, era_id: str, only: list[str] | None = None,
                   force: bool = False, provider: str | None = None, model: str | None = None,
                   budget: float | None = None, cocos: Path | None = None, log=print) -> list[dict]:
    lib = Library(root / cfg["paths"]["content"])
    music = lib.era(era_id).music or {}
    tracks = [t for t in music.get("tracks", []) if not only or t["id"] in only]
    if not tracks:
        raise ValueError(f"era {era_id} has no music tracks (add music.tracks to its era file)"
                         if not only else f"no such track(s): {only}")
    mc = cfg.get("music", {})
    pname = provider or mc.get("provider", "gemini")
    model = "fake-music" if pname == "fake" else model or mc.get("model", "lyria-3.5")
    price = 0.0 if pname == "fake" else float(mc.get("pricing", {}).get(model, 0.08))
    prov = make_provider(pname, cfg["image"]["model"], cfg["qa"]["model"])
    work = root / cfg["paths"]["work"]
    d = work / "music" / era_id
    d.mkdir(parents=True, exist_ok=True)
    bud = Budget(budget, work / "costs.jsonl")

    results = []
    for t in tracks:
        prompt = track_prompt(music, t)
        h = _hash(model + "\n" + prompt)
        f = None if force else _current(d, t["id"], h)
        if f:
            results.append({"track": t["id"], "result": "kept", "file": f})
            continue
        if not bud.reserve(price):
            results.append({"track": t["id"], "result": "over budget", "file": None})
            continue
        log(f"  {t['id']}: generating with {model} ...")
        t0 = time.time()
        audio, mime, notes = prov.generate_music(prompt, model)
        f = d / f"{t['id']}.{EXT.get(mime.split(';')[0].strip(), 'mp3')}"
        for old in d.glob(f"{t['id']}.*"):
            if old.suffix in (".mp3", ".wav") and old != f:
                old.unlink()
        f.write_bytes(audio)
        write_json(d / f"{t['id']}.json", {
            "file": f.name, "mime": mime, "model": model, "prompt": prompt, "prompt_hash": h,
            "created": now(), "cost": price, "seconds": round(time.time() - t0, 1), "notes": notes})
        bud.record({"t": now(), "era": era_id, "music": t["id"], "ok": True, "model": model,
                    "cost": price, "file": f.name})
        results.append({"track": t["id"], "result": "generated", "file": f})

    if cocos:
        out = cocos / era_id
        out.mkdir(parents=True, exist_ok=True)
        files = [r["file"] for r in results if r["file"]]
        if not only:  # drop tracks no longer in the era file, or replaced by another format
            keep = {f.name for f in files} | {f.name + ".meta" for f in files}
            for old in out.iterdir():
                if old.name not in keep and old.name.endswith((".mp3", ".wav", ".mp3.meta", ".wav.meta")):
                    old.unlink()
        for f in files:
            shutil.copy2(f, out / f.name)
        log(f"copied {len(files)} track(s) to {out}")
    return results
