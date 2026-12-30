"""Response DTOs for Invoice Approvals - the Operation Coordinator's page."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.models.enums import InstallmentPaymentMode
from app.schemas.common import PaginatedResponse


class InvoiceApprovalRow(BaseModel):
    """One payment a student made, with both approvals its invoice waits on."""

    student_id: uuid.UUID
    # The payment's position in the ledger, as the approve call names it.
    index: int
    student_name: str
    student_code: str | None = None
    phone: str | None = None
    course: str | None = None
    section: str | None = None
    batch: str | None = None
    foundation_group: int | None = None
    label: str
    amount: Decimal
    gst_amount: Decimal | None = None
    paid_at: date | None = None
    mode: InstallmentPaymentMode | None = None
    transaction_id: str | None = None
    qr_code: str | None = None
    proof_urls: list[str] = []
    finance_status: Literal["approved", "awaiting"]
    finance_approved_by_name: str | None = None
    coordinator_approved_at: datetime | None = None
    coordinator_approved_by_name: str | None = None
    # Both have approved: the student can download it.
    invoice_available: bool


class InvoiceApprovalList(PaginatedResponse[InvoiceApprovalRow]):
    # Both tabs' counts under the same filters, whichever one is open.
    awaiting_total: int
    approved_total: int
