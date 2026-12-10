"""Load and validate the content library: eras, objects and scenes."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Era:
    id: str
    label: dict
    year_range: list
    style: str
    rules: str
    ambiguous: list = field(default_factory=list)
    # Background music: {"style": <shared prompt text>, "tracks": [{"id", "prompt"}, ...]}
    music: dict = field(default_factory=dict)

    @property
    def end_year(self) -> int:
        return int(self.year_range[1])


@dataclass
class Obj:
    id: str
    name: dict
    since: int
    tags: list
    prompt: str
    fact: dict | str = ""


@dataclass
class SceneObject:
    id: str
    where: str = ""


@dataclass
class Scene:
    id: str
    era: str
    year: int
    title: dict
    tags: list
    setting: str
    objects: list  # list[SceneObject]; empty -> planner picks
    count: int = 6  # used only when objects are picked automatically


class ContentError(ValueError):
    pass


# An object is used at most once in the whole game, across all eras, so players never see the
# same anachronism twice. Set True to allow reuse in a different era.
REUSE_ACROSS_ERAS = False

# Languages players see. Every name, fact and title must have these; zh is optional (review tool).
PLAYER_LANGUAGES = ("en", "es")


def _missing_langs(value) -> list[str]:
    if isinstance(value, str):  # a bare string counts as English only
        value = {"en": value}
    return [lang for lang in PLAYER_LANGUAGES if not (value or {}).get(lang)]


def _load_yaml(path: Path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


class Library:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.eras: dict[str, Era] = {}
        for p in sorted((self.root / "eras").glob("*.yaml")):
            d = _load_yaml(p)
            self.eras[d["id"]] = Era(**d)
        self.objects: dict[str, Obj] = {}
        for d in _load_yaml(self.root / "objects.yaml")["objects"]:
            if d["id"] in self.objects:
                raise ContentError(f"duplicate object id: {d['id']}")
            self.objects[d["id"]] = Obj(**d)

    def scenes(self, era_id: str) -> list[Scene]:
        out = []
        for p in sorted((self.root / "scenes" / era_id).glob("*.yaml")):
            d = _load_yaml(p)
            if d["id"] != p.stem:
                raise ContentError(f"{p}: id '{d['id']}' must match the file name")
            objs = [SceneObject(**o) for o in d.pop("objects", None) or []]
            out.append(Scene(objects=objs, **d))
        return out

    def scene_path(self, era_id: str, scene_id: str) -> Path:
        return self.root / "scenes" / era_id / f"{scene_id}.yaml"

    def usage(self) -> dict[str, list[str]]:
        """object id -> ["era/scene", ...] for every object pinned in any scene of any era."""
        out: dict[str, list[str]] = {}
        for era_id in sorted(self.eras):
            for s in self.scenes(era_id):
                for o in s.objects:
                    out.setdefault(o.id, []).append(f"{era_id}/{s.id}")
        return out

    def era(self, era_id: str) -> Era:
        if era_id not in self.eras:
            raise ContentError(f"unknown era '{era_id}'; have {sorted(self.eras)}")
        return self.eras[era_id]

    def validate(self, era_id: str) -> list[str]:
        """Return a list of problems; empty means the era's content is consistent."""
        era = self.era(era_id)
        problems = [f"era {era_id}: ambiguous entry is not plain text: {a!r} (quote it)"
                    for a in era.ambiguous if not isinstance(a, str)]
        for lang in _missing_langs(era.label):
            problems.append(f"era {era_id}: label has no '{lang}' text")
        seen_pinned: dict[str, str] = {}
        if not REUSE_ACROSS_ERAS:  # objects used by other eras count as taken
            for oid, where in self.usage().items():
                others = [w for w in where if not w.startswith(era_id + "/")]
                if others:
                    seen_pinned[oid] = others[0]
        for s in self.scenes(era_id):
            for lang in _missing_langs(s.title):
                problems.append(f"{s.id}: title has no '{lang}' text")
            if s.era != era_id:
                problems.append(f"{s.id}: era is '{s.era}', expected '{era_id}'")
            lo, hi = era.year_range
            if not lo <= s.year <= hi:
                problems.append(f"{s.id}: year {s.year} outside {era.year_range}")
            n = len(s.objects) or s.count
            if not 5 <= n <= 8:
                problems.append(f"{s.id}: {n} objects; levels need 5-8")
            for so in s.objects:
                o = self.objects.get(so.id)
                if o is None:
                    problems.append(f"{s.id}: unknown object '{so.id}'")
                    continue
                if o.since <= era.end_year:
                    problems.append(
                        f"{s.id}: '{o.id}' existed by {o.since}, not an anachronism in {era_id}")
                for field in ("name", "fact"):
                    for lang in _missing_langs(getattr(o, field)):
                        problems.append(f"{s.id}: object '{o.id}' {field} has no '{lang}' text")
                if so.id in seen_pinned:
                    problems.append(f"{s.id}: '{so.id}' already used in {seen_pinned[so.id]}")
                seen_pinned[so.id] = s.id
        return problems
