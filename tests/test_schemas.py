import pytest
from pydantic import ValidationError

from extractor.schemas import InvoiceData


VALID_PAYLOAD = {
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
}


def test_valid_invoice_parses():
    invoice = InvoiceData.model_validate(VALID_PAYLOAD)
    assert invoice.invoice_number == "INV-2024-0001"
    assert len(invoice.line_items) == 2


def test_line_item_total_must_match_qty_times_price():
    bad = {**VALID_PAYLOAD}
    bad["line_items"] = [
        {"description": "Widget A", "quantity": 10, "unit_price": 250.0, "total": 999.0}
    ]
    bad["subtotal"] = 999.0
    bad["total"] = 999.0 + bad["tax"]
    with pytest.raises(ValidationError, match="line item total"):
        InvoiceData.model_validate(bad)


def test_invoice_total_must_match_subtotal_plus_tax():
    bad = {**VALID_PAYLOAD, "total": 9999.0}
    with pytest.raises(ValidationError, match="invoice total"):
        InvoiceData.model_validate(bad)


def test_subtotal_must_match_line_items_sum():
    bad = {**VALID_PAYLOAD, "subtotal": 100.0, "total": 100.0 + VALID_PAYLOAD["tax"]}
    with pytest.raises(ValidationError, match=r"line items sum|subtotal"):
        InvoiceData.model_validate(bad)


def test_currency_must_be_3_letter_code():
    bad = {**VALID_PAYLOAD, "currency": "RUPEE"}
    with pytest.raises(ValidationError):
        InvoiceData.model_validate(bad)


def test_at_least_one_line_item():
    bad = {**VALID_PAYLOAD, "line_items": [], "subtotal": 0.0, "total": VALID_PAYLOAD["tax"]}
    with pytest.raises(ValidationError):
        InvoiceData.model_validate(bad)
