"""raw.json (+ tools/transcribed.json overlay) -> site/data/questions.json"""
import json, re, os, collections, copy, struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
raw = json.load(open(os.path.join(ROOT, "tools", "raw.json"), encoding="utf-8"))
import glob
EXPL = {}
for _p in sorted(glob.glob(os.path.join(ROOT, "tools", "explanations_*.json"))):
    EXPL.update(json.load(open(_p, encoding="utf-8")))
# the first spelling of each topic wins (the PDF has one "multi agent" without the hyphen)
TOPIC_NAMES = {}
for _q in raw:
    _m = re.match(r"Topic (\d+): (.+)$", _q["topic"])
    TOPIC_NAMES.setdefault(int(_m.group(1)), _m.group(2).strip())


def topic_no(t):
    return int(re.match(r"Topic (\d+)", t).group(1))


OVERRIDES = json.load(open(os.path.join(ROOT, "tools", "answer_overrides.json"), encoding="utf-8"))
trans = {}
for tp in sorted(glob.glob(os.path.join(ROOT, "tools", "transcribed*.json"))):
    trans.update(json.load(open(tp, encoding="utf-8")))


# headings and sentence starts that must open a new paragraph
BREAKS = ("Overview", "Existing Environment", "GitHub Environment", "Agent environment", "Agent Logs", "Problem Statements",
          "Requirements", "Planned Changes", "Technical Requirements", "Implementation guidelines", "Security requirements")
STARTS = ("repo1 has the following", "The product-api repository uses", "review that waits", "deploy that uses", "agent-run that")
# text broken by line wrapping or by the source site (it dropped some <placeholders>)
TEXT_FIXES = [
    (r"(\.github/|\.mcp/|\.github/shared/|\.github/ ?hooks/|https://) ", r"\1"),
    (r"tool- b", "tool-b"), (r"copilot- instructions", "copilot-instructions"), (r"agent- (implement|driven)", r"agent-\1"),
    (r"(?: [pygqj]{1,2}){3,}(?= )", ""),  # descenders left over from a line cut by a page edge
    (r"GrtHub", "GitHub"), (r"(profile1|planner|Orchestrator|review\.agent\.md)\.(?=(profile1|planner|Orchestrator|review\.agent))", r"\1. "),
    (r"jobs\.\.", "jobs.<job_id>."), (r"skills//", "skills/<skill-name>/"), (r'-p ""', '-p "<prompt>"'), ("—-allow", "--allow"),
    (r"\s*NOTE: Each correct selection is worth one point\.", ""), (r"\s*NOTE E ti th", ""),
]


def fix(text):
    for old, new in TEXT_FIXES:
        text = re.sub(old, new, text)
    return text.strip()


def paragraphs(lines):
    """merge hard-wrapped lines into paragraphs"""
    res = []
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        if (res and ln not in BREAKS and res[-1] not in BREAKS and not ln.startswith(STARTS) and not ln.startswith("•") and not re.search(r"[.?!:)]$", res[-1])
                and (ln[0].islower() or len(res[-1]) > 70)):
            res[-1] += " " + ln
        else:
            res.append(ln)
    return res


BOILER = re.compile(r"This is a case study\..*?return to the question\.\s*", re.S)
# per case study: where the shared text ends and the question starts, and the size of its exhibit image
CASE_DEFS = {
    "Contoso": {"end": r"assigning issues to the agent\.", "exhibit": (1430, 663), "caption": "Agent Logs"},
    "Litware": {"end": r"\nAgent configuration\n", "exhibit": (999, 231), "caption": "Agent configuration"},
}


def junk(line):
    """fragments left behind by glyphs cut at a page edge"""
    tok = line.split()
    return line in ("bl", "kfl") or (len(tok) > 1 and sum(map(len, tok)) / len(tok) < 1.6 and not re.search(r"[{}\[\]=]", line))


def img_path(name):
    return os.path.join(ROOT, "site", "img", name)


def png_size(name):
    with open(img_path(name), "rb") as f:
        return struct.unpack(">II", f.read(24)[16:24])


found = {}
for q in raw:
    t = "\n".join(l for l in q["lines"] if not junk(l))
    q["kind0"] = "dragdrop" if re.match(r"\s*DRAG DROP", t) else "hotspot" if re.match(r"\s*HOTSPOT", t) else None
    t = re.sub(r"^\s*(DRAG DROP|HOTSPOT)\s*", "", t)
    t = re.sub(r"^\s*Case study\s*\n", "", t)
    q["case"] = None
    m = BOILER.search(t)
    if m:
        body = t[m.end():]
        name = next(n for n in CASE_DEFS if n in body)
        cut = re.search(CASE_DEFS[name]["end"], body)
        q["case"] = name
        found.setdefault(name, []).append((q, body[:cut.end()]))
        t = body[cut.end():].strip()
    q["text_all"] = t

cases = {}
for name, items in found.items():
    d = CASE_DEFS[name]
    shared = max((txt for _, txt in items), key=lambda x: ("Overview" in x, x.count("•"), len(x)))
    shared = re.sub(r"\nAgent configuration\n$", "", shared)
    exhibit = None
    for q, _ in items:
        # copies removed by an earlier run no longer exist
        mine = [n for n in q["ex"] if not os.path.exists(img_path(n)) or png_size(n) == d["exhibit"]]
        exhibit = exhibit or next((n for n in mine if os.path.exists(img_path(n))), None)
        q["ex"] = [n for n in q["ex"] if n not in mine]
    cases[name] = {"id": name, "title": f"Case study - {name}", "paragraphs": [fix(x) for x in paragraphs(shared.split("\n"))],
                   "images": [exhibit] if exhibit else [], "caption": d["caption"],
                   "questions": [q["id"] for q, _ in items]}
# exhibit copies that no case or question uses any more
used = {n for c in cases.values() for n in c["images"]} | {n for q in raw for n in q["ex"] + q["ans"]}
for n in os.listdir(os.path.join(ROOT, "site", "img")):
    if n not in used:
        os.remove(os.path.join(ROOT, "site", "img", n))

out = []
for q in raw:
    t = q["text_all"]
    parts = re.split(r"\n(?=[A-F]\. )", t)
    stem_raw = parts[0]
    opts = []
    for p in parts[1:]:
        m = re.match(r"([A-F])\. (.*)", p, re.S)
        if m:
            opts.append({"key": m.group(1), "text": " ".join(x.strip() for x in m.group(2).split("\n") if x.strip())})
    # clean page-break artefacts in options: duplicated keys, and the next option's letter+text glued onto this one
    seen_k, clean = set(), []
    for o in opts:
        if o["key"] not in seen_k:
            seen_k.add(o["key"]); clean.append(o)
    opts = clean
    for o in opts:
        for o2 in opts:
            if o2["key"] == o["key"]:
                continue
            m = re.search(r"\s+" + o2["key"] + r"\s+" + re.escape(o2["text"][:10]), o["text"])
            if m:
                o["text"] = o["text"][:m.start()].strip()
        o["text"] = re.sub(r"\.\s+[A-F]\s+[A-Z][\w\- ]*$", ".", o["text"]).strip()
    stem = [s for s in paragraphs(stem_raw.split("\n")) if not s.startswith("NOTE: Each correct selection")]
    # drop paragraphs duplicated across a PDF page break (identical to the next one, ignoring final period)
    stem = [s for i, s in enumerate(stem)
            if not (i + 1 < len(stem) and s.rstrip(".").strip() == stem[i + 1].rstrip(".").strip())]
    stem = [x for x in map(fix, stem) if x and x not in ("A.", "B.", "C.", "D.", "if")]
    for o in opts:
        o["text"] = fix(o["text"])
    kind = q["kind0"]
    ans = list(q["answer_text"]) if q["answer_text"] else None
    # corrections of answers the PDF gets wrong; the PDF's answer is kept so the site can show it
    override = OVERRIDES.get(str(q["id"]))
    pdf_ans = ans
    if override and "answer" in override:
        ans = override["answer"]
    choose = None
    mm = re.search(r"(?:Which|What are) (two|three|four|five)\b|Select (two|three|four) ", " ".join(stem), re.I)
    if mm:
        choose = {"two": 2, "three": 3, "four": 4, "five": 5}[(mm.group(1) or mm.group(2)).lower()]
    if not kind:
        kind = "multi" if (ans and len(ans) > 1) or choose else "single"
    if ans and not choose and len(ans) > 1:
        choose = len(ans)
    d = {"id": q["id"], "topic": f"Topic {topic_no(q['topic'])}, {TOPIC_NAMES[topic_no(q['topic'])]}", "topicNo": topic_no(q["topic"]), "kind": kind, "text": stem, "options": opts,
         "answer": ans, "choose": choose, "case": q.get("case"),
         "images": q["ex"], "answerImages": q["ans"]}
    if str(q["id"]) in trans:
        t = trans[str(q["id"])]
        if t.get("type") == "mcq-options":
            d["options"] = t["options"]; d["images"] = []
        else:
            d["interactive"] = t
    if override:
        fixed = {"reason": override["reason"], "url": override.get("url")}
        if "rows" in override:  # drag-drop / hotspot: {"row index": "corrected value"}
            t = copy.deepcopy(d["interactive"])
            fixed["pdfRows"] = []
            for i, value in override["rows"].items():
                row = t["rows"][int(i)]
                fixed["pdfRows"].append({"label": row["label"], "answer": row["answer"]})
                row["answer"] = value
            d["interactive"] = t
        elif "blanks" in override:  # inline fill-in-the-blank: {"blank index": "corrected value"}
            t = copy.deepcopy(d["interactive"])
            blanks = [s for s in t["segments"] if isinstance(s, dict)]
            fixed["pdfRows"] = []
            for i, value in override["blanks"].items():
                blank = blanks[int(i)]
                fixed["pdfRows"].append({"label": f"Blank {int(i) + 1}", "answer": blank["answer"]})
                blank["answer"] = value
            d["interactive"] = t
        else:
            fixed["pdfAnswer"] = pdf_ans
        d["correction"] = fixed
    if str(q["id"]) in EXPL:
        d["explanation"] = EXPL[str(q["id"])]
    out.append(d)

os.makedirs(os.path.join(ROOT, "site", "data"), exist_ok=True)
json.dump({"questions": out, "cases": cases},
          open(os.path.join(ROOT, "site", "data", "questions.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(collections.Counter(d["kind"] for d in out))
for k, v in cases.items():
    print(k, v["title"], v["questions"], len(" ".join(v["paragraphs"])))

# unencrypted LOCAL copy (gitignored): when present, the site skips the login screen
with open(os.path.join(ROOT, "site", "data", "questions.local.js"), "w", encoding="utf-8") as f:
    f.write("window.EXAM_DATA = " + json.dumps({"questions": out, "cases": cases}, ensure_ascii=False) + ";")
