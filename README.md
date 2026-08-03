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
2. Access to **Ollama** with these models (local install **or** a shared server):

| Role | Model | Size (approx) |
|------|--------|---------------|
| Vision OCR | `frob/unlimited-ocr:q8_0` | ~4 GB |
| Text extract | `qwen3:8b` (or similar) | varies |

You can either **download models on your machine** (Option A) or **point the scripts at a team Ollama server** (Option B).

---

## Option A — Download Unlimited-OCR on your machine

### 1) Install Ollama

- Download: https://ollama.com/download  
- Or Linux:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Start the server:

```bash
ollama serve
# default API: http://127.0.0.1:11434
```

### 2) Pull Unlimited-OCR + text model

Model page: https://ollama.com/frob/unlimited-ocr  

```bash
ollama pull frob/unlimited-ocr:q8_0   # recommended (~4 GB)
ollama pull qwen3:8b
```

Optional larger OCR tag:

```bash
ollama pull frob/unlimited-ocr:f16
```

Verify:

```bash
ollama list | grep -E 'unlimited-ocr|qwen3'
curl -s http://127.0.0.1:11434/api/tags | head
```

### 3) Run against localhost

```bash
python ocr_pdf.py paper.pdf --out-dir output --pages 1-3 \
  --base-url http://127.0.0.1:11434 \
  --model frob/unlimited-ocr:q8_0

python extract_questions.py \
  --ocr output/pages_1-3.txt \
  --base-url http://127.0.0.1:11434 \
  --model qwen3:8b \
  --out output/questions.json
```

---

## Option B — Use a shared Ollama server (no local GPU)

If Unlimited-OCR and the text model are already on a team GPU box, **you do not need to pull models locally**. Only Python + this repo + network access to the server.

### 1) Confirm the server has the models

Ask the host admin, or from your machine:

```bash
curl -s http://SERVER_IP:11434/api/tags | head
```

The server should already have run:

```bash
# on the Ollama host (admin once)
ollama pull frob/unlimited-ocr:q8_0
ollama pull qwen3:8b
OLLAMA_HOST=0.0.0.0:11434 ollama serve
```

### 2) Point scripts at the server

```bash
python ocr_pdf.py paper.pdf --out-dir output --pages 1-3 \
  --base-url http://SERVER_IP:11434 \
  --model frob/unlimited-ocr:q8_0

python extract_questions.py \
  --ocr output/pages_1-3.txt \
  --base-url http://SERVER_IP:11434 \
  --model qwen3:8b \
  --out output/questions.json
```

Replace `SERVER_IP` with your lab host (e.g. `10.129.6.47`). You must be on VPN/LAN so that port is reachable.

---

## Official Unlimited-OCR sources (optional)

These are alternatives (vLLM / SGLang / HF). **This repo uses the Ollama path above.**

- Ollama model: https://ollama.com/frob/unlimited-ocr  
- GitHub (Baidu): https://github.com/baidu/Unlimited-OCR  
- Hugging Face: https://huggingface.co/baidu/Unlimited-OCR  
- ModelScope: https://modelscope.cn/models/PaddlePaddle/Unlimited-OCR  

## Python setup

```bash
cd pyq_extract
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage (summary)

### 1) OCR a PYQ PDF

```bash
python ocr_pdf.py /path/to/paper.pdf --out-dir output --pages 1-3
```

Writes `output/pages_1-3.txt`, per-page `.txt`, and `ocr_meta.json`.

Options:
- `--base-url http://127.0.0.1:11434` (or remote server)
- `--model frob/unlimited-ocr:q8_0`
- `--save-png` (keep rendered page images)
- `--pages 1-3` or `1,2,5` (default: all pages)

### 2) Extract questions for analysis

```bash
python extract_questions.py \
  --ocr output/pages_1-3.txt \
  --base-url http://127.0.0.1:11434 \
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
- Same `--base-url` works for local Ollama or a shared server.
