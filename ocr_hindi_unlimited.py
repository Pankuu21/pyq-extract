#!/usr/bin/env python3
"""Batch Unlimited-OCR on all Hindi TEE QPs (runs in background).

Writes: output/qp_ocr_hi_unlimited/<PAPER>/fulltext_ocr.txt
Skip papers that already have a non-empty fulltext_ocr.txt unless --force.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

# allow importing sibling ocr_pdf
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ocr_pdf import ocr_pdf  # noqa: E402

ROOT_DEFAULT = Path(
    "/home/pankaj/code/bharatgen-ibm-yojaka-llm-board/qgen_project/BharatGen"
)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=ROOT_DEFAULT)
    p.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "output" / "qp_ocr_hi_unlimited",
    )
    p.add_argument("--base-url", default="http://127.0.0.1:11441")
    p.add_argument("--model", default="frob/unlimited-ocr:q8_0")
    p.add_argument("--only", default="", help="Filter PDF name substring")
    p.add_argument("--force", action="store_true")
    p.add_argument("--timeout", type=int, default=900)
    args = p.parse_args()

    qps = sorted(args.root.rglob("BA HINDI/**/QP/*.pdf"))
    if args.only:
        qps = [q for q in qps if args.only in q.name]

    log_path = args.out_dir / "batch_log.jsonl"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Hindi QPs to OCR (Unlimited-OCR): {len(qps)}", flush=True)
    print(f"Out: {args.out_dir}", flush=True)

    for i, pdf in enumerate(qps, 1):
        dest = args.out_dir / pdf.stem
        done = dest / "pages_all.txt"
        # ocr_pdf writes pages_{first}-{last}.txt — also accept any pages_*.txt
        existing = list(dest.glob("pages_*.txt")) if dest.exists() else []
        if existing and not args.force:
            # also ensure a stable alias
            alias = dest / "fulltext_ocr.txt"
            if not alias.exists():
                alias.write_text(existing[0].read_text(encoding="utf-8"), encoding="utf-8")
            print(f"[{i}/{len(qps)}] SKIP {pdf.name}", flush=True)
            continue

        print(f"[{i}/{len(qps)}] OCR {pdf.name} …", flush=True)
        t0 = time.time()
        try:
            combined = ocr_pdf(
                pdf.resolve(),
                dest,
                base_url=args.base_url,
                model=args.model,
                timeout=args.timeout,
                save_png=False,
            )
            # stable name for stem extractor
            (dest / "fulltext_ocr.txt").write_text(
                combined.read_text(encoding="utf-8"), encoding="utf-8"
            )
            elapsed = time.time() - t0
            rec = {
                "file": pdf.name,
                "ok": True,
                "seconds": round(elapsed, 1),
                "out": str(combined),
            }
            print(f"  DONE {pdf.name} in {elapsed/60:.1f} min", flush=True)
        except Exception as e:
            rec = {"file": pdf.name, "ok": False, "error": str(e)}
            print(f"  FAIL {pdf.name}: {e}", flush=True)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print("ALL DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
