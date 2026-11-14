"""Write every graded Fighter paper (in-class paragraphs and KT papers) to the class store tab the dashboard reads,
right now, without a grading cycle. Same rows as Scans.fighter_dash; rows are replaced by reviewId, so running it
again changes nothing. It does not save state: the next cycle simply writes the same rows once more."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import fighter_reviews as fr  # noqa: E402
from gapi import Google  # noqa: E402

runtime = Path(os.environ["RUNTIME_DIR"])
cfg = json.loads((runtime / "bundle" / "config.json").read_text(encoding="utf-8"))
scans = json.loads((runtime / "state" / "scans.json").read_text(encoding="utf-8"))
only = {c.strip() for c in os.environ.get("CLASSES", "").split(",") if c.strip()}
g = Google(json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]))

todo = {}
seeds = runtime / "bundle" / "fighter-review-seed"
for f in sorted(seeds.glob("*.json")) if seeds.exists() else []:
    for r in json.loads(f.read_text(encoding="utf-8")):
        todo.setdefault(r.get("className"), []).append(r)
for rec in scans["files"].values():
    meta = rec.get("meta") or {}
    if not str(meta.get("cls", "")).startswith("FIGHTER") or not (
            (meta.get("kind") == "inclass" and meta.get("buoi")) or (meta.get("kind") == "test" and meta.get("n"))):
        continue
    for s in rec.get("students", {}).values():
        if s.get("status") == "published" and s.get("result"):
            r = fr.review_of(meta, s)
            if r:
                todo.setdefault(meta["cls"], []).append(r)
for cls, reviews in sorted(todo.items()):
    if cls not in cfg["classes"] or (only and cls not in only):
        continue
    n = fr.publish(g, cfg["classes"][cls], reviews)
    print(f"{cls}: {n} reviews in the store")
