import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from extractor.extract import ExtractionFailed, extract_invoice


VALID_LLM_OUTPUT = json.dumps({
    "invoice_number": "INV-2024-0001",
    "issue_date": "2024-08-12",
    "vendor": {"name": "Acme Widgets Ltd", "country": "IN"},
    "buyer": {"name": "Beta Industries Pvt Ltd"},
    "line_items": [
        {"description": "Widget A", "quantity": 10, "unit_price": 250.0, "total": 2500.0},
        {"description": "Widget B", "quantity": 4, "unit_price": 800.0, "total": 3200.0},
    ],
    "subtotal": 5700.0,
    "tax": 1026.0,
    "total": 6726.0,
    "currency": "INR",
})


def _stub_client(*responses: str) -> MagicMock:
    """Return a MagicMock that yields the given response strings in order."""
    client = MagicMock()
    messages = []
    for r in responses:
        m = MagicMock()
        m.content = [MagicMock(text=r)]
        m.usage.input_tokens = 100
        m.usage.output_tokens = 50
        messages.append(m)
    client.messages.create.side_effect = messages
    return client


def test_happy_path(tmp_path: Path):
    src = tmp_path / "invoice.txt"
    src.write_text("doesn't matter — Claude gets stubbed", encoding="utf-8")
    client = _stub_client(VALID_LLM_OUTPUT)

    result = extract_invoice(src, client=client)

    assert result.data.invoice_number == "INV-2024-0001"
    assert result.audit.attempts == 1
    assert result.audit.input_tokens == 100
    assert result.audit.output_tokens == 50
    assert len(result.audit.input_sha256) == 64


def test_retries_on_invalid_then_succeeds(tmp_path: Path):
    src = tmp_path / "invoice.txt"
    src.write_text("source", encoding="utf-8")
    client = _stub_client("not even json", VALID_LLM_OUTPUT)

    result = extract_invoice(src, client=client)
    assert result.audit.attempts == 2
    # tokens are CUMULATIVE across retries
    assert result.audit.input_tokens == 200
    assert result.audit.output_tokens == 100


def test_gives_up_after_max_retries(tmp_path: Path):
    src = tmp_path / "invoice.txt"
    src.write_text("source", encoding="utf-8")
    client = _stub_client("garbage", "still garbage", "more garbage", "final garbage")

    with pytest.raises(ExtractionFailed):
        extract_invoice(src, client=client, max_retries=3)


def test_validation_error_triggers_retry_with_feedback(tmp_path: Path):
    src = tmp_path / "invoice.txt"
    src.write_text("source", encoding="utf-8")

    bad_total = json.dumps({
        "invoice_number": "INV-1",
        "issue_date": "2024-08-12",
        "vendor": {"name": "Acme"},
        "buyer": {"name": "Beta"},
        "line_items": [{"description": "x", "quantity": 1, "unit_price": 100.0, "total": 100.0}],
        "subtotal": 100.0,
        "tax": 18.0,
        "total": 999.0,  # WRONG
        "currency": "INR",
    })
    client = _stub_client(bad_total, VALID_LLM_OUTPUT)

    result = extract_invoice(src, client=client)
    assert result.audit.attempts == 2

    # Verify the second prompt included the feedback
    second_call_kwargs = client.messages.create.call_args_list[1]
    second_prompt = second_call_kwargs.kwargs["messages"][0]["content"]
    assert "previous attempt was rejected" in second_prompt
