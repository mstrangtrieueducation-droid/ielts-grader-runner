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
        gone, total = docsync.gone_items(head, g.doc_items(doc), docsync.prompt_words(bundle / "packs", a))
    except Exception as e:
        print(a["code"], "error", str(e)[:80])
        continue
    flag = " SUSPICIOUS" if total and len(gone) / total > docsync.SUSPICIOUS else ""
    print(a["code"], f"{len(gone)}/{total}{flag}", " ".join(x.split("-")[-1] for x in gone))

# figures: where each pack picture sits in the Doc (homework section / lesson / not found)
for a in cfg["assignments"]:
    p = bundle / "packs" / (a.get("pack") or "-") / "head.md"
    if not p.exists() or a["code"][-3:] not in ("W07", "W08", "W09", "W13", "W14", "W15", "W16", "W17", "W18", "W19"):
        continue
    head = p.read_text(encoding="utf-8")
    doc = g.doc_items(docsync.doc_ids(head))
    zone = docsync.homework_zone(doc)
    imgs = {v: (i in zone) for i, (k, v) in enumerate(doc) if k == "img"}
    heads = [v[:30] for k, v in doc if k == "text" and ("BÀI TẬP" in v.upper() or "BÀI VIẾT" in v.upper()) and len(v) < 60]
    lesson, _, _ = docsync.lesson_of(head)
    figs = []
    for s in lesson["requiredSections"]:
        for it in s.get("requiredSourceItems") or []:
            if it.get("kind") != "source_text":
                ids = __import__("re").findall(r"kix\.[A-Za-z0-9]+", it.get("sourceLocator") or "")
                figs.append(it["sourceItemId"].split("-")[2] + ":" + "".join("H" if imgs.get(x) else ("L" if x in imgs else "-") for x in ids))
    print("FIG", a["code"], len(imgs), "imgs;", " ".join(figs), "| heads:", " / ".join(heads))
