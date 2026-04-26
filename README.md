# claude-pdf-extractor

A small, production-shaped Claude-powered PDF extractor. Reads invoices (or any structured PDF), validates them through a Pydantic schema, and emits clean JSON. Built around the boring layers — retries, schema enforcement, audit metadata — that turn an LLM call into something you can ship.

This is a minimal, anonymized version of an extractor I built into a production result-generation engine at an EdTech employer (60K+ exam candidates, thousands of PDFs per cycle). The original handles district-segmented exam result sheets; this one extracts invoice data, but the pattern is identical.

## What it does

Given an invoice PDF (or any structured document), the extractor:

1. **Parses text** with [pdfplumber](https://github.com/jsvine/pdfplumber) — keeps layout when it matters
2. **Prompts Claude** (Sonnet by default) with a strict JSON-output instruction and a Pydantic schema in the prompt
3. **Validates** the response against the same Pydantic schema — invalid output triggers a retry, not a silent failure
4. **Retries** up to 3 times with exponential backoff on parse / validation errors
5. **Emits** the validated JSON plus an audit envelope: input file hash, model name, attempts, latency, total tokens

Run it on `examples/sample-invoice.txt` and you get back something like:

```json
{
  "data": {
    "invoice_number": "INV-2024-0042",
    "issue_date": "2024-08-12",
    "vendor": {"name": "Acme Widgets Ltd", "country": "IN"},
    "buyer": {"name": "Beta Industries Pvt Ltd"},
    "line_items": [
      {"description": "Widget Type A", "quantity": 10, "unit_price": 250.0, "total": 2500.0},
      {"description": "Widget Type B", "quantity": 4, "unit_price": 800.0, "total": 3200.0}
    ],
    "subtotal": 5700.0,
    "tax": 1026.0,
    "total": 6726.0,
    "currency": "INR"
  },
  "audit": {
    "input_sha256": "9f86d081...",
    "model": "claude-sonnet-4-6",
    "attempts": 1,
    "latency_ms": 2143,
    "input_tokens": 612,
    "output_tokens": 188
  }
}
```

## The five things that make this production-shaped

1. **The schema is the contract.** Every Claude response is validated against `InvoiceData` — a Pydantic model with field types, required/optional flags, and a few invariants (e.g. `total == subtotal + tax`). Invalid output never reaches the caller.
2. **Idempotency.** The audit envelope includes `input_sha256` of the source file, so re-running the same input is detectable and re-runnable.
3. **Bounded failure.** 3 retries, then a clean `ExtractionFailed` exception with the last validation error preserved. No "AI sometimes lies, sorry" silent fallback.
4. **No prompt drift.** The prompt is a versioned constant in `src/extractor/extract.py` — any future change is a code review, not a config tweak.
5. **Observable.** Every extraction returns latency and token counts. Plug into your logging stack.

## Quickstart

```bash
# 1. Clone + install
git clone https://github.com/suryaprakash-sp/claude-pdf-extractor
cd claude-pdf-extractor
pip install -e ".[dev]"

# 2. Set your Claude API key
cp .env.example .env
# edit .env and paste your ANTHROPIC_API_KEY

# 3. Run the CLI on the sample
extractor examples/sample-invoice.txt

# 4. Or use it as a library
python -c "from extractor import extract_invoice; print(extract_invoice('examples/sample-invoice.txt'))"
```

## CLI

```
$ extractor --help
Usage: extractor [OPTIONS] PATH

  Extract structured invoice data from a PDF or text file.

Options:
  --model TEXT       Anthropic model name [default: claude-sonnet-4-6]
  --max-retries INT  Retry budget for invalid LLM output [default: 3]
  --output PATH      Write JSON to file instead of stdout
```

## Architecture

```
PDF / TXT  ──▶  parse (pdfplumber)  ──▶  Claude API (with schema-in-prompt)
                                                │
                                                ▼
                                       Pydantic validation
                                       │            │
                                       ▼            ▼
                                   valid → JSON   invalid → retry (up to 3) → error
```

Total LOC: ~250 across 4 files. Most of the weight is in the Pydantic schema (`schemas.py`) and the prompt (`extract.py`). The pipeline glue (`main.py`) is ~50 lines.

## Tests

```bash
pytest -v
```

Tests stub the Claude API client so they run offline. See `tests/test_extract.py` for the fixture.

## What this isn't

- Not a SaaS. Not a hosted service. It's a library + CLI you wire into your own infra.
- Not a "framework." No agents, no tools, no chains. Just a function that takes a PDF and returns validated JSON.
- Not the full IACE pipeline. The original has district segmentation, batch orchestration, FastAPI + Supabase storage, WhatsApp delivery via WATI. Reach out if you want to hire me to build that for your team.

## Hire me

I freelance — Python, Claude API, FastAPI, ETL pipelines, RAG agents — with a focus on EdTech and SMB ops.

- **Free 30-min ops audit:** [calendly.com/suryaprakash-sp987/30min](https://calendly.com/suryaprakash-sp987/30min)
- **Portfolio:** [suryaprakash-sp.github.io/portfolio](https://suryaprakash-sp.github.io/portfolio/)
- **Lead-magnet (10 production case studies):** [suryaprakash-sp.github.io/portfolio/lead-magnet.pdf](https://suryaprakash-sp.github.io/portfolio/lead-magnet.pdf)

## License

MIT — see [LICENSE](LICENSE).
