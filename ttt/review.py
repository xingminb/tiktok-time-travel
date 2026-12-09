"""Local review server: `ttt review` then open http://localhost:8765."""
from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .content import Library
from .planner import build_plan
from .runner import candidates, load_review, now, write_json

UI = Path(__file__).with_name("review.html")
STATUSES = {"pending", "approved", "rejected", "redo"}


def scene_state(lib: Library, work: Path, era_id: str) -> list[dict]:
    plan = build_plan(lib, era_id, work)
    titles = {s.id: s.title for s in lib.scenes(era_id)}
    out = []
    for sid, entry in plan["scenes"].items():
        sdir = work / era_id / sid
        cands = []
        for c in candidates(sdir):
            c.pop("_meta", None)
            c["stale"] = c["prompt_hash"] != entry["prompt_hash"]
            cands.append(c)
        out.append({
            "id": sid, "title": titles.get(sid, {}),
            "objects": [{"id": a["id"], "name": lib.objects[a["id"]].name,
                         "where": a.get("where", "")} for a in entry["objects"]],
            "review": load_review(sdir), "candidates": cands,
        })
    return out


def make_handler(lib: Library, work: Path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, code=200):
            self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self._send(200, UI.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/state":
                q = parse_qs(u.query)
                eras = sorted(lib.eras)
                era = (q.get("era") or [eras[0]])[0]
                if era not in lib.eras:
                    return self._json({"error": "unknown era"}, 404)
                return self._json({"eras": eras, "era": era, "scenes": scene_state(lib, work, era)})
            if u.path.startswith("/work/"):
                p = (work / u.path[len("/work/"):]).resolve()
                if work.resolve() not in p.parents or not p.is_file():
                    return self._send(404, b"not found", "text/plain")
                ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
                return self._send(200, p.read_bytes(), ctype)
            self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if urlparse(self.path).path != "/api/review":
                return self._send(404, b"not found", "text/plain")
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                era, sid, status = d["era"], d["scene"], d["status"]
                if era not in lib.eras or status not in STATUSES or "/" in sid or ".." in sid:
                    raise ValueError("bad request")
                sdir = work / era / sid
                if not sdir.is_dir() and status != "redo":
                    raise ValueError("unknown scene")
                review = load_review(sdir)
                review.update(status=status, updated=now())
                if "candidate" in d:
                    review["candidate"] = d["candidate"]
                if "boxes" in d:
                    review["boxes"] = d["boxes"]
                if status == "redo":
                    ns = [c["n"] for c in candidates(sdir)] if sdir.is_dir() else []
                    review["redo_from"] = max(ns, default=0)
                write_json(sdir / "review.json", review)
                self._json({"ok": True, "review": review})
            except (ValueError, KeyError, json.JSONDecodeError) as e:
                self._json({"error": str(e)}, 400)

    return Handler


def serve(cfg: dict, root: Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    root = Path(root)
    lib = Library(root / cfg["paths"]["content"])
    work = root / cfg["paths"]["work"]
    httpd = ThreadingHTTPServer((host, port), make_handler(lib, work))
    print(f"Review UI: http://{host}:{port}   (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
