#!/usr/bin/env python3
"""Extract question stems from IGNOU TEE QP PDFs under BharatGen/**/QP/.

English: pdftotext / PyMuPDF
Hindi: same + hinlegacy KrutiDev→Unicode decode
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
from pathlib import Path

import fitz

try:
    from hinlegacy import convert as hi_convert
except ImportError:  # optional for English-only runs
    hi_convert = None

ROOT_DEFAULT = Path(
    "/home/pankaj/code/bharatgen-ibm-yojaka-llm-board/qgen_project/BharatGen"
)

# Noise / instruction lines (not question stems)
SKIP_LINE = re.compile(
    r"(?i)^("
    r"no\.?\s*of\s*printed|term-end|maximum\s*marks|time\s*:|"
    r"p\.?\s*t\.?\s*o\.?|section[\s\-—–]*[abc]|खण्ड|खंड|"
    r"note\s*:|नोट\s*:|uksV|b\.?\s*a\.?\s*\(|"
    r"×+|xxx+|c[–\-]\d+|b[–\-]\d+|"
    r"answer\s+any|attempt\s+any|all\s+questions|"
    r"there\s+are\s+(two|three)\s+sections|"
    r"this\s+paper\s+has|"
    r"कुल\s+मुद्रित|सत्रांत|अधिकतम\s+अंक|समय\s*:"
    r")$"
)

INSTR_START = re.compile(
    r"(?i)^(note\s*:|नोट\s*:|answer\s+any|attempt\s+any|"
    r"explain\s+any|write\s+short\s+notes\s+on\s+any|"
    r"निम्न\S*|fuEufyf|"
    r"this\s+paper\s+has|there\s+are\s+)"
)

MARKS_TAIL = re.compile(r"\s*\d+\s*[×xX]\s*\d+\s*[=त्र]\s*\d+\s*$")
Q_NUM = re.compile(r"^(\d{1,2})[\.\)\-](?:\s+|$)")
# (a)/(b) … or Roman (i)–(viii) … or Hindi (क)/(ख) — longer roman first
SUBPART_RE = re.compile(
    r"^\((?P<label>viii|vii|vi|iv|v|iii|ii|i|[a-e]|[क-ङ])\)\s*(?P<body>.*)$",
    re.I,
)

# KrutiDev PDF markers for (क)(ख)(ग)(घ)(ङ) — protect before decode
RAW_SUBPART_PROTECT = [
    (re.compile(r"\(\[k\)"), "<<KHA>>"),
    (re.compile(r"\(\?k\)"), "<<GHA>>"),
    (re.compile(r"\(\.k\)"), "<<KHA>>"),
    (re.compile(r"\(•\)"), "<<KHA>>"),
    (re.compile(r"\(d\)"), "<<KA>>"),
    (re.compile(r"\(x\)"), "<<GA>>"),
    (re.compile(r"\(³\)"), "<<NGA>>"),
]
PLACEHOLDER_TO_DEV = {
    "<<KA>>": "(क)",
    "<<KHA>>": "(ख)",
    "<<GA>>": "(ग)",
    "<<GHA>>": "(घ)",
    "<<NGA>>": "(ङ)",
}

def extract_raw_text(pdf: Path) -> str:
    """Prefer layout-aware pdftotext; fall back to PyMuPDF."""
    try:
        r = subprocess.run(
            ["pdftotext", "-layout", str(pdf), "-"],
            capture_output=True,
            check=False,
        )
        if r.stdout and len(r.stdout) > 80:
            return r.stdout.decode("utf-8", errors="replace")
    except FileNotFoundError:
        pass
    doc = fitz.open(pdf)
    return "\n".join(page.get_text("text") for page in doc)


def looks_legacy_hindi(text: str) -> bool:
    dev = sum(1 for c in text if "\u0900" <= c <= "\u097F")
    # KrutiDev-style gibberish uses lots of ASCII letters with few Devanagari
    if dev > 40:
        return False
    cues = ("uksV", "iz'u", "fuEufyf", "O;k[;k", "fdUgha", "nhft;s", "vad")
    return sum(1 for c in cues if c in text) >= 2


def protect_raw_hindi_subparts(text: str) -> str:
    """Replace KrutiDev (d)/(x)/… markers with placeholders that survive decode."""
    for pat, token in RAW_SUBPART_PROTECT:
        text = pat.sub(token, text)
    return text


def normalize_hindi_qp_text(text: str) -> str:
    """Restore (क)/(ख) markers, drop IGNOU footers, fix marks 'त्र' → '='."""
    for token, repl in PLACEHOLDER_TO_DEV.items():
        text = text.replace(token, repl)
    # leftover decode forms: ;कद्ध / ;ऽद्ध / ;खद्ध
    text = re.sub(r";([कगघङ])द्ध", r"(\1)", text)
    text = re.sub(r";[खऽ]द्ध", "(ख)", text)
    # footers / headers from KrutiDev decode of B–2186/BHDC–133 etc.
    text = re.sub(r"ब्[^\s\n]*ध्ठभ्क्ब्[^\s\n]*", "", text)
    text = re.sub(r"ठभ्क्ब्[^\s\n]*", "", text)
    text = re.sub(r"(?m)^\s*ख्\d+,?\s*$", "", text)
    text = re.sub(r"ख्\d+,?", "", text)
    text = re.sub(r"च्ण्\s*ज्ण्\s*व्ण्", "", text)
    text = re.sub(r"×{3,}", "", text)
    text = re.sub(r"(\d+)\s*[×xX]\s*(\d+)\s*त्र\s*(\d+)", r"\1×\2=\3", text)
    return text


def decode_hindi(text: str) -> tuple[str, str]:
    """Return (normalized unicode text, decode_method)."""
    if not looks_legacy_hindi(text):
        return normalize_hindi_qp_text(text), "unicode_or_english"
    protected = protect_raw_hindi_subparts(text)
    if hi_convert is None:
        return normalize_hindi_qp_text(protected), "legacy_undecoded"
    try:
        res = hi_convert(protected)
        uni = getattr(res, "unicode_text", None) or str(res)
        font = getattr(res, "detected_font", "krutidev")
        return normalize_hindi_qp_text(uni), f"hinlegacy:{font}"
    except Exception as e:
        return normalize_hindi_qp_text(protected), f"decode_failed:{e}"


def is_instruction_only(text: str) -> bool:
    """True for paper directions / 'answer any N' lines, not real stems."""
    t = text.strip()
    if not t:
        return True
    if INSTR_START.match(t):
        return True
    if re.search(
        r"(?i)^explain any|^explain the meaning|^write short notes on any|"
        r"^answer any|^attempt any",
        t,
    ):
        return True
    # Hindi: "निम्नलिखित … कीजिए / टिप्पणियाँ लिखिए"
    if re.search(r"निम्न\S*|किन्हीं", t) and re.search(
        r"कीजिए|कीजिये|लिखिए|लिखिये|लिख्िाए|व्याख्या|टिप्पणी", t
    ):
        return True
    return False


def load_hindi_text(pdf: Path, ocr_root: Path | None) -> tuple[str, str]:
    """Prefer Tesseract OCR dump when present; else pdftotext+hinlegacy."""
    if ocr_root is not None:
        ocr_file = ocr_root / pdf.stem / "fulltext_ocr.txt"
        if ocr_file.is_file() and ocr_file.stat().st_size > 80:
            raw = ocr_file.read_text(encoding="utf-8")
            raw = re.sub(r"(?m)^==== PAGE \d+ ====\s*", "", raw)
            return normalize_hindi_qp_text(raw), "tesseract_ocr"
    raw = extract_raw_text(pdf)
    return decode_hindi(raw)


def normalize_lines(text: str) -> list[str]:
    lines = []
    for ln in text.splitlines():
        ln = ln.replace("\u00a0", " ").strip()
        if not ln:
            continue
        # drop form-feed leftovers
        ln = ln.replace("\x0c", "").strip()
        if ln:
            lines.append(ln)
    return lines


def is_junk(line: str) -> bool:
    if SKIP_LINE.match(line):
        return True
    if re.fullmatch(r"[\[\]\d\s]+", line):  # page numbers like [2]
        return True
    # "[2] BEGC–101" header lines
    if re.fullmatch(r"\[\d+\]\s*[A-Z]{2,}[A-Z0-9–\-]*", line):
        return True
    if re.fullmatch(r"[A-Z]{2,}[C–\-]\d+.*", line):  # C–2165/BEGC–101
        return True
    if re.fullmatch(r"[CB][–\-]\d+/\S+", line):
        return True
    if len(line) <= 2 and line in {"×", "x", "X"}:
        return True
    return False


def strip_inline_noise(text: str) -> str:
    text = re.sub(r"\s*\[\d+\]\s*[A-Z]{2,}[A-Z0-9–\-]*\s*", " ", text)
    text = re.sub(r"\s+[CB][–\-]\d+/\S+", " ", text)
    text = re.sub(r"\s+P\.?\s*T\.?\s*O\.?", " ", text, flags=re.I)
    text = re.sub(r"ब्[^\s]*ध्ठभ्क्ब्[^\s]*", " ", text)
    text = re.sub(r"ठभ्क्ब्\S*", " ", text)
    text = re.sub(r"ख्\d+,?", " ", text)
    text = re.sub(r"च्ण्\s*ज्ण्\s*व्ण्", " ", text)
    text = MARKS_TAIL.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def split_glued_subparts(stems: list[dict]) -> list[dict]:
    """If wrap-join glued '(v) …' into previous stem, split them apart."""
    glue = re.compile(
        r"\s+\((?P<label>viii|vii|vi|iv|v|iii|ii|i|[a-e]|[क-ङ])\)\s+",
        re.I,
    )
    out: list[dict] = []
    for row in stems:
        s = row["stem"]
        matches = list(glue.finditer(s))
        if not matches:
            out.append(row)
            continue
        parent = row["qid"].split("(")[0]
        spans = [(row["qid"], s[: matches[0].start()].strip())]
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(s)
            spans.append((f"{parent}({m.group('label').lower()})", s[m.end() : end].strip()))
        for qid, body in spans:
            if body and len(body) > 5:
                r = dict(row)
                r["qid"] = qid
                r["stem"] = body
                out.append(r)
    return out


def join_soft_wraps(lines: list[str]) -> list[str]:
    """Merge wrapped lines that are not new question / subpart / section starts."""
    out: list[str] = []
    for ln in lines:
        if is_junk(ln):
            continue
        start_new = bool(
            Q_NUM.match(ln)
            or SUBPART_RE.match(ln)
            or re.match(r"(?i)^section[\s\-—–]*[abc]", ln)
            or re.match(r"^(खण्ड|खंड)", ln)
            or INSTR_START.match(ln)
        )
        if out and not start_new:
            prev = out[-1]
            # don't glue after a completed sentence ending with marks formula alone
            if MARKS_TAIL.search(prev) and INSTR_START.match(ln):
                out.append(ln)
            elif prev.endswith("-") or prev.endswith("–"):
                out[-1] = prev.rstrip("-–") + ln.lstrip()
            else:
                out[-1] = prev + " " + ln
        else:
            out.append(ln)
    return out


def current_section(line: str, prev: str) -> str:
    m = re.match(r"(?i)^section[\s\-—–]*([abc])\b", line)
    if m:
        return m.group(1).upper()
    m = re.match(r"^(?:खण्ड|खंड)[\s\-—–]*([कखगABC])", line)
    if m:
        g = m.group(1)
        return {"क": "A", "ख": "B", "ग": "C", "A": "A", "B": "B", "C": "C"}.get(g, g)
    return prev


def parse_stems(text: str, *, course: str, paper: str, lang: str) -> list[dict]:
    lines = join_soft_wraps(normalize_lines(text))
    stems: list[dict] = []
    section = ""
    qnum = ""
    pending_instr = ""

    i = 0
    while i < len(lines):
        ln = lines[i]
        sec = current_section(ln, section)
        if sec != section and re.match(r"(?i)^(section|खण्ड|खंड)", ln):
            section = sec
            i += 1
            continue

        if INSTR_START.match(ln) or (
            re.search(r"(?i)answer any|attempt any|किन्हीं|fdUgha|words each|शब्द", ln)
            and not Q_NUM.match(ln)
            and not re.match(r"^\([a-eA-Eक-ङ]\)", ln)
        ):
            # keep instruction as context for following list items
            pending_instr = MARKS_TAIL.sub("", ln).strip()
            # If instruction itself embeds the verb+list (Write short notes on any two…)
            # stems are the (a)(b) items that follow.
            i += 1
            continue

        m_q = Q_NUM.match(ln)
        if m_q:
            qnum = m_q.group(1)
            rest = ln[m_q.end() :].strip()
            # "1. (a) …" / "1. (i) …" or "1. Explain any four…"
            m_sub = SUBPART_RE.match(rest)
            if m_sub:
                stem = MARKS_TAIL.sub("", m_sub.group("body")).strip()
                if stem and len(stem) > 8:
                    stems.append(
                        _row(
                            course,
                            paper,
                            lang,
                            section,
                            f"{qnum}({m_sub.group('label').lower()})",
                            stem,
                            pending_instr,
                        )
                    )
            elif rest and len(rest) > 8:
                stem = MARKS_TAIL.sub("", rest).strip()
                if is_instruction_only(stem):
                    pending_instr = stem
                else:
                    stems.append(
                        _row(
                            course,
                            paper,
                            lang,
                            section,
                            qnum,
                            stem,
                            pending_instr,
                        )
                    )
            i += 1
            continue

        m_sub = SUBPART_RE.match(ln)
        if m_sub:
            stem = MARKS_TAIL.sub("", m_sub.group("body")).strip()
            label = (
                f"{qnum}({m_sub.group('label').lower()})"
                if qnum
                else m_sub.group("label").lower()
            )
            if stem and len(stem) > 5:
                stems.append(
                    _row(course, paper, lang, section, label, stem, pending_instr)
                )
            i += 1
            continue

        # Bare numbered-like Hindi "1-" already handled; leftover prose under section
        i += 1

    return stems


def _row(
    course: str,
    paper: str,
    lang: str,
    section: str,
    qid: str,
    stem: str,
    instruction: str,
) -> dict:
    stem = strip_inline_noise(stem)
    # strip trailing marks-only crumbs like "16" after Hindi decode
    stem = re.sub(r"\s+\d{1,3}\s*$", "", stem).strip()
    return {
        "course": course,
        "paper": paper,
        "lang": lang,
        "section": section,
        "qid": qid,
        "stem": stem,
        "instruction_context": strip_inline_noise(instruction or ""),
    }


def process_pdf(
    pdf: Path, *, ocr_root: Path | None = None
) -> tuple[list[dict], dict, str]:
    course = pdf.stem.split("_")[0]
    lang = "HI" if "BA HINDI" in pdf.parts else "EN"
    if lang == "HI":
        text, method = load_hindi_text(pdf, ocr_root)
    else:
        text, method = extract_raw_text(pdf), "english"
    stems = split_glued_subparts(
        parse_stems(text, course=course, paper=pdf.name, lang=lang)
    )
    meta = {
        "file": pdf.name,
        "path": str(pdf),
        "course": course,
        "lang": lang,
        "decode": method,
        "chars_text": len(text),
        "n_stems": len(stems),
        "pages": len(fitz.open(pdf)),
    }
    return stems, meta, text


def main() -> int:
    p = argparse.ArgumentParser(description="Extract QP question stems")
    p.add_argument("--root", type=Path, default=ROOT_DEFAULT)
    p.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "output" / "qp_stems",
    )
    p.add_argument(
        "--ocr-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "output" / "qp_ocr_hi_unlimited",
        help="OCR dumps for Hindi QPs (Unlimited-OCR preferred)",
    )
    p.add_argument("--lang", choices=["all", "EN", "HI"], default="all")
    args = p.parse_args()

    qps = sorted(args.root.rglob("QP/*.pdf"))
    if args.lang != "all":
        qps = [
            q
            for q in qps
            if ("BA HINDI" in q.parts) == (args.lang == "HI")
        ]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    all_stems: list[dict] = []
    metas: list[dict] = []

    for pdf in qps:
        stems, meta, text = process_pdf(pdf, ocr_root=args.ocr_dir)
        all_stems.extend(stems)
        metas.append(meta)
        # per-paper JSON + cleaned text dump
        paper_dir = args.out_dir / meta["course"] / pdf.stem
        paper_dir.mkdir(parents=True, exist_ok=True)
        (paper_dir / "fulltext.txt").write_text(text, encoding="utf-8")
        (paper_dir / "stems.json").write_text(
            json.dumps(stems, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(
            f"{pdf.name:28s} {meta['lang']} stems={meta['n_stems']:3d}  {meta['decode']}"
        )

    # combined
    (args.out_dir / "all_stems.json").write_text(
        json.dumps(all_stems, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "papers_meta.json").write_text(
        json.dumps(metas, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with (args.out_dir / "all_stems.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "course",
                "paper",
                "lang",
                "section",
                "qid",
                "stem",
                "instruction_context",
            ],
        )
        w.writeheader()
        w.writerows(all_stems)

    n_en = sum(1 for s in all_stems if s["lang"] == "EN")
    n_hi = sum(1 for s in all_stems if s["lang"] == "HI")
    print(
        f"\nDone: {len(qps)} papers → {len(all_stems)} stems "
        f"(EN={n_en}, HI={n_hi})"
    )
    print(f"Output: {args.out_dir}")
    print(f"  all_stems.json / all_stems.csv / papers_meta.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
