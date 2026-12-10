import json
import shutil
from pathlib import Path

import pytest
import yaml

from ttt.content import Library
from ttt.export import ExportError, export_era
from ttt.planner import build_plan
from ttt.providers import box_from_2d
from ttt.runner import Runner, normalize_qa, write_json

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def project(tmp_path):
    shutil.copytree(REPO / "content", tmp_path / "content")
    cfg = yaml.safe_load((REPO / "pipeline.yaml").read_text())
    cfg["image"]["provider"] = "fake"
    cfg["image"]["concurrency"] = 2
    return tmp_path, cfg


def test_repo_content_is_valid():
    lib = Library(REPO / "content")
    for era in lib.eras:
        assert lib.validate(era) == []


def test_box_from_2d_normalizes_and_orders():
    assert box_from_2d([100, 200, 300, 500]) == [0.2, 0.1, 0.3, 0.2]
    assert box_from_2d([300, 500, 100, 200]) == [0.2, 0.1, 0.3, 0.2]
    assert box_from_2d([-5, 0, 1200, 1000]) == [0.0, 0.0, 1.0, 1.0]


def test_validate_catches_reuse_and_non_anachronism(project):
    root, _ = project
    scene = root / "content/scenes/1940s/03-diner.yaml"
    d = yaml.safe_load(scene.read_text())
    d["objects"][0]["id"] = "e-scooter"  # already used by 01-street-corner
    scene.write_text(yaml.safe_dump(d))
    objs = root / "content/objects.yaml"
    o = yaml.safe_load(objs.read_text())
    next(x for x in o["objects"] if x["id"] == "atm")["since"] = 1930
    objs.write_text(yaml.safe_dump(o))
    problems = Library(root / "content").validate("1940s")
    assert any("already used" in p for p in problems)
    assert any("'atm' existed by 1930" in p for p in problems)


def test_auto_pick_respects_tags_uniqueness_and_is_stable(project):
    root, _ = project
    objs = root / "content/objects.yaml"
    o = yaml.safe_load(objs.read_text())
    o["objects"] += [{"id": f"new-{k}", "name": {"en": "n", "zh": "n"}, "since": 2020,
                      "tags": ["street"], "prompt": "a thing"} for k in range(10)]
    objs.write_text(yaml.safe_dump(o))
    for i in range(2):
        (root / f"content/scenes/1940s/2{i}-auto.yaml").write_text(yaml.safe_dump({
            "id": f"2{i}-auto", "era": "1940s", "year": 1947, "title": {"en": "x", "zh": "x"},
            "tags": ["any", "street", "home", "school"], "setting": "A place.", "count": 5}))
    lib = Library(root / "content")
    work = root / "work"
    plan = build_plan(lib, "1940s", work)
    all_ids = [a["id"] for e in plan["scenes"].values() for a in e["objects"]]
    assert len(all_ids) == len(set(all_ids)), "objects reused within an era"
    assert len(plan["scenes"]["20-auto"]["objects"]) == 5
    again = build_plan(lib, "1940s", work)
    assert again["scenes"]["21-auto"]["objects"] == plan["scenes"]["21-auto"]["objects"]


def test_normalize_qa_scoring():
    cfg = {"min_confidence": 0.5, "min_box_width": 0.08, "max_unexpected": 0}
    raw = {"objects": [
        {"id": "a", "found": True, "confidence": 0.9, "box_2d": [0, 0, 100, 200]},
        {"id": "b", "found": True, "confidence": 0.3, "box_2d": [0, 0, 100, 200]},
        {"id": "c", "found": True, "confidence": 0.9, "box_2d": [0, 0, 100, 50]},
    ], "unexpected": [{"label": "air conditioner", "box_2d": [1, 1, 2, 2]}]}
    q = normalize_qa(raw, ["a", "b", "c", "d"], cfg)
    assert [o["found"] for o in q["objects"]] == [True, False, True, False]
    assert q["objects"][2]["too_small"]
    assert not q["passed"]
    assert q["total"] == 4 and q["found"] == 2


def test_end_to_end_fake_run_review_export(project):
    root, cfg = project
    r = Runner(cfg, root, log=lambda *_: None)
    results = r.run("1940s")
    assert {x["result"] for x in results} == {"passed"}
    work = root / "work/1940s"
    # second run is a no-op: nothing new generated
    before = len(list(work.rglob("cand-*.png")))
    r.run("1940s")
    assert len(list(work.rglob("cand-*.png"))) == before

    write_json(work / "01-street-corner/review.json",
               {"status": "approved", "candidate": "cand-001.png",
                "boxes": {"e-scooter": [0.1, 0.1, 0.2, 0.2]}})
    res = export_era(cfg, root, "1940s", log=lambda *_: None)
    assert res["exported"] == ["01-street-corner"]
    level = json.loads((root / "dist/levels/1940s/01-street-corner.json").read_text())
    assert level["objects"][0]["box"] == [0.1, 0.1, 0.2, 0.2]
    assert (root / "dist" / level["image"]["src"]).exists()
    manifest = json.loads((root / "dist/manifest.json").read_text())
    assert [lv["id"] for lv in manifest["eras"]["1940s"]["levels"]] == ["01-street-corner"]


def test_export_refuses_missing_candidate(project):
    root, cfg = project
    write_json(root / "work/1940s/03-diner/review.json", {"status": "approved", "candidate": "nope.png"})
    from ttt.planner import save_plan
    save_plan(root / "work", "1940s", build_plan(Library(root / "content"), "1940s", root / "work"))
    with pytest.raises(ExportError):
        export_era(cfg, root, "1940s", log=lambda *_: None)


def test_budget_stops_generation(project):
    root, cfg = project
    r = Runner(cfg, root, budget=0.0, log=lambda *_: None)
    r.price = 0.1
    results = r.run("1940s", only=["01-street-corner"])
    assert results[0]["result"] == "budget-stop"
    assert not list((root / "work").rglob("cand-*.png"))


def test_keep_passing_survives_wording_change(project):
    root, cfg = project
    Runner(cfg, root, log=lambda *_: None).run("1940s", only=["01-street-corner"])
    n = len(list((root / "work").rglob("cand-*.png")))
    era = root / "content/eras/1940s.yaml"
    era.write_text(era.read_text().replace("slight vignetting", "soft vignetting"))
    r = Runner(cfg, root, log=lambda *_: None)
    r.keep_passing = True
    r.run("1940s", only=["01-street-corner"])
    assert len(list((root / "work").rglob("cand-*.png"))) == n
    Runner(cfg, root, log=lambda *_: None).run("1940s", only=["01-street-corner"])
    assert len(list((root / "work").rglob("cand-*.png"))) > n  # without the flag it regenerates


def test_cocos_export_layout_and_include_passing(project):
    from ttt.export import export_cocos
    root, cfg = project
    Runner(cfg, root, log=lambda *_: None).run("1940s", only=["01-street-corner", "02-department-store"])
    out = root / "game/assets/resources/levels"
    with pytest.raises(ExportError):
        export_cocos(cfg, root, "1940s", root / "not-resources", log=lambda *_: None)
    res = export_cocos(cfg, root, "1940s", out, log=lambda *_: None)
    assert res["exported"] == []  # nothing approved yet
    res = export_cocos(cfg, root, "1940s", out, log=lambda *_: None, include_passing=True)
    assert res["exported"] == ["01-street-corner", "02-department-store"]
    level = json.loads((out / "1940s/01-street-corner.json").read_text())
    assert level["image"]["src"] == "levels/1940s/img/01-street-corner"
    assert (out / "1940s/img/01-street-corner.jpg").exists()
    from PIL import Image
    with Image.open(out / "1940s/img/thumb/01-street-corner.jpg") as t:
        assert t.width == cfg["export"]["thumb_width"]
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["eras"]["1940s"]["levels"][0]["path"] == "levels/1940s/01-street-corner"
    # a scene rejected later disappears from the next export
    write_json(root / "work/1940s/02-department-store/review.json", {"status": "rejected"})
    export_cocos(cfg, root, "1940s", out, log=lambda *_: None, include_passing=True)
    assert not (out / "1940s/02-department-store.json").exists()
    assert not (out / "1940s/img/02-department-store.jpg").exists()
    assert not (out / "1940s/img/thumb/02-department-store.jpg").exists()


def test_validate_requires_player_languages(project):
    root, _ = project
    objs = root / "content/objects.yaml"
    o = yaml.safe_load(objs.read_text())
    scooter = next(x for x in o["objects"] if x["id"] == "e-scooter")
    del scooter["name"]["es"]
    scooter["fact"] = "English only"
    objs.write_text(yaml.safe_dump(o, allow_unicode=True))
    problems = Library(root / "content").validate("1940s")
    assert "01-street-corner: object 'e-scooter' name has no 'es' text" in problems
    assert "01-street-corner: object 'e-scooter' fact has no 'es' text" in problems


def test_music_is_generated_once_per_prompt_and_copied_for_cocos(project):
    from ttt.music import generate_music
    root, cfg = project
    out = root / "cocos-music"
    res = generate_music(cfg, root, "1940s", provider="fake", cocos=out, log=lambda *_: None)
    assert [r["result"] for r in res] == ["generated"] * 4
    assert sorted(p.name for p in (out / "1940s").iterdir()) == \
        ["ballad.wav", "boogie.wav", "jive.wav", "swing.wav"]
    again = generate_music(cfg, root, "1940s", provider="fake", log=lambda *_: None)
    assert {r["result"] for r in again} == {"kept"}
    meta = json.loads((root / "work/music/1940s/swing.json").read_text(encoding="utf-8"))
    assert "Instrumental only" in meta["prompt"] and "big band swing" in meta["prompt"]


def test_import_manual_images(project, tmp_path):
    from PIL import Image
    root, cfg = project
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    Image.new("RGB", (64, 96), "gray").save(inbox / "03-diner.png")
    Image.new("RGB", (64, 96), "gray").save(inbox / "not-a-scene.png")
    (inbox / "notes.txt").write_text("x")
    r = Runner(cfg, root, log=lambda *_: None)
    report = r.import_images("1940s", sorted(inbox.iterdir()), source="chatgpt")
    assert any(line.startswith("03-diner.png -> 03-diner/cand-001.png") for line in report)
    assert any("not-a-scene.png: skipped" in line for line in report)
    assert any("notes.txt: skipped" in line for line in report)
    meta = json.loads((root / "work/1940s/03-diner/cand-001.json").read_text())
    assert meta["model"] == "chatgpt" and meta["cost"] == 0.0 and "qa" in meta


def test_usage_and_prompts_start(tmp_path):
    from ttt.content import Library
    from ttt.prompts_md import prompts_markdown
    from ttt.usage import usage_markdown
    lib = Library(Path(__file__).resolve().parents[1] / "content")
    used = lib.usage()
    assert all(len(scenes) == 1 for scenes in used.values()), "an object is used by two scenes"
    assert "| `air-fryer` |" in usage_markdown(lib)
    md = prompts_markdown(lib, "1940s", tmp_path, start="11-kitchen")
    assert "## 11." in md and "## 20." in md and "## 10." not in md


def test_sfx_are_short_clean_wavs(tmp_path):
    import wave
    from ttt.sfx import make_sfx
    paths = make_sfx(tmp_path)
    assert [p.name for p in paths] == ["found.wav", "wrong.wav", "cheer.wav"]
    for p, (lo, hi) in zip(paths, [(0.3, 0.8), (0.2, 0.6), (3.0, 4.5)]):
        with wave.open(str(p)) as w:
            assert lo < w.getnframes() / w.getframerate() < hi
