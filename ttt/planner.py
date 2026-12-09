"""Assign anachronism objects to scenes and render the image prompts.

Scenes may pin their objects (curated); otherwise the planner picks objects whose tags fit
the scene, never reusing an object within an era. Assignments are saved in
work/<era>/plan.json and kept stable across runs, so adding scenes never reshuffles
levels that already exist.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .content import Era, Library, Scene

# Spread auto-placed objects over the whole tall frame.
REGIONS = ["top left", "top right", "middle left", "center", "middle right",
           "bottom left", "bottom center", "bottom right", "top center"]


def _stable_key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()


def render_prompt(era: Era, scene: Scene, lib: Library, assigned: list[dict]) -> str:
    era_label = era.label.get("en", era.id)
    lines = [
        era.style.format(year=scene.year, era_label=era_label).strip(),
        "",
        f"Scene: {scene.setting.strip()}",
        "",
        f"Hidden in the scene are exactly {len(assigned)} modern objects that do not belong "
        f"in {era_label}. Render each one photorealistic in the same black-and-white film "
        "look and lighting, naturally integrated, medium size (at least a tenth of the image "
        "width), fully visible and not cropped, each in a different part of the frame, with an "
        "unmistakably modern shape:",
    ]
    for i, a in enumerate(assigned, 1):
        o = lib.objects[a["id"]]
        where = f", {a['where']}" if a.get("where") else ""
        lines.append(f"{i}. {o.prompt[0].upper()}{o.prompt[1:]}{where}.")
    lines += ["", era.rules.format(year=scene.year, era_label=era_label).strip()]
    return "\n".join(lines)


def prompt_hash(prompt: str) -> str:
    return hashlib.sha1(prompt.encode()).hexdigest()[:12]


def plan_path(work: Path, era_id: str) -> Path:
    return Path(work) / era_id / "plan.json"


def load_plan(work: Path, era_id: str) -> dict:
    p = plan_path(work, era_id)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"era": era_id, "scenes": {}}


def save_plan(work: Path, era_id: str, plan: dict) -> Path:
    p = plan_path(work, era_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def build_plan(lib: Library, era_id: str, work: Path, replan: bool = False) -> dict:
    era = lib.era(era_id)
    plan = {"era": era_id, "scenes": {}} if replan else load_plan(work, era_id)
    scenes = lib.scenes(era_id)
    current_ids = {s.id for s in scenes}
    # Scenes deleted from content drop out of the plan.
    plan["scenes"] = {k: v for k, v in plan["scenes"].items() if k in current_ids}

    used: set[str] = set()
    for s in scenes:  # pinned objects are reserved first
        used.update(o.id for o in s.objects)
    for k, v in plan["scenes"].items():
        used.update(a["id"] for a in v["objects"])

    for s in scenes:
        entry = plan["scenes"].get(s.id)
        if s.objects:
            assigned = [{"id": o.id, "where": o.where} for o in s.objects]
        elif entry:
            assigned = entry["objects"]
        else:
            assigned = _auto_pick(lib, era, s, used)
            used.update(a["id"] for a in assigned)
        prompt = render_prompt(era, s, lib, assigned)
        plan["scenes"][s.id] = {
            "objects": assigned,
            "prompt": prompt,
            "prompt_hash": prompt_hash(prompt),
        }
    return plan


def _auto_pick(lib: Library, era: Era, scene: Scene, used: set[str]) -> list[dict]:
    tags = set(scene.tags)
    pool = [o for o in lib.objects.values()
            if o.since > era.end_year and o.id not in used
            and (tags & set(o.tags) or "any" in o.tags)]
    # Deterministic but scene-specific order, so reruns give the same picks.
    pool.sort(key=lambda o: _stable_key(scene.id, o.id))
    if len(pool) < scene.count:
        raise ValueError(
            f"{scene.id}: only {len(pool)} unused objects fit tags {sorted(tags)}; "
            f"need {scene.count}. Add objects to content/objects.yaml.")
    picks = pool[: scene.count]
    regions = sorted(REGIONS, key=lambda r: _stable_key(scene.id, r))
    return [{"id": o.id, "where": regions[i % len(regions)]} for i, o in enumerate(picks)]
