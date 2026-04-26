from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class Party(BaseModel):
    name: str
    country: Optional[str] = None
    tax_id: Optional[str] = None


class LineItem(BaseModel):
    description: str
    quantity: float = Field(gt=0)
    unit_price: float = Field(ge=0)
    total: float = Field(ge=0)

    @model_validator(mode="after")
    def total_matches(self):
        expected = round(self.quantity * self.unit_price, 2)
        if abs(expected - self.total) > 0.05:
            raise ValueError(
                f"line item total {self.total} does not match quantity*unit_price {expected}"
            )
        return self


class InvoiceData(BaseModel):
    invoice_number: str
    issue_date: date
    vendor: Party
    buyer: Party
    line_items: list[LineItem] = Field(min_length=1)
    subtotal: float = Field(ge=0)
    tax: float = Field(ge=0)
    total: float = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def totals_balance(self):
        expected = round(self.subtotal + self.tax, 2)
        if abs(expected - self.total) > 0.05:
            raise ValueError(
                f"invoice total {self.total} does not match subtotal+tax {expected}"
            )
        items_sum = round(sum(li.total for li in self.line_items), 2)
        if abs(items_sum - self.subtotal) > 0.05:
            raise ValueError(
                f"line items sum {items_sum} does not match subtotal {self.subtotal}"
            )
        return self


class AuditEnvelope(BaseModel):
    input_sha256: str
    model: str
    attempts: int
    latency_ms: int
    input_tokens: int
    output_tokens: int


class ExtractionResult(BaseModel):
    data: InvoiceData
    audit: AuditEnvelope
