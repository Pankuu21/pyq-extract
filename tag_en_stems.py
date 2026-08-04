#!/usr/bin/env python3
"""Step 2 — tag English QP stems as:
   (template_id, course, section, marks, content_entity)

section = QP Section A/B/C (exam paper block), not syllabus unit.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

STEMS_DEFAULT = Path(__file__).resolve().parent / "output" / "qp_stems" / "all_stems_en.json"
OUT_DIR_DEFAULT = Path(__file__).resolve().parent / "output" / "qp_stems"

# Ordered: first match wins. (regex, template_id)
TEMPLATES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(?i)^explain\s+(the\s+)?(following\s+)?passage|^explain\s+with\s+reference"), "rtc_explain_passage"),
    (re.compile(r"(?i)^explain\s+the\s+meaning\s+of"), "rtc_explain_stanza"),
    (re.compile(r"(?i)^attempt\s+a\s+critical\s+appreciation"), "critical_appreciation"),
    (re.compile(r"(?i)^critically\s+(analyse|analyze|examine|evaluate|comment)"), "critically_x"),
    (re.compile(r"(?i)^write\s+a\s+short\s+note\s+on"), "write_short_note"),
    (re.compile(r"(?i)^write\s+short\s+notes?\s+on"), "write_short_notes"),
    (re.compile(r"(?i)^write\s+a\s+critical\s+note"), "write_critical_note"),
    (re.compile(r"(?i)^write\s+a\s+(brief\s+)?note\s+on"), "write_note"),
    (re.compile(r"(?i)^write\s+an?\s+essay\s+on"), "write_essay"),
    (re.compile(r"(?i)^write\s+a\s+character\s+sketch"), "character_sketch"),
    (re.compile(r"(?i)^differentiate\s+between|^distinguish\s+between"), "differentiate"),
    (re.compile(r"(?i)^compare(\s+and\s+contrast)?"), "compare"),
    (re.compile(r"(?i)^comment\s+on"), "comment_on"),
    (re.compile(r"(?i)^discuss"), "discuss"),
    (re.compile(r"(?i)^examine"), "examine"),
    (re.compile(r"(?i)^analyse|^analyze"), "analyse"),
    (re.compile(r"(?i)^evaluate"), "evaluate"),
    (re.compile(r"(?i)^illustrate"), "illustrate"),
    (re.compile(r"(?i)^elucidate"), "elucidate"),
    (re.compile(r"(?i)^describe"), "describe"),
    (re.compile(r"(?i)^trace"), "trace"),
    (re.compile(r"(?i)^would\s+(it\s+be\s+right|you\s+agree)"), "would_agree_eval"),
    (re.compile(r"(?i)^do\s+you\s+(agree|think)"), "do_you_agree"),
    (re.compile(r"(?i)^how\s+(does|do|is|are|did|can|would)"), "how_question"),
    (re.compile(r"(?i)^why\s+(did|do|does|is|are|was|were|do\s+you)"), "why_question"),
    (re.compile(r"(?i)^what\s+(is|are|was|were|do|does|did|purpose|were)"), "what_question"),
    (re.compile(r"(?i)^explain\s+the\s+(concept|significance|theme|characteristics)"), "explain_concept"),
    (re.compile(r"(?i)^explain"), "explain"),
]

# Verb-ish openings → not a quoted RTC passage
VERBISH = re.compile(
    r"(?i)^(write|discuss|comment|examine|explain|analyse|analyze|critically|"
    r"differentiate|distinguish|compare|evaluate|illustrate|elucidate|describe|"
    r"trace|would|do\s+you|how|why|what|attempt\s+a\s+critical|describe|"
    r"in\s+.+,?\s+how\s+)"
)

JUNK_STEM = re.compile(
    r"(?i)^(attempt\s+questions\s+from|attempt\s+four\s+questions|"
    r"answer\s+questions\s+from\s+all|this\s+paper\s+has|"
    r"note\s*:|there\s+are\s+(two|three)\s+sections)"
)

MARKS_IN_INSTR = re.compile(
    r"(\d+)\s*[×xX]\s*(\d+)\s*=\s*(\d+)|"
    r"(?:about\s+)?(\d{2,4})\s*(?:[-–]\s*\d{2,4})?\s*words|"
    r"(\d+)\s*marks?",
    re.I,
)


def assign_template(stem: str) -> tuple[str, str]:
    """Return (template_id, content_entity)."""
    s = stem.strip()
    # "In X, how does …" / "In X, discuss …"
    m_in = re.match(r"(?i)^In\s+.+?,\s*(how|why|what|discuss|examine|explain)\b", s)
    if m_in:
        verb = m_in.group(1).lower()
        tid = {
            "how": "how_question",
            "why": "why_question",
            "what": "what_question",
            "discuss": "discuss",
            "examine": "examine",
            "explain": "explain",
        }[verb]
        return tid, s[:240]

    if not VERBISH.match(s):
        if s.startswith(("“", '"', "'", "‘")) or len(s.split()) > 25:
            return "rtc_passage_quote", s[:240]
        return "short_note_topic", s[:240]

    for pat, tid in TEMPLATES:
        m = pat.match(s)
        if m:
            entity = s[m.end() :].strip(" :.–—–,")
            entity = re.sub(r"\s+", " ", entity)
            # cut glued next-section instructions
            entity = re.split(
                r"(?i)\s+(?:I{1,3}|IV|V)\.\s+Answer|\s+Section[\s\-—–]*[ABC]\b|"
                r"\s+Answer any|\s+Attempt any",
                entity,
                maxsplit=1,
            )[0]
            entity = re.sub(
                r"(?i)\s*(Give suitable examples.*|Give examples.*|Substantiate.*|"
                r"Elaborate.*|Discuss\.?$|with reference to the context.*)$",
                "",
                entity,
            ).strip(" .?")
            return tid, entity[:240] if entity else s[:240]
    return "other", s[:240]


def parse_section_map(fulltext: str) -> dict[str, str]:
    """Map top-level question numbers → Section A/B/C from paper fulltext."""
    # Find section headers and following question numbers
    text = fulltext.replace("\u00a0", " ")
    # Normalize Section—A / Section-A / Section A
    parts = re.split(r"(?i)(?=Section[\s\-—–]*[ABC]\b)", text)
    q_to_sec: dict[str, str] = {}
    current = ""
    for part in parts:
        m = re.match(r"(?i)Section[\s\-—–]*([ABC])\b", part.strip())
        if m:
            current = m.group(1).upper()
        if not current:
            continue
        for qm in re.finditer(r"(?m)^\s*(\d{1,2})[\.\)]\s+", part):
            q_to_sec[qm.group(1)] = current
    return q_to_sec


def marks_from_instruction(instr: str, section: str) -> int | None:
    """Infer per-question marks from section instruction (N×M=Total → M)."""
    if not instr:
        return None
    # Prefer N×M=Total → marks per Q = M
    m = re.search(r"(\d+)\s*[×xX]\s*(\d+)\s*=\s*(\d+)", instr)
    if m:
        return int(m.group(2))
    # Fallback common IGNOU patterns by section if formula missing
    defaults = {"A": 5, "B": 10, "C": 20}
    return defaults.get(section)


def load_fulltext(stems_root: Path, course: str, paper: str) -> str:
    stem_name = paper.replace(".pdf", "")
    path = stems_root / course / stem_name / "fulltext.txt"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return ""


def section_marks_map(fulltext: str) -> dict[str, int]:
    """For each Section A/B/C, get per-question marks from N×M=Total."""
    out: dict[str, int] = {}
    for m in re.finditer(
        r"(?is)Section[\s\-—–]*([ABC])\b(.{0,400}?)(\d+)\s*[×xX]\s*(\d+)\s*=\s*(\d+)",
        fulltext,
    ):
        sec, _chunk, _n, per, _tot = m.group(1).upper(), m.group(2), m.group(3), int(m.group(4)), m.group(5)
        out[sec] = per
    return out


def tag_stems(stems: list[dict], stems_root: Path) -> list[dict]:
    sec_maps: dict[str, dict[str, str]] = {}
    marks_maps: dict[str, dict[str, int]] = {}
    out: list[dict] = []

    for row in stems:
        paper = row["paper"]
        stem = row["stem"].strip()
        # drop glued next-block instructions from stem body
        stem = re.split(
            r"(?i)\s+(?:I{1,3}|IV|V)\.\s+Answer|\s+Section[\s\-—–]*[ABC]\b\s+Note",
            stem,
            maxsplit=1,
        )[0].strip()
        if JUNK_STEM.match(stem) or len(stem) < 8:
            continue

        if paper not in sec_maps:
            ft = load_fulltext(stems_root, row["course"], paper)
            sec_maps[paper] = parse_section_map(ft)
            marks_maps[paper] = section_marks_map(ft)

        qid = row.get("qid") or ""
        parent = qid.split("(")[0]
        section = row.get("section") or sec_maps[paper].get(parent, "")
        instr = row.get("instruction_context") or ""
        if not section:
            if re.search(r"(?i)reference to the context|150 words|stanzas?", instr):
                section = "A"
            elif re.search(r"(?i)short note|250 words|300 words", instr):
                section = "B"
            elif re.search(r"(?i)350|400|500|600 words", instr):
                section = "C"
            else:
                try:
                    n = int(parent)
                    section = "A" if n == 1 else ("B" if n == 2 else "C")
                except ValueError:
                    section = ""

        template_id, content_entity = assign_template(stem)
        if section == "A" and template_id in {"other", "short_note_topic"} and not VERBISH.match(stem):
            if len(stem.split()) > 12 or stem.startswith(("“", '"', "'", "‘")):
                template_id = "rtc_passage_quote"

        marks = marks_maps[paper].get(section)
        if marks is None:
            marks = marks_from_instruction(instr, section)

        out.append(
            {
                "course": row["course"],
                "paper": paper,
                "qid": qid,
                "template_id": template_id,
                "section": section,
                "marks": marks,
                "content_entity": content_entity,
                "stem": stem,
                "instruction_context": instr,
            }
        )
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Tag English QP stems (step 2)")
    p.add_argument("--stems", type=Path, default=STEMS_DEFAULT)
    p.add_argument(
        "--stems-root",
        type=Path,
        default=Path(__file__).resolve().parent / "output" / "qp_stems",
    )
    p.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    args = p.parse_args()

    stems = json.loads(args.stems.read_text(encoding="utf-8"))
    tagged = tag_stems(stems, args.stems_root)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.out_dir / "all_stems_en_tagged.json"
    csv_path = args.out_dir / "all_stems_en_tagged.csv"
    json_path.write_text(json.dumps(tagged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    fields = [
        "course",
        "paper",
        "qid",
        "template_id",
        "section",
        "marks",
        "content_entity",
        "stem",
        "instruction_context",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(tagged)

    # summary
    from collections import Counter

    tc = Counter(r["template_id"] for r in tagged)
    sc = Counter(r["section"] for r in tagged)
    print(f"Tagged {len(tagged)} English stems")
    print("\nTemplates:")
    for k, v in tc.most_common():
        print(f"  {v:3d}  {k}")
    print("\nQP sections:")
    for k, v in sc.most_common():
        print(f"  {v:3d}  Section {k or '?'}")
    print(f"\nWrote {json_path}")
    print(f"Wrote {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
