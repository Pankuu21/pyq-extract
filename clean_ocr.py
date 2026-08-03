#!/usr/bin/env python3
"""Remove bbox tags, footers, and instruction noise from Unlimited-OCR text."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

FOOTER_RE = re.compile(r"^\s*footer\b", re.IGNORECASE)
NOISE_RE = re.compile(
    r"^\s*(Do not use|Special formatting rules)\b",
    re.IGNORECASE,
)
BOX_RE = re.compile(
    r"^\s*(?:title|text|header|image|table|caption)\s+\[[^\]]+\]\s*(.*)$",
    re.IGNORECASE,
)


def clean_text(text: str, *, strip_boxes: bool = True, drop_noise: bool = True) -> str:
    out: list[str] = []
    for line in text.splitlines():
        if FOOTER_RE.match(line):
            continue
        if drop_noise and NOISE_RE.match(line):
            continue
        if strip_boxes:
            m = BOX_RE.match(line)
            if m:
                content = m.group(1).strip()
                if content and content != "[Non-Text]":
                    out.append(content)
                continue
        out.append(line.rstrip())
    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned + ("\n" if cleaned else "")


def main() -> int:
    p = argparse.ArgumentParser(description="Clean Unlimited-OCR .txt files")
    p.add_argument("paths", nargs="+", help="OCR .txt file(s) or directories")
    p.add_argument("--inplace", action="store_true")
    p.add_argument("--suffix", default="_clean")
    p.add_argument("--keep-boxes", action="store_true")
    p.add_argument("--keep-noise", action="store_true")
    args = p.parse_args()

    files: list[Path] = []
    for raw in args.paths:
        path = Path(raw).expanduser().resolve()
        if path.is_dir():
            files.extend(sorted(path.glob("*.txt")))
        elif path.is_file():
            files.append(path)
        else:
            print(f"skip (not found): {path}")

    if not files:
        print("No .txt files found")
        return 1

    for f in files:
        if f.name.endswith(f"{args.suffix}.txt") and not args.inplace:
            continue
        cleaned = clean_text(
            f.read_text(encoding="utf-8", errors="replace"),
            strip_boxes=not args.keep_boxes,
            drop_noise=not args.keep_noise,
        )
        out = f if args.inplace else f.with_name(f.stem + args.suffix + f.suffix)
        out.write_text(cleaned, encoding="utf-8")
        print(f"{f.name} → {out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
