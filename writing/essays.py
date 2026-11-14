"""Homework essays typed into the form (Task 1 / Task 2), graded only when the notebook passed on time.
Lean output approved 09/11/2026: bands, annotations, short overall, revision. No transcription needed (typed text)."""
import base64, json, re
import claude_worker as cw
from run_writing import BUNDLE, h, parse_vn_time
import scans

ESSAY = scans.obj({
    "de": {"type": "integer"},
    "criteria": scans.obj({k: scans.obj({"band": {"type": "integer"}, "reason": scans.S, "whyNotHigher": scans.S})
                           for k in ("TA_TR", "CC", "LR", "GRA")}),
    "annotations": scans.ARR(scans.obj({"group": {"type": "string", "enum": ["vocab", "grammar", "coherence"]},
                                        "kind": {"type": "string", "enum": ["error", "practice", "suggestion"]},
                                        "label": scans.S, "quote": scans.S, "replacement": scans.S, "explanation": scans.S})),
    "overall": scans.S, "revisedText": scans.S})
SCHEMA = scans.obj({"essays": scans.ARR(ESSAY), "doubts": scans.ARR(scans.S)})
MODEL = "claude-sonnet-5-5"


def de_number(label, i, labels=None):
    """The Đề of a form column. Cô 14/11: a lesson may keep ONE homework prompt and its form question may then lose the
    words "Đề N" — a column without a number is that one kept prompt."""
    m = re.search(r"Đề\s*(\d+)", label)
    if m:
        return int(m.group(1))
    if labels and len(labels) == 1:
        return int(next(iter(labels)))
    return i + 1


def kept_essays(essays, labels):
    """[(de, form label, text)] of the essays this lesson asks for. With ONE kept prompt (Cô 14/11), a submission holding
    a single typed essay is that prompt whatever the form column is called (the form question may have been renamed)."""
    items = sorted((essays or {}).items())
    out = [(de_number(l, i, labels), l, t) for i, (l, t) in enumerate(items)]
    out = [x for x in out if str(x[0]) in labels]
    if not out and len(labels) == 1 and len(items) == 1:
        out = [(int(next(iter(labels))), items[0][0], items[0][1])]
    return out


def has_kept(a, s):
    """True when the submission holds an essay this lesson asks for (the moved prompt alone is not graded)."""
    meta = json.loads((BUNDLE / "packs" / a["essayPack"] / "meta.json").read_text(encoding="utf-8"))
    return bool(kept_essays(s.get("essays"), meta["labels"]))


def request(a, s):
    pack = BUNDLE / "packs" / a["essayPack"]
    meta = json.loads((pack / "meta.json").read_text(encoding="utf-8"))
    head = (pack / "head.md").read_text(encoding="utf-8")
    content = []
    for i, f in enumerate(meta["images"]):
        content.append({"type": "text", "text": f"ẢNH ĐỀ {i + 1}:"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                     "data": base64.b64encode((pack / f).read_bytes()).decode()}})
    if content:
        content[-1] = {**content[-1], "cache_control": {"type": "ephemeral", "ttl": "1h"}}
    texts = []
    for n, label, txt in kept_essays(s.get("essays"), meta["labels"]):   # only the essays this lesson asked for
        texts.append(f"=== ĐỀ {n} ({meta['labels'].get(str(n), label)}) — bài em đánh máy, máy đếm {scans.words(txt)} từ ===\n{txt}")
    content.append({"type": "text", "text": f"Học sinh {s['student']} · lớp {s['className']}. Chấm và chữa các bài sau "
                                            f"(mỗi bài tối thiểu {meta['minWords']} từ). Số từ máy đếm ghi ở đầu mỗi bài là số chính xác: nếu nhắc đến số từ "
                                            "thì dùng đúng số đó, không tự ước lượng.\n\n" + "\n\n".join(texts)})
    return {"model": MODEL, "max_tokens": 12000, "thinking": {"type": "between_tools"},
            "system": [{"type": "text", "text": head, "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
            "messages": [{"role": "user", "content": content}]}


def checks(a, s, res):
    import calculate_class_score as ccs
    meta = json.loads((BUNDLE / "packs" / a["essayPack"] / "meta.json").read_text(encoding="utf-8"))
    by_de = {n: txt for n, _, txt in kept_essays(s.get("essays"), meta["labels"])}
    for e in res.get("essays", []):
        txt = by_de.get(e["de"], "")
        qa = {"words": scans.words(txt), "revisionWords": scans.words(e.get("revisedText", ""))}
        qa["quotesNotFound"] = [x["quote"] for x in e["annotations"] if x["quote"] not in txt]
        qa["bannedInRevision"] = sorted({m.group(0) for m in scans.BANNED_IELTS.finditer(e.get("revisedText", ""))})
        bands = [e["criteria"][k]["band"] for k in ("TA_TR", "CC", "LR", "GRA")]
        cs = ccs.calculate(meta.get("task", 1), qa["words"], bands)
        qa["band"] = cs["classAssessment"]["overallBand"]
        qa["classScore"] = cs
        e["_qa"] = qa
    res["_labels"] = meta["labels"]
    res["_task"] = meta.get("task", 1)
    return res


def length_note(e, task1=True):
    """One plain sentence from the machine count (Cô 12/11: count, deduction and band always agree)."""
    import calculate_class_score as ccs
    qa = e.get("_qa") or {}
    cs = qa.get("classScore")
    if not cs:
        try:
            cs = ccs.calculate(1 if task1 else 2, int(qa["words"]),
                               [int(e["criteria"][k]["band"]) for k in ("TA_TR", "CC", "LR", "GRA")])
        except Exception:
            return ""
    if not cs["shortfall"]:
        return f"Số từ: {cs['wordCount']} (đủ tối thiểu {cs['minimum']})."
    cr = cs["classAssessment"]["criteria"]
    ta = "TA" if task1 else "TR"
    return (f"Số từ: {cs['wordCount']}/{cs['minimum']}, thiếu {cs['shortfall']} từ: theo quy tắc lớp, CC, LR, GRA mỗi tiêu chí "
            f"bị trừ {cs['deductionPerLanguageCriterion']:g} (sau khi trừ: {ta} {cr[ta]:g} · CC {cr['CC']:g} · LR {cr['LR']:g} · "
            f"GRA {cr['GRA']:g}).")


def summary(res):
    """Short text for the tracker cell: one line per essay + its overall comment (details go to the dashboard)."""
    out = []
    for e in sorted(res.get("essays", []), key=lambda x: x["de"]):
        lbl = res.get("_labels", {}).get(str(e["de"]), f"Đề {e['de']}")
        task1 = (e.get("_qa", {}).get("classScore") or {}).get("task", res.get("_task", 1)) == 1
        out.append(f"【{lbl} · band {e['_qa']['band']:.1f}】\n{e['overall'].strip()}\n{length_note(e, task1)}".rstrip())
    return "\n\n".join(out)
