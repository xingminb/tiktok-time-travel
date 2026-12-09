"""Contact sheet: the best image of every scene with its boxes, for a quick visual check."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .runner import best_candidate

COLORS = ["#ff3b30", "#34c759", "#007aff", "#ff9500", "#af52de", "#00c7be", "#ffcc00", "#ff2d55"]


def contact_sheet(work: Path, era_id: str, out: Path, cols: int = 5, tile_w: int = 420) -> Path:
    tile_h = tile_w * 4 // 3
    scenes = sorted(p for p in (work / era_id).iterdir() if p.is_dir())
    rows = max(1, -(-len(scenes) // cols))
    sheet = Image.new("RGB", (cols * tile_w, rows * (tile_h + 40)), "white")
    d = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=20)
    for i, sdir in enumerate(scenes):
        c = best_candidate(sdir)
        if not c:
            continue
        im = Image.open(sdir / c["file"]).convert("RGB")
        W, H = im.size
        dr = ImageDraw.Draw(im)
        for k, o in enumerate(c["qa"]["objects"]):
            if o["box"]:
                x, y, w, h = o["box"]
                dr.rectangle([x * W, y * H, (x + w) * W, (y + h) * H], outline=COLORS[k % 8],
                             width=max(4, W // 180))
        X, Y = (i % cols) * tile_w, (i // cols) * (tile_h + 40)
        sheet.paste(im.resize((tile_w, tile_h)), (X, Y + 40))
        mark = "PASS" if c["qa"]["passed"] else "FAIL"
        d.text((X + 8, Y + 10), f"{sdir.name} {c['file']} {mark}", fill="black", font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=85)
    return out
