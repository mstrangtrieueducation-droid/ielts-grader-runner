"""Dry run of docsync for every notebook pack: how many Doc paragraphs each barem would stop asking for.
Prints only codes, counts and item ids (no lesson or pupil text). Nothing is saved."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import docsync  # noqa: E402
from gapi import Google  # noqa: E402

bundle = Path(os.environ["RUNTIME_DIR"]) / "bundle"
cfg = json.loads((bundle / "config.json").read_text(encoding="utf-8"))
g = Google(json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]))
for a in cfg["assignments"]:
    p = bundle / "packs" / (a.get("pack") or "-") / "head.md"
    if not p.exists():
        continue
    head = p.read_text(encoding="utf-8")
    doc = docsync.doc_ids(head)
    if not doc:
        print(a["code"], "no-doc")
        continue
    try:
        gone, total = docsync.gone_items(head, g.doc_items(doc))
    except Exception as e:
        print(a["code"], "error", str(e)[:80])
        continue
    flag = " SUSPICIOUS" if total and len(gone) / total > docsync.SUSPICIOUS else ""
    print(a["code"], f"{len(gone)}/{total}{flag}", " ".join(x.split("-")[-1] for x in gone))
