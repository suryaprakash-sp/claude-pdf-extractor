import hashlib
import json
import os
import time
from pathlib import Path

import pdfplumber
from anthropic import Anthropic
from pydantic import ValidationError

from extractor.schemas import AuditEnvelope, ExtractionResult, InvoiceData

DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_MAX_RETRIES = 3

PROMPT = """You are extracting structured invoice data from raw text.

Return a single JSON object that conforms to this Pydantic schema (Python):

class InvoiceData(BaseModel):
    invoice_number: str
    issue_date: date  # ISO 8601 YYYY-MM-DD
    vendor: Party  # {{name, country?, tax_id?}}
    buyer: Party
    line_items: list[LineItem]  # at least 1; each {{description, quantity, unit_price, total}}
    subtotal: float
    tax: float
    total: float
    currency: str  # ISO 4217 3-letter code

Constraints (enforced by validation; if you violate them, the response is rejected):
- Every line_item.total MUST equal quantity * unit_price (within 0.05).
- subtotal MUST equal sum of line_item totals.
- total MUST equal subtotal + tax.
- All numeric fields are positive.

Return ONLY the JSON object — no prose, no markdown fences. If a field is genuinely
absent from the source, omit it (do not invent placeholders like "N/A"; the schema
enforces required fields and the call will be retried with your error message).

Source text:
---
{text}
---
"""


class ExtractionFailed(Exception):
    """Raised when all retry attempts produce invalid output."""


def _read_source(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        with pdfplumber.open(path) as pdf:
            return "\n\n".join((page.extract_text() or "") for page in pdf.pages)
    return path.read_text(encoding="utf-8")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def extract_invoice(
    path: str | Path,
    model: str = DEFAULT_MODEL,
    max_retries: int = DEFAULT_MAX_RETRIES,
    client: Anthropic | None = None,
) -> ExtractionResult:
    """Extract validated invoice data from a PDF or text file.

    Raises ExtractionFailed if validation fails after `max_retries + 1` attempts.
    """
    path = Path(path)
    text = _read_source(path)
    file_sha = _sha256(path)
    client = client or Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    last_error: Exception | None = None
    feedback = ""
    started = time.monotonic()
    total_input_tokens = 0
    total_output_tokens = 0

    for attempt in range(1, max_retries + 2):
        prompt = PROMPT.format(text=text)
        if feedback:
            prompt += f"\n\nYour previous attempt was rejected with:\n{feedback}\n\nReturn the corrected JSON now."

        response = client.messages.create(
            model=model,
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        )
        total_input_tokens += response.usage.input_tokens
        total_output_tokens += response.usage.output_tokens
        raw = response.content[0].text.strip()

        try:
            payload = json.loads(raw)
            data = InvoiceData.model_validate(payload)
        except (json.JSONDecodeError, ValidationError) as e:
            last_error = e
            feedback = str(e)[:800]
            continue

        latency_ms = int((time.monotonic() - started) * 1000)
        return ExtractionResult(
            data=data,
            audit=AuditEnvelope(
                input_sha256=file_sha,
                model=model,
                attempts=attempt,
                latency_ms=latency_ms,
                input_tokens=total_input_tokens,
                output_tokens=total_output_tokens,
            ),
        )

    raise ExtractionFailed(
        f"giving up after {max_retries + 1} attempts; last error: {last_error}"
    )
