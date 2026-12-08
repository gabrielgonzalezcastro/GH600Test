"""Extract text + images per question from the PDFs in Questions/ into tools/raw.json and site/img/."""
import pymupdf, re, json, os, glob, difflib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "site", "img")
os.makedirs(IMG, exist_ok=True)
for f in glob.glob(os.path.join(IMG, "q*.png")):
    os.remove(f)

HEADER_Y, FOOTER_Y = 14, 778      # browser print header / footer
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def pdf_order(path):
    m = re.search(r"Page (\d+)", os.path.basename(path))
    return int(m.group(1)) if m else 0


def within(short, full):
    """True if short's characters appear in full, in order (what is left of a half-cut line)"""
    rest = iter(full)
    return all(c in rest for c in short)


def page_items(page):
    """Text lines and images of one page, top to bottom."""
    lines, imgs = [], []
    for b in page.get_text("dict", clip=pymupdf.INFINITE_RECT())["blocks"]:
        x0, y0, x1, y1 = b["bbox"]
        if b["type"] == 1:
            if (x1 - x0) < 40 or (y1 - y0) < 20 or y1 <= HEADER_Y or y0 >= FOOTER_Y:
                continue
            imgs.append((y0, x0, "I", b))
            continue
        for l in b["lines"]:
            lx0, ly0, _, ly1 = l["bbox"]
            t = "".join(s["text"] for s in l["spans"]).strip()
            if not t or ly1 < HEADER_Y or ly0 > FOOTER_Y:
                continue
            tokens = t.split()
            if ly1 > 750 and sum(map(len, tokens)) / len(tokens) < 2:
                continue  # half-cut glyphs of a line that continues on the next page
            lines.append((ly0, lx0, "T", t))
    return sorted(lines + imgs, key=lambda i: (round(i[0]), i[1]))


questions, digests = {}, set()
for pdf in sorted(glob.glob(os.path.join(ROOT, "Questions", "*.pdf")), key=pdf_order):
    cur, state, header, last_line = None, "pre", None, None
    cut_lines = []  # lines straddling the bottom edge of the previous page
    shown = []  # (question id, x0, width, height) of images already placed
    for page in pymupdf.open(pdf):
        first_on_page, previous_cut, cut_lines = True, cut_lines, []
        for y, x, kind, obj in page_items(page):
            if kind == "I":
                if cur is None:
                    continue
                x0, y0, x1, y1 = obj["bbox"]
                sig = (cur["id"], round(x0), round(x1 - x0), round(y1 - y0))
                if y0 < HEADER_Y and sig in shown:
                    continue  # second half of an image split by the page break
                shown.append(sig)
                # exhibits start at the text margin (89), answer images are indented (131)
                role = "ans" if x0 > 110 else "ex"
                pix = pymupdf.Pixmap(obj["image"])
                if obj.get("mask"):
                    pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(obj["mask"]))
                if pix.colorspace and pix.colorspace.n >= 4:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                digest = (cur["id"], role, pix.width, pix.height, pix.digest)
                if digest in digests:
                    continue  # same picture printed on both sides of a page break
                digests.add(digest)
                name = f"q{cur['id']}-{role}{len(cur[role]) + 1}.png"
                pix.save(os.path.join(IMG, name))
                cur[role].append(name)
                continue

            text = obj.replace("�", "•").replace("", "•")
            # a line cut by the page break is printed on both pages: keep the complete second copy
            if first_on_page and y < 45 and cur is not None:
                full = norm(text)
                while cur["lines"] and cur["lines"][-1] in previous_cut and within(norm(cur["lines"][-1]), full):
                    cur["lines"].pop()
                if cur["lines"] and cur["lines"][-1] == last_line and difflib.SequenceMatcher(None, norm(last_line), full).ratio() > 0.85:
                    cur["lines"].pop()
            if y > 733:
                cut_lines.append(text)
            first_on_page = False
            last_line = text

            if header is not None:
                text, header = header + " " + text, None
            if re.match(r"Question #\d+\s*\(Topic:", text):
                m = re.match(r"Question #(\d+)\s*\(Topic:\s*(.*?)\s*\)\s*$", text)
                if not m:
                    header = text
                    continue
                n = int(m.group(1))
                cur = questions.setdefault(n, {"id": n, "topic": " ".join(m.group(2).split()), "lines": [],
                                               "ex": [], "ans": [], "answer_text": None})
                state = "pre"
                continue
            if cur is None or text == "Next Question" or text.startswith(("CFA Institute does not", "CFA® and", "are registered trademarks")):
                continue
            ma = re.match(r"^Answer:\s*([A-F]{1,6})?\s*$", text)
            if ma:
                state = "ans"
                if ma.group(1):
                    cur["answer_text"] = ma.group(1)
                continue
            if state == "pre":
                cur["lines"].append(text)
            elif re.fullmatch(r"[A-F]{1,6}", text) and not cur["answer_text"]:
                cur["answer_text"] = text

qs = sorted(questions.values(), key=lambda q: q["id"])
json.dump(qs, open(os.path.join(ROOT, "tools", "raw.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(len(qs), "questions; images:", len(os.listdir(IMG)))
