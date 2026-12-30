"""Pydantic argument models for the five agent tools. The LLM only ever produces
{tool, args}; every arg set is validated here before any database code runs."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SaleLine(Strict):
    name: str = Field(min_length=1)
    qty: int = Field(default=1, ge=1, le=10_000)
    unit_price: Optional[int] = Field(default=None, ge=1, le=10_000_000)  # None => auto lookup


class RecordSaleArgs(Strict):
    kind: Literal["cash", "credit"]
    customer_name: Optional[str] = None
    customer_id: Optional[str] = None  # shop-local code such as "C003"; wins over the spoken name
    dry_run: bool = False              # True: price everything and return the preview, save nothing
    items: list[SaleLine] = Field(min_length=1, max_length=50)
    paid: Optional[int] = Field(default=None, ge=0, le=100_000_000)  # None => full for cash, 0 for credit
    allow_over_limit: bool = False
    confirmed: bool = False  # must be true to commit a sale above HIGH_VALUE_LIMIT


class UpdateInventoryArgs(Strict):
    name: str = Field(min_length=1)
    add_stock: int = Field(default=0, ge=0, le=1_000_000)
    set_stock: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    unit_cost: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    sale_price: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    expiry: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}(-\d{2})?$")
    aliases: Optional[str] = None


class ManageCreditArgs(Strict):
    """No CNIC field on purpose: customers are identified by a shop-local ID (C001...).
    The phone number is given once at add_customer and changes only through update_phone."""
    action: Literal["add_customer", "payment", "set_limit", "balance", "update_phone"]
    customer_name: Optional[str] = None
    customer_id: Optional[str] = None
    amount: Optional[int] = Field(default=None, ge=1, le=10_000_000)
    phone: Optional[str] = None
    area: Optional[str] = None
    credit_limit: Optional[int] = Field(default=None, ge=0, le=100_000_000)

    @model_validator(mode="after")
    def who(self):
        if self.action == "add_customer":
            if not self.customer_name:
                raise ValueError("naye customer ka naam zaroori hai")
        elif not (self.customer_name or self.customer_id):
            raise ValueError("customer ka naam ya ID zaroori hai")
        return self

    @field_validator("phone")
    @classmethod
    def phone_digits(cls, v):
        if v is None:
            return v
        digits = "".join(c for c in v if c.isdigit())
        if len(digits) < 10 or len(digits) > 13:
            raise ValueError("phone number looks invalid")
        return digits


class LogExpenseArgs(Strict):
    category: Literal["rent", "electricity", "wages", "tea", "transport", "other"]
    amount: int = Field(ge=1, le=10_000_000)
    note: str = Field(default="", max_length=300)
    monthly: bool = False        # a monthly bill (rent, electricity ...): kept out of "today's expenses"


class GenerateStatementArgs(Strict):
    customer_name: Optional[str] = None
    customer_id: Optional[str] = None
    days: int = Field(default=7, ge=1, le=90)
    lang: Literal["ur", "en"] = "ur"


TOOL_ARGS = {
    "record_sale": RecordSaleArgs,
    "update_inventory": UpdateInventoryArgs,
    "manage_credit": ManageCreditArgs,
    "log_expense": LogExpenseArgs,
    "generate_statement": GenerateStatementArgs,
}
