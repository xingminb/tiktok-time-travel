"""Command line: python -m ttt <command> --era 1940s

  validate   check the content library for mistakes
  plan       assign objects to scenes and write the prompts (no API calls)
  run        generate + QA until each scene has a passing candidate
  qa         re-run QA on existing images (after changing QA rules/model)
  status     table of every scene's state
  import     add images made by hand (named after their scene) and QA them
  objects    list which scene uses each object and which are free (content/object-usage.md)
  prompts    write the prompts as Markdown, for generating images by hand in a chat app
  sheet      contact sheet image of the best candidate per scene
  review     open the local review UI
  export     write approved levels to dist/
  music      generate the era's background music (Lyria)
  sfx        synthesize the game's sound effects
  models     list the models your API key can use
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from .content import Library
from .planner import build_plan, save_plan

ROOT = Path(__file__).resolve().parent.parent


def load_cfg(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def cmd_validate(cfg, args):
    lib = Library(ROOT / cfg["paths"]["content"])
    eras = [args.era] if args.era else sorted(lib.eras)
    bad = 0
    for era in eras:
        problems = lib.validate(era)
        n = len(lib.scenes(era))
        if problems:
            bad += len(problems)
            print(f"{era}: {n} scenes, {len(problems)} problem(s)")
            for p in problems:
                print(f"  - {p}")
        else:
            print(f"{era}: {n} scenes OK")
    print(f"objects in library: {len(lib.objects)}")
    return 1 if bad else 0


def cmd_plan(cfg, args):
    lib = Library(ROOT / cfg["paths"]["content"])
    work = ROOT / cfg["paths"]["work"]
    plan = build_plan(lib, args.era, work, replan=args.replan)
    path = save_plan(work, args.era, plan)
    write_usage(cfg)
    for sid, e in plan["scenes"].items():
        print(f"{sid}: {', '.join(a['id'] for a in e['objects'])}")
        if args.show:
            print("\n" + e["prompt"] + "\n" + "-" * 72)
    print(f"\nplan saved to {path.relative_to(ROOT)}")
    return 0


def cmd_run(cfg, args):
    from .runner import Runner
    lib = Library(ROOT / cfg["paths"]["content"])
    problems = lib.validate(args.era)
    if problems:
        print("content has problems; run `validate` first:\n  " + "\n  ".join(problems))
        return 1
    if args.model:
        cfg["image"]["model"] = args.model
    if args.candidates:
        cfg["image"]["candidates"] = args.candidates
    if args.max_attempts:
        cfg["image"]["max_attempts"] = args.max_attempts
    r = Runner(cfg, ROOT, provider=args.provider, budget=args.budget)
    r.keep_passing = args.keep_passing
    print(f"era {args.era} 路 image model {r.provider.image_model} 路 QA model {r.provider.qa_model}"
          + (f" 路 budget ${args.budget}" if args.budget is not None else ""))
    results = r.run(args.era, only=args.scene, force=args.force)
    print()
    for res in results:
        print(f"{res['scene']:<24} {res['result']:<14} {res.get('candidates', '')}")
    print(f"\nspent this run: ${r.budget.spent:.2f}")
    return 0


def cmd_qa(cfg, args):
    from .runner import Runner
    if args.model:
        cfg["qa"]["model"] = args.model
    r = Runner(cfg, ROOT, provider=args.provider)
    r.requa(args.era, only=args.scene)
    return 0


def cmd_status(cfg, args):
    from .runner import best_candidate, candidates, load_review
    lib = Library(ROOT / cfg["paths"]["content"])
    work = ROOT / cfg["paths"]["work"]
    plan = build_plan(lib, args.era, work)
    print(f"{'scene':<24} {'review':<10} {'cands':>5}  best")
    for sid, e in plan["scenes"].items():
        sdir = work / args.era / sid
        rv = load_review(sdir)
        best = best_candidate(sdir, e["prompt_hash"])
        old = best is None or not best["qa"]["passed"]
        if old:  # fall back to an image made under older prompt wording
            best = best_candidate(sdir) or best
        b = (f"{best['file']} {best['qa']['found']}/{best['qa']['total']} score {best['qa']['score']}"
             f"{' PASS' if best['qa']['passed'] else ''}"
             f"{' (older prompt)' if best['prompt_hash'] != e['prompt_hash'] else ''}") if best else "-"
        print(f"{sid:<24} {rv['status']:<10} {len(candidates(sdir)):>5}  {b}")
    costs = work / "costs.jsonl"
    if costs.exists():
        total = sum(json.loads(l).get("cost", 0) for l in costs.read_text().splitlines() if l.strip())
        print(f"\ntotal spend so far (images + music): ${total:.2f}")
    return 0


def write_usage(cfg) -> Path:
    from .usage import usage_markdown
    lib = Library(ROOT / cfg["paths"]["content"])
    out = ROOT / cfg["paths"]["content"] / "object-usage.md"
    out.write_text(usage_markdown(lib), encoding="utf-8")
    return out


def cmd_objects(cfg, args):
    out = write_usage(cfg)
    lib = Library(ROOT / cfg["paths"]["content"])
    used = lib.usage()
    print(f"{len(used)} used, {len(lib.objects) - len(used)} free, {len(lib.objects)} total -> {out.relative_to(ROOT)}")
    return 0


def cmd_import(cfg, args):
    from .runner import Runner
    files = []
    for f in args.files:
        p = Path(f)
        files += sorted(x for x in p.iterdir() if x.is_file()) if p.is_dir() else [p]
    r = Runner(cfg, ROOT, provider=args.provider)
    for line in r.import_images(args.era, files, source=args.source):
        print(line)
    return 0


def cmd_prompts(cfg, args):
    from .prompts_md import prompts_markdown
    lib = Library(ROOT / cfg["paths"]["content"])
    md = prompts_markdown(lib, args.era, ROOT / cfg["paths"]["work"], start=args.start)
    suffix = f"-from-{args.start}" if args.start else ""
    out = Path(args.out) if args.out else ROOT / "prompts" / f"{args.era}{suffix}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(out)
    return 0


def cmd_sheet(cfg, args):
    from .sheet import contact_sheet
    work = ROOT / cfg["paths"]["work"]
    out = Path(args.out) if args.out else work / f"{args.era}-contact-sheet.jpg"
    print(contact_sheet(work, args.era, out))
    return 0


def cmd_review(cfg, args):
    from .review import serve
    serve(cfg, ROOT, host=args.host, port=args.port)
    return 0


def cmd_export(cfg, args):
    from .export import export_cocos, export_era
    if args.cocos:
        res = export_cocos(cfg, ROOT, args.era, Path(args.cocos), include_passing=args.include_passing)
    else:
        res = export_era(cfg, ROOT, args.era, include_passing=args.include_passing)
    print(f"\nexported {len(res['exported'])} level(s); manifest: {res['manifest']}")
    for sid, st in res["skipped"]:
        print(f"  skipped {sid} ({st})")
    return 0


def cmd_music(cfg, args):
    from .music import generate_music
    res = generate_music(cfg, ROOT, args.era, only=args.track, force=args.force,
                         provider=args.provider, model=args.model, budget=args.budget,
                         cocos=Path(args.cocos) if args.cocos else None)
    print()
    for r in res:
        print(f"{r['track']:<24} {r['result']:<12} {r['file'].name if r['file'] else ''}")
    return 0


def cmd_sfx(cfg, args):
    from .sfx import make_sfx
    for p in make_sfx(Path(args.out)):
        print(p)
    return 0


def cmd_models(cfg, args):
    from .providers import GeminiProvider
    for m in GeminiProvider(cfg["image"]["model"], cfg["qa"]["model"]).list_models():
        name = m["name"].removeprefix("models/")
        if args.all or "image" in name or "flash" in name or "pro" in name:
            print(f"{name:<45} {', '.join(m.get('supportedGenerationMethods', []))}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ttt", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "pipeline.yaml"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("validate"); p.add_argument("--era")
    p = sub.add_parser("plan"); p.add_argument("--era", required=True)
    p.add_argument("--show", action="store_true", help="print the full prompts")
    p.add_argument("--replan", action="store_true", help="forget earlier auto assignments")
    p = sub.add_parser("run"); p.add_argument("--era", required=True)
    p.add_argument("--scene", action="append", help="only this scene (repeatable)")
    p.add_argument("--provider", choices=["gemini", "fake"])
    p.add_argument("--model", help="override image model")
    p.add_argument("--candidates", type=int); p.add_argument("--max-attempts", type=int)
    p.add_argument("--budget", type=float, help="stop generating once this many USD are spent")
    p.add_argument("--force", action="store_true", help="also rerun approved/rejected scenes")
    p.add_argument("--keep-passing", action="store_true",
                   help="treat images that passed QA under an older prompt as done; use after "
                        "wording-only prompt edits, never after changing a scene's objects")
    p = sub.add_parser("qa", help="re-run QA on existing candidates")
    p.add_argument("--era", required=True); p.add_argument("--scene", action="append")
    p.add_argument("--provider", choices=["gemini", "fake"]); p.add_argument("--model")
    p = sub.add_parser("status"); p.add_argument("--era", required=True)
    p = sub.add_parser("import", help="add images made by hand (e.g. ChatGPT), then QA them")
    p.add_argument("--era", required=True)
    p.add_argument("files", nargs="+", help="image files or folders; name each after its scene id")
    p.add_argument("--source", default="chatgpt", help="label stored with the image (default chatgpt)")
    p.add_argument("--provider", choices=["gemini", "fake"], help="QA provider (default from config)")
    p = sub.add_parser("prompts", help="write the era's prompts as Markdown for chat apps")
    p.add_argument("--era", required=True); p.add_argument("--out")
    p.add_argument("--start", help="first scene id to include, e.g. 11-kitchen (default: all)")
    p = sub.add_parser("objects", help="write content/object-usage.md: used and free objects")
    p = sub.add_parser("sheet", help="contact sheet of the best image per scene")
    p.add_argument("--era", required=True); p.add_argument("--out")
    p = sub.add_parser("review"); p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p = sub.add_parser("export"); p.add_argument("--era", required=True)
    p.add_argument("--cocos", metavar="DIR",
                   help="write into a Cocos project, e.g. game/assets/resources/levels")
    p.add_argument("--include-passing", action="store_true",
                   help="also export unreviewed scenes with a QA-passing image (for playtesting)")
    p = sub.add_parser("music", help="generate the era's background music tracks")
    p.add_argument("--era", required=True)
    p.add_argument("--track", action="append", help="only this track id (repeatable)")
    p.add_argument("--provider", choices=["gemini", "fake"]); p.add_argument("--model")
    p.add_argument("--force", action="store_true", help="regenerate even if the prompt is unchanged")
    p.add_argument("--budget", type=float, help="stop once this many USD are spent")
    p.add_argument("--cocos", metavar="DIR",
                   help="copy the tracks into a Cocos project, e.g. game/assets/resources/music")
    p = sub.add_parser("sfx", help="synthesize the game's sound effects (wrong tap, level cheer)")
    p.add_argument("--out", default=str(ROOT / "game/assets/resources/sfx"))
    p = sub.add_parser("models"); p.add_argument("--all", action="store_true")

    args = ap.parse_args(argv)
    cfg = load_cfg(Path(args.config))
    from .content import ContentError
    from .export import ExportError
    from .providers import ProviderError
    try:
        return _dispatch(cfg, args)
    except (ProviderError, ContentError, ExportError, ValueError) as e:
        msg = str(e)
        if "API_KEY_INVALID" in msg or "API key not valid" in msg:
            msg = ("Gemini API key missing or invalid. Set GEMINI_API_KEY, or add it as a network "
                   "secret for generativelanguage.googleapis.com (header x-goog-api-key).")
        print(f"error: {msg}", file=sys.stderr)
        return 2


def _dispatch(cfg, args) -> int:
    return {"validate": cmd_validate, "plan": cmd_plan, "run": cmd_run, "qa": cmd_qa, "status": cmd_status, "sheet": cmd_sheet, "prompts": cmd_prompts, "import": cmd_import, "objects": cmd_objects,
            "review": cmd_review, "export": cmd_export, "music": cmd_music, "sfx": cmd_sfx, "models": cmd_models}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
