#!/usr/bin/env python3
"""OCR a PYQ PDF with Unlimited-OCR (Ollama vision model).

Renders each page → PNG → Unlimited-OCR → combined text for extract_questions.py.
"""

from __future__ import annotations

import argparse
import base64
import json
import time
from pathlib import Path

import fitz
import requests

from clean_ocr import clean_text

DEFAULT_OCR_URL = "http://127.0.0.1:11441/api/generate"
DEFAULT_OCR_MODEL = "frob/unlimited-ocr:q8_0"
OCR_PROMPT = "Extract all text from this document accurately, maintaining the structure."


def _generate_url(base_url: str) -> str:
    u = base_url.rstrip("/")
    return u if u.endswith("/api/generate") else f"{u}/api/generate"


def ocr_page_image(png_bytes: bytes, *, base_url: str, model: str, timeout: int) -> str:
    r = requests.post(
        _generate_url(base_url),
        json={
            "model": model,
            "prompt": OCR_PROMPT,
            "stream": False,
            "images": [base64.b64encode(png_bytes).decode("utf-8")],
        },
        timeout=timeout,
    )
    r.raise_for_status()
    return (r.json().get("response") or "").strip()


def ocr_pdf(
    pdf: Path,
    out_dir: Path,
    *,
    base_url: str = DEFAULT_OCR_URL,
    model: str = DEFAULT_OCR_MODEL,
    pages: list[int] | None = None,
    dpi_scale: float = 2.0,
    timeout: int = 600,
    save_png: bool = False,
) -> Path:
    """OCR selected pages (1-based). Returns path to combined pages_*.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf)
    n = doc.page_count
    page_nums = pages or list(range(1, n + 1))
    page_nums = [p for p in page_nums if 1 <= p <= n]

    meta = []
    parts: list[str] = []

    for p1 in page_nums:
        idx = p1 - 1
        pix = doc[idx].get_pixmap(matrix=fitz.Matrix(dpi_scale, dpi_scale))
        png = pix.tobytes("png")
        if save_png:
            (out_dir / f"page_{p1:02d}.png").write_bytes(png)

        print(f"OCR page {p1}/{n} …", flush=True)
        t0 = time.time()
        raw = ocr_page_image(png, base_url=base_url, model=model, timeout=timeout)
        elapsed = time.time() - t0
        page_txt = out_dir / f"page_{p1:02d}.txt"
        page_txt.write_text(raw + "\n", encoding="utf-8")
        cleaned = clean_text(raw)
        parts.append(f"==== PAGE {p1} ====\n{cleaned}")
        meta.append(
            {
                "page": p1,
                "chars": len(raw),
                "seconds": round(elapsed, 1),
            }
        )
        print(f"  → {len(raw)} chars in {elapsed:.1f}s", flush=True)

    first, last = page_nums[0], page_nums[-1]
    combined = out_dir / f"pages_{first}-{last}.txt"
    combined.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    (out_dir / "ocr_meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )
    print(f"Wrote {combined}")
    return combined


def main() -> int:
    p = argparse.ArgumentParser(description="OCR a PYQ PDF with Unlimited-OCR")
    p.add_argument("pdf", type=Path, help="Path to PYQ PDF")
    p.add_argument(
        "--out-dir",
        type=Path,
        default=Path("output"),
        help="Output directory (default: ./output)",
    )
    p.add_argument(
        "--pages",
        default="",
        help="1-based pages, e.g. 1-3 or 1,2,5 (default: all)",
    )
    p.add_argument("--base-url", default=DEFAULT_OCR_URL)
    p.add_argument("--model", default=DEFAULT_OCR_MODEL)
    p.add_argument("--save-png", action="store_true")
    p.add_argument("--timeout", type=int, default=600)
    args = p.parse_args()

    pages = None
    if args.pages.strip():
        pages = []
        for chunk in args.pages.split(","):
            chunk = chunk.strip()
            if "-" in chunk:
                a, b = chunk.split("-", 1)
                pages.extend(range(int(a), int(b) + 1))
            else:
                pages.append(int(chunk))

    if not args.pdf.is_file():
        print(f"PDF not found: {args.pdf}")
        return 1

    ocr_pdf(
        args.pdf.resolve(),
        args.out_dir.resolve(),
        base_url=args.base_url,
        model=args.model,
        pages=pages,
        timeout=args.timeout,
        save_png=args.save_png,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
