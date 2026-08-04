#!/usr/bin/env python3
"""OCR Hindi QP PDFs with Tesseract (hin+eng) for clean Unicode stems.

Unlimited-OCR is accurate but too slow for ~60 pages; Tesseract is fast
and preserves Devanagari + (क)/(ख) markers needed for stem splitting.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import fitz

ROOT_DEFAULT = Path(
    "/home/pankaj/code/bharatgen-ibm-yojaka-llm-board/qgen_project/BharatGen"
)


def ocr_page_tesseract(png: bytes, *, lang: str = "hin+eng", psm: int = 6) -> str:
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(png)
        tmp = Path(f.name)
    try:
        r = subprocess.run(
            ["tesseract", str(tmp), "stdout", "-l", lang, "--psm", str(psm)],
            capture_output=True,
            text=True,
            check=False,
        )
        return (r.stdout or "").strip()
    finally:
        tmp.unlink(missing_ok=True)


def ocr_pdf(pdf: Path, out_dir: Path, *, dpi: float = 2.5, lang: str = "hin+eng") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf)
    parts: list[str] = []
    meta = []
    for i in range(doc.page_count):
        p1 = i + 1
        pix = doc[i].get_pixmap(matrix=fitz.Matrix(dpi, dpi))
        png = pix.tobytes("png")
        t0 = time.time()
        text = ocr_page_tesseract(png, lang=lang)
        elapsed = time.time() - t0
        (out_dir / f"page_{p1:02d}.txt").write_text(text + "\n", encoding="utf-8")
        parts.append(f"==== PAGE {p1} ====\n{text}")
        meta.append({"page": p1, "chars": len(text), "seconds": round(elapsed, 1)})
        print(f"  page {p1}/{doc.page_count}: {len(text)} chars in {elapsed:.1f}s", flush=True)

    combined = out_dir / "fulltext_ocr.txt"
    combined.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    (out_dir / "ocr_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return combined


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=ROOT_DEFAULT)
    p.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "output" / "qp_ocr_hi",
    )
    p.add_argument("--only", default="", help="Substring filter on PDF name")
    p.add_argument("--force", action="store_true")
    args = p.parse_args()

    qps = sorted(args.root.rglob("BA HINDI/**/QP/*.pdf"))
    if args.only:
        qps = [q for q in qps if args.only in q.name]
    print(f"Hindi QPs: {len(qps)}")

    for pdf in qps:
        dest = args.out_dir / pdf.stem
        done = dest / "fulltext_ocr.txt"
        if done.exists() and not args.force:
            print(f"SKIP {pdf.name} (exists)")
            continue
        print(f"OCR {pdf.name} …", flush=True)
        ocr_pdf(pdf, dest)
        print(f"  → {done}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
