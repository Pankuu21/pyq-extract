# PYQ Extract — OCR + structured question extraction

Local pipeline for **past-year question (PYQ) analysis**:

```
PYQ PDF  →  Unlimited-OCR  →  cleaned text  →  LLM extract  →  questions.json
```

## Layout

```
pyq_extract/
├── README.md
├── requirements.txt
├── ocr_pdf.py              # PDF pages → OCR text
├── clean_ocr.py            # strip bbox / footer noise
├── extract_questions.py    # OCR text → structured JSON
└── samples/
    ├── pages_sample.txt    # example OCR dump
    └── questions_sample.json
```

## Prerequisites

1. **Python 3.10+**
2. **[Ollama](https://ollama.com/download)** installed and running
3. Two models (see below)

| Role | Model | Size (approx) | Example endpoint |
|------|--------|---------------|------------------|
| Vision OCR | `frob/unlimited-ocr:q8_0` | ~4 GB | `http://127.0.0.1:11434` |
| Text extract | `qwen3:8b` (or similar) | varies | `http://127.0.0.1:11434` |

If both models run on the same Ollama instance (default `:11434`), use that URL for both scripts.

## Download Unlimited-OCR

This repo uses Unlimited-OCR through **Ollama** (easiest path for local PYQ OCR).

### 1) Install Ollama

- Download: https://ollama.com/download  
- Or Linux:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Start the server if it is not already running:

```bash
ollama serve
# default API: http://127.0.0.1:11434
```

### 2) Pull Unlimited-OCR

Model page: https://ollama.com/frob/unlimited-ocr  

Recommended quant for this pipeline (**~4 GB**):

```bash
ollama pull frob/unlimited-ocr:q8_0
```

Optional higher-precision tag (much larger):

```bash
ollama pull frob/unlimited-ocr:f16
```

Verify:

```bash
ollama list | grep unlimited-ocr
ollama run frob/unlimited-ocr:q8_0
# then attach an image in the Ollama CLI, or use ocr_pdf.py below
```

### 3) Pull the text model (for question extraction)

```bash
ollama pull qwen3:8b
```

### Official Unlimited-OCR sources (optional)

- GitHub (Baidu): https://github.com/baidu/Unlimited-OCR  
- Hugging Face: https://huggingface.co/baidu/Unlimited-OCR  
- ModelScope: https://modelscope.cn/models/PaddlePaddle/Unlimited-OCR  

Those are for vLLM / SGLang / custom stacks. **This project expects the Ollama model** `frob/unlimited-ocr:q8_0` via `--base-url` / `--model` on `ocr_pdf.py`.

## Setup

```bash
cd pyq_extract
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

### 1) OCR a PYQ PDF

```bash
python ocr_pdf.py /path/to/paper.pdf --out-dir output --pages 1-3
```

Writes `output/pages_1-3.txt`, per-page `.txt`, and `ocr_meta.json`.

Options:
- `--base-url http://127.0.0.1:11441`
- `--model frob/unlimited-ocr:q8_0`
- `--save-png` (keep rendered page images)
- `--pages 1-3` or `1,2,5` (default: all pages)

### 2) Extract questions for analysis

```bash
python extract_questions.py \
  --ocr output/pages_1-3.txt \
  --base-url http://127.0.0.1:11440 \
  --model qwen3:8b \
  --out output/questions.json
```

Also writes:
- `questions.cleaned.txt` — cleaned OCR fed to the LLM  
- `questions.raw.txt` — raw model response  

### 3) Clean OCR only (optional)

```bash
python clean_ocr.py output/page_01.txt
```

## Output schema (`questions.json`)

```json
[
  {
    "question_text": "…",
    "question_type": "LONG",
    "bloom": "analyze",
    "marks": 10,
    "topic": "1(a)",
    "options": [],
    "reference_answer": ""
  }
]
```

`question_type`: `MCQ` | `SHORT` | `LONG` | `FILL` | `TF` | `CASE` | `NUM`  
`bloom`: `remember` | `understand` | `apply` | `analyze` | `evaluate` | `create`

## Quick check without OCR

```bash
python extract_questions.py --ocr samples/pages_sample.txt --out output/questions.json
```

(Needs only the text LLM; sample OCR is already included.)

## Notes

- Keep language as in the paper; the prompt asks the model not to invent questions.
- Sub-parts `(a)/(b)/(c)` are expanded into separate items for analysis.
- For shared GPU hosts, pass the remote Ollama URL via `--base-url`.
