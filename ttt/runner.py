"""Generate candidates per scene, QA them, and keep going until one passes.

Layout under work/<era>/<scene>/:
  cand-001.png    generated image
  cand-001.json   prompt hash, model, cost, normalized QA result, score, passed
  review.json     human decision: status, chosen candidate, edited boxes
Everything is idempotent: rerunning skips scenes that already have a passing (or approved)
candidate for the current prompt.
"""
from __future__ import annotations

import io
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from .content import Library
from .planner import build_plan, save_plan
from .providers import ProviderError, box_from_2d, make_provider

EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def write_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def load_review(scene_dir: Path) -> dict:
    return read_json(scene_dir / "review.json", {"status": "pending"})


def candidates(scene_dir: Path) -> list[dict]:
    out = []
    for p in sorted(scene_dir.glob("cand-*.json")):
        d = read_json(p)
        d["_meta"] = p.name
        out.append(d)
    return out


def normalize_qa(raw: dict, expected: list[str], cfg: dict) -> dict:
    by_id = {o.get("id"): o for o in raw.get("objects", []) if isinstance(o, dict)}
    objs = []
    for oid in expected:
        o = by_id.get(oid, {})
        conf = float(o.get("confidence") or 0)
        found = bool(o.get("found")) and o.get("box_2d") and conf >= cfg["min_confidence"]
        box = box_from_2d(o["box_2d"]) if found else None
        objs.append({
            "id": oid, "found": bool(found), "confidence": conf, "box": box,
            "too_small": bool(box and box[2] < cfg["min_box_width"]),
            "note": o.get("note", ""),
        })
    unexpected = [{"label": u.get("label", "?"),
                   "box": box_from_2d(u["box_2d"]) if u.get("box_2d") else None}
                  for u in raw.get("unexpected", []) if isinstance(u, dict)]
    found = sum(o["found"] for o in objs)
    small = sum(o["too_small"] for o in objs)
    text_errors = list(raw.get("text_errors") or [])
    score = found / max(1, len(objs)) - 0.15 * len(unexpected) - 0.05 * len(text_errors) - 0.05 * small
    single = raw.get("single_photo") is not False
    passed = found == len(objs) and len(unexpected) <= cfg["max_unexpected"] and single
    return {"objects": objs, "unexpected": unexpected, "text_errors": text_errors,
            "issues": list(raw.get("issues") or []) + ([] if single else ["collage / multiple panels"]),
            "single_photo": single, "found": found, "total": len(objs),
            "score": round(score, 3), "passed": passed}


def qa_image(path: Path, mime: str, max_side: int) -> tuple[bytes, str]:
    """Downscale for QA: boxes are normalized, so a smaller image gives the same answer faster."""
    data = path.read_bytes()
    if not max_side:
        return data, mime
    with Image.open(io.BytesIO(data)) as im:
        if max(im.size) <= max_side and mime == "image/jpeg":
            return data, mime
        if im.text.get("fake_boxes") if hasattr(im, "text") else False:
            return data, mime  # fake provider reads its boxes from PNG metadata
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        return buf.getvalue(), "image/jpeg"


class Budget:
    def __init__(self, limit: float | None, log: Path):
        self.limit, self.spent, self.log = limit, 0.0, log
        self.lock = threading.Lock()

    def reserve(self, cost: float) -> bool:
        with self.lock:
            if self.limit is not None and self.spent + cost > self.limit:
                return False
            self.spent += cost
            return True

    def record(self, entry: dict) -> None:
        with self.lock:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")


class Runner:
    def __init__(self, cfg: dict, root: Path, provider: str | None = None,
                 budget: float | None = None, log=print):
        self.cfg, self.root, self.log = cfg, Path(root), log
        self.lib = Library(self.root / cfg["paths"]["content"])
        self.work = self.root / cfg["paths"]["work"]
        ic = cfg["image"]
        self.provider = make_provider(provider or ic["provider"], ic["model"], cfg["qa"]["model"],
                                      cfg["qa"].get("thinking_level"))
        self.keep_passing = False
        prices = cfg.get("pricing", {})
        self.price = 0.0 if (provider or ic["provider"]) == "fake" else \
            float(prices.get(ic["model"], prices.get("default", 0)))
        self.budget = Budget(budget, self.work / "costs.jsonl")

    # -- one scene -----------------------------------------------------------
    def run_scene(self, era_id: str, scene_id: str, entry: dict, force: bool = False) -> dict:
        ic = self.cfg["image"]
        sdir = self.work / era_id / scene_id
        review = load_review(sdir)
        if review["status"] in ("approved", "rejected") and not force:
            return {"scene": scene_id, "result": review["status"]}
        era = self.lib.era(era_id)
        expected = [{"id": a["id"], "prompt": self.lib.objects[a["id"]].prompt} for a in entry["objects"]]
        redo_from = review.get("redo_from", 0)

        def current():
            return [c for c in candidates(sdir) if c["n"] > redo_from and (
                c["prompt_hash"] == entry["prompt_hash"]
                or (self.keep_passing and c.get("qa", {}).get("passed")))]

        # QA any candidate whose QA failed earlier.
        for c in current():
            if not c.get("qa"):
                self._qa(sdir, c, era, expected)

        def finish(result: str, n: int) -> dict:
            if review["status"] == "redo" and n:
                review.update(status="pending", updated=now())
                write_json(sdir / "review.json", review)
            return {"scene": scene_id, "result": result, "candidates": n}

        while True:
            cur = current()
            if any(c.get("qa", {}).get("passed") for c in cur):
                return finish("passed", len(cur))
            if len(cur) >= ic["max_attempts"]:
                return finish("needs-review", len(cur))
            batch = ic["candidates"] if not cur else 1
            batch = min(batch, ic["max_attempts"] - len(cur))
            for _ in range(batch):
                if not self.budget.reserve(self.price):
                    return {"scene": scene_id, "result": "budget-stop", "candidates": len(cur)}
                c = self._generate(sdir, era_id, scene_id, entry)
                if c:
                    self._qa(sdir, c, era, expected)

    def _next_n(self, sdir: Path) -> int:
        ns = [int(p.stem.split("-")[1]) for p in sdir.glob("cand-*.json")]
        return max(ns, default=0) + 1

    def _generate(self, sdir: Path, era_id: str, scene_id: str, entry: dict) -> dict | None:
        ic = self.cfg["image"]
        sdir.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        try:
            data, mime = self.provider.generate(entry["prompt"], ic["aspect_ratio"], ic.get("image_size"))
        except ProviderError as e:
            self.log(f"  {scene_id}: generation failed: {e}")
            self.budget.record({"t": now(), "era": era_id, "scene": scene_id, "ok": False,
                                "model": self.provider.image_model, "error": str(e)[:300]})
            return None
        n = self._next_n(sdir)
        img = f"cand-{n:03d}.{EXT.get(mime, 'png')}"
        (sdir / img).write_bytes(data)
        c = {"n": n, "file": img, "mime": mime, "model": self.provider.image_model,
             "prompt_hash": entry["prompt_hash"], "created": now(), "cost": self.price,
             "seconds": round(time.time() - t0, 1)}
        write_json(sdir / f"cand-{n:03d}.json", c)
        self.budget.record({"t": now(), "era": era_id, "scene": scene_id, "ok": True,
                            "model": c["model"], "cost": self.price, "file": img})
        self.log(f"  {scene_id}: generated {img} ({c['seconds']}s)")
        return c

    def _qa(self, sdir: Path, c: dict, era, expected: list[dict]) -> None:
        img, mime = qa_image(sdir / c["file"], c["mime"], self.cfg["qa"].get("max_side", 1024))
        try:
            raw = self.provider.inspect(img, mime, era.label.get("en", era.id), expected, era.ambiguous)
        except ProviderError as e:
            self.log(f"  {sdir.name}: QA failed for {c['file']}: {e}")
            return
        c["qa"] = normalize_qa(raw, [o["id"] for o in expected], self.cfg["qa"])
        c["qa_model"] = self.provider.qa_model
        meta = {k: v for k, v in c.items() if not k.startswith("_")}
        write_json(sdir / f"cand-{c['n']:03d}.json", meta)
        q = c["qa"]
        self.log(f"  {sdir.name}: QA {c['file']}: {q['found']}/{q['total']} found, "
                 f"{len(q['unexpected'])} unexpected, score {q['score']}"
                 f"{' PASS' if q['passed'] else ''}")

    def import_images(self, era_id: str, files: list[Path], source: str = "manual") -> list[str]:
        """Add images made outside the pipeline (e.g. in ChatGPT) as candidates, then QA them.

        Each file must be named after its scene id (01-street-corner.png). Returns what happened
        per file.
        """
        plan = build_plan(self.lib, era_id, self.work)
        save_plan(self.work, era_id, plan)
        era = self.lib.era(era_id)
        mimes = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
        report = []
        for f in files:
            f = Path(f)
            sid = next((k for k in plan["scenes"] if f.stem == k or f.stem.startswith(k + "_")
                        or f.stem.startswith(k + "-v")), None)
            if f.suffix.lower() not in mimes:
                report.append(f"{f.name}: skipped (not an image)")
                continue
            if sid is None:
                report.append(f"{f.name}: skipped (name it after a scene, e.g. {next(iter(plan['scenes']))}.png)")
                continue
            entry = plan["scenes"][sid]
            sdir = self.work / era_id / sid
            sdir.mkdir(parents=True, exist_ok=True)
            n = self._next_n(sdir)
            img = f"cand-{n:03d}{'.jpg' if f.suffix.lower() == '.jpeg' else f.suffix.lower()}"
            (sdir / img).write_bytes(f.read_bytes())
            c = {"n": n, "file": img, "mime": mimes[f.suffix.lower()], "model": source,
                 "prompt_hash": entry["prompt_hash"], "created": now(), "cost": 0.0,
                 "imported_from": f.name}
            write_json(sdir / f"cand-{n:03d}.json", c)
            expected = [{"id": a["id"], "prompt": self.lib.objects[a["id"]].prompt} for a in entry["objects"]]
            self._qa(sdir, c, era, expected)
            q = c.get("qa")
            report.append(f"{f.name} -> {sid}/{img}: " + (
                f"{q['found']}/{q['total']} found, {len(q['unexpected'])} unexpected"
                f"{' PASS' if q['passed'] else ''}" if q else "QA failed, rerun `ttt qa`"))
        return report

    def requa(self, era_id: str, only: list[str] | None = None) -> None:
        """Re-run QA on every existing candidate (after changing QA rules or model)."""
        plan = build_plan(self.lib, era_id, self.work)
        era = self.lib.era(era_id)
        jobs = []
        for sid, entry in plan["scenes"].items():
            if only and sid not in only:
                continue
            expected = [{"id": a["id"], "prompt": self.lib.objects[a["id"]].prompt} for a in entry["objects"]]
            sdir = self.work / era_id / sid
            jobs += [(sdir, c, expected) for c in candidates(sdir)]
        with ThreadPoolExecutor(max_workers=self.cfg["image"]["concurrency"]) as ex:
            list(ex.map(lambda j: self._qa(j[0], j[1], era, j[2]), jobs))

    # -- all scenes ----------------------------------------------------------
    def run(self, era_id: str, only: list[str] | None = None, force: bool = False) -> list[dict]:
        plan = build_plan(self.lib, era_id, self.work)
        save_plan(self.work, era_id, plan)
        items = [(sid, e) for sid, e in plan["scenes"].items() if not only or sid in only]
        results = []
        with ThreadPoolExecutor(max_workers=self.cfg["image"]["concurrency"]) as ex:
            futs = {ex.submit(self.run_scene, era_id, sid, e, force): sid for sid, e in items}
            for f in as_completed(futs):
                try:
                    results.append(f.result())
                except Exception as e:  # keep other scenes going
                    results.append({"scene": futs[f], "result": f"error: {e}"})
        results.sort(key=lambda r: r["scene"])
        return results


def best_candidate(scene_dir: Path, prompt_hash: str | None = None,
                   prefer_hash: str | None = None) -> dict | None:
    """Best QA'd candidate. prefer_hash ranks images made from that prompt first (the scene's
    current prompt), and ties go to the newest candidate."""
    cs = [(i, c) for i, c in enumerate(candidates(scene_dir)) if c.get("qa")
          and (prompt_hash is None or c["prompt_hash"] == prompt_hash)]
    best = max(cs, key=lambda ic: (ic[1]["qa"]["passed"],
                                   prefer_hash is not None and ic[1].get("prompt_hash") == prefer_hash,
                                   ic[1]["qa"]["score"], ic[0]), default=None)
    return best[1] if best else None
