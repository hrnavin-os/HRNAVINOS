"""Invoice Approvals: the Operation Coordinator's list of student payments.

A student can download the invoice for a payment once two people have approved
it: Finance, on Income Approvals, and an Operation Coordinator, here. The
approval itself is StudentPaymentService.coordinator_approve, the one the
Student Portal uses too; what this adds is every student's payments in one
list, since an Operation Coordinator has no Student Portal to find them in.
"""
import re
import uuid
from datetime import date

from app.exceptions.base import ForbiddenError, NotFoundError
from app.models.induction_entry import lead_batch_label
from app.models.lead import Lead
from app.models.student import Student
from app.repositories.induction_entry_repository import InductionEntryRepository
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.invoice_approval_schema import InvoiceApprovalList, InvoiceApprovalRow
from app.services.payment_ledger import RECEIVED_KINDS, to_ledger
from app.services.student_payment_service import StudentPaymentService, pick_lead


def _matches(row: InvoiceApprovalRow, needle: str) -> bool:
    """Name, Student ID, course or transaction ID by text; the phone by its
    digits, so "98765 43210" finds "+919876543210"."""
    text = (row.student_name, row.student_code, row.course, row.transaction_id)
    if any(needle in value.lower() for value in text if value):
        return True
    digits = re.sub(r"\D", "", needle)
    return bool(digits) and re.fullmatch(r"[\d\s+()-]+", needle) is not None and digits in re.sub(
        r"\D", "", row.phone or ""
    )


class InvoiceApprovalService:
    def __init__(self) -> None:
        self.payments = StudentPaymentService()
        self.induction_entries = InductionEntryRepository()

    async def _rows(self) -> list[InvoiceApprovalRow]:
        """Every payment received from a student that Finance hasn't rejected.
        A rejected one is out until it is corrected: it can't be approved."""
        students = await Student.find(
            {"is_deleted": False, "$or": [{"lead_id": {"$ne": None}}, {"purchase_lead_id": {"$ne": None}}]}
        ).to_list()
        ids = {i for s in students for i in (s.lead_id, s.purchase_lead_id) if i is not None}
        leads = {
            lead.id: lead for lead in await Lead.find({"_id": {"$in": list(ids)}, "is_deleted": False}).to_list()
        }
        batches = await self.induction_entries.batch_numbers(
            [lead.induction_entry_id for lead in leads.values() if lead.induction_entry_id]
        )

        rows = []
        for student in students:
            lead = pick_lead(student, leads)
            if lead is None:
                continue
            for index, entry in enumerate(to_ledger(lead.installments)):
                if entry.kind not in RECEIVED_KINDS or entry.collected() <= 0 or entry.finance_rejected_at:
                    continue
                rows.append(
                    InvoiceApprovalRow(
                        student_id=student.id,
                        index=index,
                        student_name=student.full_name,
                        student_code=student.student_code,
                        phone=student.phone,
                        course=lead.course_interest,
                        section=lead.section,
                        batch=lead_batch_label(batches.get(lead.induction_entry_id), lead.batch_number),
                        foundation_group=lead.foundation_group,
                        label=entry.label,
                        amount=entry.collected(),
                        gst_amount=entry.gst_amount,
                        paid_at=entry.paid_at,
                        mode=entry.mode,
                        transaction_id=entry.transaction_id,
                        qr_code=entry.qr_code,
                        proof_urls=entry.all_proofs(),
                        finance_status="approved" if entry.finance_approved_at else "awaiting",
                        finance_approved_by_name=entry.finance_approved_by_name,
                        coordinator_approved_at=entry.coordinator_approved_at,
                        coordinator_approved_by_name=entry.coordinator_approved_by_name,
                        invoice_available=entry.invoice_ready(),
                    )
                )
        return rows

    async def list(
        self,
        params: PaginationParams,
        *,
        approved: bool,
        section: str | None = None,
        batch: str | None = None,
        foundation_group: int | None = None,
        finance_status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> InvoiceApprovalList:
        needle = (params.search or "").strip().lower()
        rows = [
            row
            for row in await self._rows()
            if (not section or row.section == section)
            and (not batch or (row.batch or "").lower() == batch.strip().lower())
            and (not foundation_group or row.foundation_group == foundation_group)
            and (not finance_status or row.finance_status == finance_status)
            and (not date_from or (row.paid_at is not None and row.paid_at >= date_from))
            and (not date_to or (row.paid_at is not None and row.paid_at <= date_to))
            and (not needle or _matches(row, needle))
        ]
        done = [row for row in rows if row.coordinator_approved_at is not None]
        waiting = [row for row in rows if row.coordinator_approved_at is None]
        # Newest first: by approval on the approved tab, by payment on the
        # other, where the ones with no date recorded go last.
        done.sort(key=lambda row: row.coordinator_approved_at, reverse=True)
        waiting.sort(key=lambda row: row.paid_at or date.min, reverse=True)

        shown = done if approved else waiting
        start = (params.page - 1) * params.page_size
        items = shown[start : start + params.page_size]
        page = PaginatedResponse[InvoiceApprovalRow].build(items, len(shown), params.page, params.page_size)
        return InvoiceApprovalList(**dict(page), awaiting_total=len(waiting), approved_total=len(done))

    async def approve(
        self, student_id: uuid.UUID, index: int, *, scope: str | None, actor_id: uuid.UUID, actor_name: str | None
    ) -> None:
        student = await Student.get(student_id)
        if student is None or student.is_deleted:
            raise NotFoundError("Student not found.")
        if scope is not None:
            lead = await self.payments.lead_of(student)
            if lead is None or lead.section != scope:
                raise ForbiddenError("This student belongs to a different section.")
        await self.payments.coordinator_approve(student, index, actor_id=actor_id, actor_name=actor_name)
