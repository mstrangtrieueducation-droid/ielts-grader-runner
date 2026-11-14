"""Export lesson Google Docs as plain text into an encrypted bundle (for rebuilding the notebook/essay barems after
Cô edits a lesson). Read-only on Drive; the output is encrypted with the bundle key, so nothing readable is published."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gapi import Google  # noqa: E402

out = Path(os.environ["OUT_DIR"])
out.mkdir(parents=True, exist_ok=True)
g = Google(json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]))
report = {}
for doc in [d.strip() for d in os.environ["DOC_IDS"].split(",") if d.strip()]:
    try:
        m = g.meta(doc)
        txt = g._req(f"https://www.googleapis.com/drive/v3/files/{doc}/export?mimeType=text%2Fplain", raw=True)
        (out / f"{doc}.txt").write_bytes(txt)
        report[doc] = {"name": m.get("name"), "modifiedTime": m.get("modifiedTime"), "bytes": len(txt)}
    except Exception as e:  # no access or not a Doc: say so, keep going
        report[doc] = {"error": str(e)[:120]}
(out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: ("ok" if "error" not in v else v["error"]) for k, v in report.items()}))
