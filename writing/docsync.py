"""Notebook barems follow the lesson Doc as it is now (Cô 15/11: "làm một loạt toàn bộ chương trình, đừng vá tay").

Every notebook pack lists the paragraphs of its lesson Doc it asks the pupil to copy (items "…-DOCn-Pxxxx").
When Cô edits a Doc, the paragraphs she removed must stop being asked for. Once an hour, for each pack whose Doc
changed since the last look, the Doc is read (Docs API) and aligned with the pack:

- items are matched to Doc lines in order (longest common subsequence on normalised text), so a short line such
  as "→ 2 đối tượng" only counts when it sits where it belongs, not because the same words appear elsewhere;
- a longer item that is not matched line for line still counts when its text (or most of its 4-word runs) is in
  the Doc, so re-wrapped or lightly edited paragraphs are kept;
- anything else is "gone" and is dropped from the barem when the next notebook is prepared.

Only removal is automatic: a barem never asks for more than the pack did. If an alignment says more than half of a
pack is gone (a wrong Doc, an empty read), nothing is applied and the week is reported for a look; a lesson Cô
rewrote (W23/W24 on 14/11 lost about 60% of their old paragraphs) is applied like any other edit.
"""
import hashlib
import json
import re
import unicodedata

LOGIC = "2026-11-16 homework"   # change to re-align every pack after a change of this file
SUSPICIOUS = 0.9   # more than this gone = most likely a wrong Doc or an empty read, not an edit
PARA = re.compile(r"-DOC\d+-P\d+$")


def norm(s):
    s = unicodedata.normalize("NFC", s or "").lower()
    return "".join(c for c in s if c.isalnum())


def grams(s, n=4):
    w = re.findall(r"\w+", unicodedata.normalize("NFC", s or "").lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def lesson_of(head):
    i = head.index("# Các phần lớn")
    j = head.index("{", i)
    d, end = json.JSONDecoder().raw_decode(head[j:])
    return d, j, j + end


def doc_ids(head):
    ids = re.findall(r"document/d/([A-Za-z0-9_-]{25,})", head)
    return max(set(ids), key=ids.count) if ids else None


COMMON = {"chart", "charts", "below", "shows", "graph", "table", "information", "about", "between", "years",
          "percentage", "proportion", "number", "amount", "summarise", "summarize", "features", "report", "comparisons",
          "relevant", "write", "least", "words", "select", "making", "where", "which", "their", "there", "these"}
HOMEWORK = re.compile(r"^\s*(\d+\s*[.)]\s*)?(bài tập về nhà|btvn)\s*[:.]?\s*$", re.I)


def homework_zone(doc):
    """Indexes of the Doc entries that belong to a lesson's own homework section: from a heading "BÀI TẬP VỀ NHÀ"
    (not "CHỮA BÀI TẬP VỀ NHÀ") to the end of its tab. Cô 16/11: the notebook copies the lesson only; the homework
    prompt is for the typed essay on the form, and is drawn and copied when it is corrected next lesson."""
    zone, inside = set(), False
    for i, (kind, val) in enumerate(doc):
        if kind == "tab":
            inside = False
            continue
        if kind == "text" and HOMEWORK.match(val):
            inside = True
        if inside:
            zone.add(i)
    return zone


def gone_items(head, doc, prompt_words=()):
    """(sourceItemIds the barem must stop asking for, number of Doc paragraphs in the pack).
    doc: the Doc as [("tab", t) | ("text", line) | ("img", id)] (plain text lines are accepted too).
    Gone = paragraphs no longer in the Doc, plus whatever of the pack sits in the lesson's homework section."""
    if doc and isinstance(doc[0], str):
        doc = [("text", x) for x in doc]
    zone = homework_zone(doc)
    pos = [i for i, (k, _) in enumerate(doc) if k == "text"]
    lines = [doc[i][1] for i in pos]
    hw_imgs = {v for i, (k, v) in enumerate(doc) if k == "img" and i in zone}
    other_imgs = {v for i, (k, v) in enumerate(doc) if k == "img" and i not in zone}
    hw_words = {w for i in zone if doc[i][0] == "text" for w in re.findall(r"[a-zà-ỹ]{5,}", doc[i][1].lower())}
    hw_words = (hw_words | {w.lower() for w in prompt_words}) - COMMON
    lesson, _, _ = lesson_of(head)
    items = [it for s in lesson["requiredSections"] for it in s.get("requiredSourceItems") or []
             if it.get("kind") == "source_text" and PARA.search(it.get("sourceItemId", ""))]
    A = [norm(it["expectedContent"]) for it in items]
    B = [norm(x) for x in lines]
    n, m = len(A), len(B)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = dp[i + 1][j + 1] + 1 if A[i] and A[i] == B[j] else max(dp[i + 1][j], dp[i][j + 1])
    matched, i, j = set(), 0, 0
    where = {}
    while i < n and j < m:
        if A[i] and A[i] == B[j]:
            matched.add(i); where[i] = pos[j]; i += 1; j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    joined = "".join(B)
    doc_grams = grams("\n".join(lines))
    gone = []
    for k, it in enumerate(items):
        if k in matched or not A[k]:
            continue
        if len(A[k]) >= 25:
            if A[k] in joined:
                continue
            g = grams(it["expectedContent"])
            if g and len(g & doc_grams) / len(g) >= 0.7:
                continue
        gone.append(it["sourceItemId"])
    gone += [items[k]["sourceItemId"] for k, at in where.items() if at in zone]
    for s in lesson["requiredSections"]:   # the homework prompt's picture
        for it in s.get("requiredSourceItems") or []:
            ids = set(re.findall(r"kix\.[A-Za-z0-9]+", it.get("sourceLocator") or ""))
            if it.get("kind") == "source_text":
                continue
            if ids & hw_imgs and not ids & other_imgs:
                gone.append(it["sourceItemId"])
            elif ids and not ids & (hw_imgs | other_imgs) and hw_words:   # words of the zone and of the week's prompts
                # the picture was replaced in the Doc: it is the homework prompt's when its words are the prompt's
                words = {w for w in re.findall(r"[a-zà-ỹ]{5,}", it.get("expectedContent", "").lower())} - COMMON
                if len(words & hw_words) >= 2 or (prompt_words and len(words & {w.lower() for w in prompt_words}) >= 1
                                                   and len(words & hw_words) >= 2):
                    gone.append(it["sourceItemId"])
    return list(dict.fromkeys(gone)), len(items)


def apply(head, gone):
    """The pack head without the gone items; a section left empty stays (its id is part of the answer schema) and
    is marked as nothing to check."""
    if not gone:
        return head
    gone = set(gone)
    lesson, a, b = lesson_of(head)
    emptied = []
    for s in lesson["requiredSections"]:
        if "requiredSourceItems" not in s:
            continue
        keep = [it for it in s["requiredSourceItems"] if it.get("sourceItemId") not in gone]
        if not keep and s["requiredSourceItems"]:
            emptied.append(s["sectionId"])
            s["title"] = s["title"] + " — KHÔNG CÒN TRONG BÀI GIẢNG HIỆN HÀNH: luôn coi là đủ"
        s["requiredSourceItems"] = keep
    note = ("\n## Bài giảng Cô đã sửa (máy đối chiếu tự động với tài liệu hiện hành)\n"
            f"- {len(gone)} đoạn của nguồn cũ không còn trong tài liệu nên đã bỏ khỏi danh sách bên dưới: KHÔNG đòi, "
            "vở thiếu những đoạn đó KHÔNG bị tính là thiếu.\n")
    if emptied:
        note += f"- Các phần {', '.join(emptied)} không còn nội dung phải chép: ghi là đủ.\n"
    body = head[:a] + json.dumps(lesson, ensure_ascii=False, indent=2) + head[b:]
    k = body.find("## PROMPT CHUẨN BUỔI")
    return body[:k] + note + "\n" + body[k:] if k >= 0 else note + body


def sync(runner, packs_dir, now_iso):
    """Hourly: re-align every notebook pack whose lesson Doc changed. State: runner.state["docSync"][code]."""
    st = runner.state.setdefault("docSync", {})
    last = runner.state.get("docSyncAt", "")
    if last[:13] == now_iso[:13] and runner.state.get("docSyncLogic") == LOGIC:
        return
    runner.state["docSyncAt"] = now_iso
    runner.state["docSyncLogic"] = LOGIC
    for a in runner.cfg["assignments"]:
        if not a.get("pack") or a.get("enabled") is False:
            continue
        head_p = packs_dir / a["pack"] / "head.md"
        if not head_p.exists():
            continue
        head = head_p.read_text(encoding="utf-8")
        doc = doc_ids(head)
        if not doc:
            continue
        rec = st.get(a["code"], {})
        try:
            mod = runner.g.meta(doc).get("modifiedTime", "")
        except Exception:
            runner.tick("docsync_meta_failed")
            continue
        packsig = hashlib.sha256((LOGIC + head).encode()).hexdigest()[:12]
        if rec.get("modified") == mod and rec.get("doc") == doc and rec.get("pack") == packsig:
            continue
        try:
            gone, total = gone_items(head, runner.g.doc_items(doc), prompt_words(packs_dir, a))
        except Exception as e:
            runner.tick(f"docsync_read_failed_{type(e).__name__}")
            continue
        bad = bool(total) and len(gone) / total > SUSPICIOUS
        st[a["code"]] = {"doc": doc, "modified": mod, "pack": packsig, "total": total,
                         "gone": [] if bad else gone, "suspicious": len(gone) if bad else 0, "at": now_iso}
        runner.tick("docsync_suspicious" if bad else "docsync_aligned")


RULE_HW = ("\n## Bài tập về nhà không chép vào vở (Cô chốt 16/11)\n"
           "- Vở chép bài giảng chỉ gồm nội dung bài học của buổi. Phần BÀI TẬP VỀ NHÀ (đề bài, biểu đồ/bảng/bản đồ của đề, "
           "hướng dẫn làm bài) là đề cho bài viết đánh máy nộp qua form: KHÔNG bắt chép, KHÔNG bắt vẽ; vở không có phần này "
           "KHÔNG bị tính là thiếu. Đề về nhà chỉ được vẽ và chép khi buổi sau chữa (phần CHỮA BÀI TẬP VỀ NHÀ vẫn phải chép).\n")


def prompt_words(packs_dir, a):
    """Words naming the week's homework prompt(s), from its essay pack labels ("Đề 2 · Endangered plant species")."""
    p = packs_dir / (a.get("essayPack") or "-") / "meta.json"
    if not p.exists():
        return ()
    labels = json.loads(p.read_text(encoding="utf-8")).get("labels") or {}
    return tuple(w for v in labels.values() for w in re.findall(r"[A-Za-zÀ-ỹ]{5,}", v.split("·")[-1]))


def head_for(runner, code, head):
    rec = (runner.state.get("docSync") or {}).get(code) or {}
    out = apply(head, rec.get("gone") or [])
    k = out.find("## PROMPT CHUẨN BUỔI")
    return out[:k] + RULE_HW + "\n" + out[k:] if k >= 0 else RULE_HW + out
