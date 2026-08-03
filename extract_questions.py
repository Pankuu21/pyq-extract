#!/usr/bin/env python3
"""Send OCR text to a text LLM and extract structured PYQ questions for analysis."""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import requests

from clean_ocr import clean_text

EXTRACT_PROMPT = """
You extract exam / assignment questions from OCR text of a past-year question (PYQ) paper.

Goals:
1. Extract EVERY real question students must answer.
2. Expand sub-parts: if a stem has (a)/(b)/(c), emit each as its own question
   with enough stem context to stand alone.
3. Skip non-questions: headers, course codes alone, Time/Maximum Marks lines,
   section titles with no question body, mark-scheme only lines (e.g. 2×10=20),
   page footers, and OCR instruction noise.
4. Keep the original language. Do not invent content.
5. question_type: MCQ|SHORT|LONG|FILL|TF|CASE|NUM
6. bloom: remember|understand|apply|analyze|evaluate|create
7. marks: numeric when stated; otherwise infer from section notes if clear, else 10.
8. topic: short label (question number or theme).
9. options: MCQ choices; otherwise [].
10. reference_answer: "" unless an answer key is present.

Return ONLY a JSON array. Each element:
  question_text, question_type, bloom, marks, topic, options, reference_answer
""".strip()


def parse_json_array(raw: str) -> list:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    raw = re.sub(r"<think>[\s\S]*?</think>", "", raw).strip()
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return [data]
    except json.JSONDecodeError:
        pass
    m = re.search(r"\[[\s\S]*\]", raw)
    if not m:
        raise ValueError("No JSON array in model output")
    return json.loads(m.group(0))


def ollama_generate(base_url: str, model: str, prompt: str, timeout: int = 600) -> str:
    url = base_url.rstrip("/")
    if not url.endswith("/api/generate"):
        url = f"{url}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 4096},
    }
    r = requests.post(url, json=payload, timeout=timeout)
    r.raise_for_status()
    return (r.json().get("response") or "").strip()


def main() -> int:
    root = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(description="Extract structured PYQ questions from OCR text")
    p.add_argument(
        "--ocr",
        default=str(root / "samples" / "pages_sample.txt"),
        help="OCR text file (combined pages)",
    )
    p.add_argument(
        "--base-url",
        default="http://127.0.0.1:11440",
        help="Ollama endpoint for the text model",
    )
    p.add_argument("--model", default="qwen3:8b")
    p.add_argument(
        "--out",
        default=str(root / "output" / "questions.json"),
    )
    p.add_argument("--timeout", type=int, default=600)
    args = p.parse_args()

    ocr_path = Path(args.ocr)
    if not ocr_path.is_file():
        print(f"OCR file not found: {ocr_path}")
        return 1

    raw = ocr_path.read_text(encoding="utf-8")
    cleaned = clean_text(raw)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    clean_path = out_path.with_suffix(".cleaned.txt")
    clean_path.write_text(cleaned, encoding="utf-8")

    user = (
        f"{EXTRACT_PROMPT}\n\n"
        f"--- OCR TEXT START ---\n{cleaned}\n--- OCR TEXT END ---\n\n"
        "JSON array:"
    )
    print(f"OCR chars raw={len(raw)} cleaned={len(cleaned)}")
    print(f"Model={args.model} @ {args.base_url}")
    t0 = time.time()
    response = ollama_generate(args.base_url, args.model, user, timeout=args.timeout)
    elapsed = time.time() - t0

    raw_out = out_path.with_suffix(".raw.txt")
    raw_out.write_text(response, encoding="utf-8")
    questions = parse_json_array(response)
    out_path.write_text(
        json.dumps(questions, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Done in {elapsed:.1f}s → {len(questions)} questions")
    print(f"Wrote {out_path}")
    for i, q in enumerate(questions, 1):
        qt = (q.get("question_text") or "")[:100].replace("\n", " ")
        print(f"  {i}. [{q.get('question_type')}|{q.get('marks')}] {qt}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}")
        raise
