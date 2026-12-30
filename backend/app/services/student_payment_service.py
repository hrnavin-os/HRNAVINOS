"""A student's fee on their own link: what they owe, what they have paid, and
paying the next part of it with a screenshot.

There is no second payment module here. A student's fee is their lead's
payment ledger (app/services/payment_ledger.py), and a payment they submit is
recorded on it through LeadService.record_payment - the same call staff use -
so it reaches Finance's Income Approvals like any other, and Finance approves
or rejects it there with LeadService.approve_payment / reject_payment. What
this adds is the student's side of it, and telling Finance and the
coordinators it has arrived.
"""
import logging
import uuid
from datetime import date
from decimal import Decimal

from fastapi import UploadFile
from pymongo import ReturnDocument

from app.database.base import utcnow
from app.exceptions.base import BadRequestError, ForbiddenError, NotFoundError
from app.models.enums import (
    InstallmentPaymentMode,
    LeadStatus,
    NotificationCategory,
    NotificationType,
    PaymentEntryKind,
)
from app.models.lead import Lead, PaymentInstallment
from app.models.notification import Notification
from app.models.student import Student
from app.permissions.permission_codes import Permissions
from app.repositories.foundation_form_config_repository import FoundationFormConfigRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.program_repository import ProgramRepository
from app.repositories.settings_repository import SettingsRepository
from app.schemas.student_portal_schema import StudentPaymentEntry, StudentPaymentSummary
from app.services.class_attendance_service import local_today
from app.services.foundation_form_pricing import get_plan_details
from app.services.payment_invoice_pdf import InvoiceDetails, build_invoice_pdf
from app.services.lead_service import LeadService
from app.services.payment_ledger import (
    GST_RATE,
    RECEIVED_KINDS,
    balance_of,
    fee_of,
    gst_on,
    is_ledger,
    to_ledger,
)

logger = logging.getLogger(__name__)

PAYMENT_TYPE_LABELS = {"full": "Full Payment", "emi": "EMI Payment"}
MODE_LABELS = {
    InstallmentPaymentMode.CARD: "Card",
    InstallmentPaymentMode.UPI: "UPI",
    InstallmentPaymentMode.NETBANKING: "Net Banking",
}

# Where opening the notification takes each reader: Finance to Income
# Approvals, where they verify it; an Operation Coordinator to Invoice
# Approvals, where they give theirs.
FINANCE_LINK = "/payments"
COORDINATOR_LINK = "/invoice-approvals"

# Payment invoice numbers come from one counter, advanced with an atomic $inc,
# so two downloads at the same moment never share a number.
INVOICE_COUNTER_COLLECTION = "payment_invoice_counters"
INVOICE_COUNTER_ID = "payment_invoices"


def _status(entry: PaymentInstallment) -> str:
    if entry.finance_approved_at is not None:
        return "approved"
    if entry.finance_rejected_at is not None:
        return "rejected"
    return "awaiting"


def _rupees(amount: Decimal) -> str:
    return f"₹{Decimal(amount):,.2f}".removesuffix(".00")


def pick_lead(student: Student, leads: dict[uuid.UUID, Lead]) -> Lead | None:
    """Which of a student's leads holds their fee, out of `leads` by id - the
    rule StudentPaymentService.lead_of explains. Apart from it so a list of
    many students, read in one query, picks exactly the lead one student's
    page would."""
    own = [
        leads[lead_id]
        for lead_id in dict.fromkeys((student.lead_id, student.purchase_lead_id))
        if lead_id is not None and lead_id in leads
    ]
    return next((lead for lead in own if lead.status != LeadStatus.LOST), own[0] if own else None)


class StudentPaymentService:
    def __init__(self) -> None:
        self.leads = LeadService()
        self.programs = ProgramRepository()
        self.config = FoundationFormConfigRepository()
        self.notifications = NotificationRepository()

    @staticmethod
    async def lead_of(student: Student) -> Lead | None:
        """The lead holding this student's fee: the one they were enrolled
        from, or failing that the one they opened by buying a course from
        their login, before Finance's approval enrols them from it.

        The one not marked Lost comes first. A student whose enrolled lead was
        marked Lost keeps it as `lead_id` and may buy again from the portal:
        that new order is `purchase_lead_id`, and its payments must go to it
        and on to Finance - not onto the Lost lead, where Finance never looks.
        Only when every lead is Lost is the first one given, for its history."""
        ids = [i for i in (student.lead_id, student.purchase_lead_id) if i is not None]
        if not ids:
            return None
        found = await Lead.find({"_id": {"$in": ids}, "is_deleted": False}).to_list()
        return pick_lead(student, {lead.id: lead for lead in found})

    async def _plan(self, lead: Lead) -> tuple[str | None, str | None, list[Decimal]]:
        """(course name, plan label, the plan's installments as priced). The
        course is the program the lead chose; the plan as the program's
        pricing names it. Either can be gone - a retired program - and the
        page still shows what the ledger holds."""
        course = lead.course_interest
        if not lead.payment_plan or not lead.program_interest:
            return course, None, []
        program = await self.programs.get_by_value(lead.program_interest)
        if program is None:
            return course, None, []
        try:
            plan = get_plan_details(await self.config.get_or_create(), program.category, lead.payment_plan)
        except BadRequestError:
            return program.name, None, []
        return program.name, plan.label, [Decimal(amount) for amount in plan.amounts]

    async def summary(self, student: Student, lead: Lead | None = None) -> StudentPaymentSummary | None:
        lead = lead or await self.lead_of(student)
        if lead is None:
            return None
        ledger = to_ledger(lead.installments)
        indexed = [
            (index, entry)
            for index, entry in enumerate(ledger)
            if entry.kind in RECEIVED_KINDS and entry.collected() > 0
        ]
        received = [entry for _, entry in indexed]
        balance = balance_of(ledger)
        course, plan_label, plan_installments = await self._plan(lead)

        approved = sum((entry.collected() for entry in received if _status(entry) == "approved"), Decimal(0))
        awaiting = sum((entry.collected() for entry in received if _status(entry) == "awaiting"), Decimal(0))
        pending = Decimal(balance.amount or 0) if balance else Decimal(0)

        blocked = None
        if not lead.payment_plan:
            blocked = "Your payment plan hasn't been set up yet. Please contact the institute."
        elif pending <= 0:
            blocked = "Your fee is fully paid. Thank you!"
        elif awaiting > 0:
            blocked = "Your last payment is being verified by Finance. You can pay again once it is checked."

        return StudentPaymentSummary(
            course_name=course,
            payment_plan=lead.payment_plan,
            plan_label=plan_label,
            plan_installments=plan_installments,
            fee=fee_of(ledger),
            approved_amount=approved,
            awaiting_amount=awaiting,
            pending_amount=pending,
            balance_due_at=balance.scheduled_at if balance else None,
            gst_rate=GST_RATE,
            entries=[
                StudentPaymentEntry(
                    index=index,
                    label=entry.label,
                    amount=entry.collected(),
                    gst_amount=entry.gst_amount,
                    mode=entry.mode,
                    transaction_id=entry.transaction_id,
                    paid_at=entry.paid_at,
                    status=_status(entry),
                    decided_at=entry.finance_approved_at or entry.finance_rejected_at,
                    rejected_reason=entry.finance_rejected_reason,
                    submitted_by_student=entry.submitted_by_student,
                    payment_type=entry.payment_type if entry.payment_type in PAYMENT_TYPE_LABELS else None,
                    proof_urls=entry.all_proofs(),
                    coordinator_approved_at=entry.coordinator_approved_at,
                    coordinator_approved_by_name=entry.coordinator_approved_by_name,
                    invoice_available=entry.invoice_ready(),
                    invoice_number=entry.invoice_number,
                )
                for index, entry in indexed
            ],
            can_submit=blocked is None,
            blocked_reason=blocked,
        )

    async def submit(
        self,
        student: Student,
        *,
        payment_type: str,
        amount: Decimal | None,
        mode: InstallmentPaymentMode,
        transaction_id: str | None,
        balance_due_at: date | None,
        file: UploadFile | None,
        submitted_from: str = "their portal link",
        qr_code: str | None = None,
    ) -> Lead:
        """Records the payment the student says they have made, with its
        screenshot, as waiting on Finance - and tells Finance and the
        coordinators."""
        if payment_type not in PAYMENT_TYPE_LABELS:
            raise BadRequestError("Choose Full Payment or EMI Payment.")
        if file is None or not file.filename:
            raise BadRequestError("Upload the screenshot of your payment.")
        lead = await self.lead_of(student)
        if lead is None:
            raise BadRequestError("Your payments are handled by the institute directly. Please contact them.")
        summary = await self.summary(student, lead)
        if not summary.can_submit:
            raise BadRequestError(summary.blocked_reason)

        pending = summary.pending_amount
        if payment_type == "full":
            # The whole balance, whatever was typed: "full" means exactly that.
            amount = pending
        elif amount is None or amount <= 0:
            raise BadRequestError("Enter the amount you paid.")
        elif amount > pending:
            raise BadRequestError(f"{_rupees(amount)} is more than the {_rupees(pending)} still due.")
        if balance_due_at is not None and balance_due_at < local_today():
            raise BadRequestError("The date for the rest of the fee can't be in the past.")

        lead = await self.leads.record_payment(
            lead.id,
            index=None,
            kind=PaymentEntryKind.PAYMENT,
            received_amount=amount,
            mode=mode,
            qr_code=qr_code,
            transaction_id=transaction_id,
            remarks=f"Submitted by the student from {submitted_from} ({PAYMENT_TYPE_LABELS[payment_type]}).",
            files=[file],
            balance_due_at=balance_due_at,
            submitted_by_student=True,
            payment_type=payment_type,
            actor_id=None,
        )
        entry = next(
            (e for e in reversed(lead.installments) if e.kind == PaymentEntryKind.PAYMENT and e.submitted_by_student),
            None,
        )
        await self._notify(student, lead, entry, payment_type=payment_type, course=summary.course_name)
        return lead

    async def _notify(
        self,
        student: Student,
        lead: Lead,
        entry: PaymentInstallment | None,
        *,
        payment_type: str,
        course: str | None,
    ) -> None:
        """One notification each to Finance and to the coordinators: who paid,
        their Student ID, the course, the kind of payment, how much, when, and
        that it is waiting to be verified. The screenshot itself is opened from
        the payment, on Income Approvals."""
        if entry is None:
            logger.error("Student %s submitted a payment but it isn't on lead %s.", student.id, lead.id)
            return
        amount = entry.collected()
        gst = entry.gst_amount if entry.gst_amount is not None else gst_on(amount, entry.gst_rate or GST_RATE)
        who = student.full_name + (f" ({student.student_code})" if student.student_code else "")
        message = (
            f"{who} submitted a {PAYMENT_TYPE_LABELS[payment_type]} of {_rupees(amount)} "
            f"(+{_rupees(gst)} GST) for {course or 'their course'} on "
            f"{(entry.paid_at or local_today()).strftime('%d %b %Y')}, with a payment screenshot. "
            "Status: awaiting verification."
        )

        finance = await self.leads.users_with_permission(Permissions.PAYMENTS_VERIFY)
        coordinators = await self.leads.users_with_permission(Permissions.INVOICE_APPROVALS_APPROVE)
        # Finance first, so somebody who is both is sent where they can verify it.
        recipients: dict = {}
        for user in coordinators:
            recipients[user.id] = COORDINATOR_LINK
        for user in finance:
            recipients[user.id] = FINANCE_LINK
        for user_id, link in recipients.items():
            await self.notifications.create(
                Notification(
                    user_id=user_id,
                    title="Payment submitted for verification",
                    message=message,
                    type=NotificationType.INFO,
                    link=link,
                    lead_id=lead.id,
                    category=NotificationCategory.PAYMENT_SUBMITTED,
                )
            )


    # ---------- Coordinator approval and the invoice ----------

    def _received_entry(self, ledger: list[PaymentInstallment], index: int) -> PaymentInstallment:
        if index < 0 or index >= len(ledger):
            raise NotFoundError("Payment not found.")
        entry = ledger[index]
        if entry.kind not in RECEIVED_KINDS or entry.collected() <= 0:
            raise NotFoundError("Payment not found.")
        return entry

    async def _lead_or_404(self, student: Student) -> Lead:
        lead = await self.lead_of(student)
        if lead is None:
            raise NotFoundError("This student has no payments on record.")
        return lead

    async def coordinator_approve(
        self, student: Student, index: int, *, actor_id, actor_name: str | None
    ) -> None:
        """An Operation Coordinator's approval of one payment. With Finance's,
        it is what lets the student download the invoice for it."""
        lead = await self._lead_or_404(student)
        ledger = to_ledger(lead.installments)
        entry = self._received_entry(ledger, index)
        if entry.finance_rejected_at is not None:
            raise BadRequestError("Finance rejected this payment; it can't be approved until it is corrected.")
        if entry.coordinator_approved_at is not None:
            raise BadRequestError("This payment is already approved by the Operation Coordinator.")
        entry.coordinator_approve(at=utcnow(), by=actor_id, by_name=actor_name)
        lead.installments = ledger
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        await self.leads.audit.record(
            user_id=actor_id,
            action="COORDINATOR_APPROVE_PAYMENT",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"label": entry.label, "amount": str(entry.collected())},
        )

    async def _next_invoice_number(self, prefix: str) -> str:
        counters = Lead.get_motor_collection().database[INVOICE_COUNTER_COLLECTION]
        row = await counters.find_one_and_update(
            {"_id": INVOICE_COUNTER_ID},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return f"{prefix or 'INV'}-P{int(row['seq']):06d}"

    async def invoice_pdf(self, student: Student, index: int) -> tuple[str, bytes]:
        """(filename, PDF) of the invoice for one payment - only once both
        Finance and a coordinator have approved it."""
        lead = await self._lead_or_404(student)
        ledger = to_ledger(lead.installments)
        entry = self._received_entry(ledger, index)
        if not entry.invoice_ready():
            raise ForbiddenError("The invoice is available once Finance and the Operation Coordinator have approved this payment.")

        app_settings = await SettingsRepository().get_or_create()
        if not entry.invoice_number:
            entry.invoice_number = await self._next_invoice_number(app_settings.invoice_prefix)
            if is_ledger(lead.installments):
                # Written to this one entry only, so nothing else on the lead
                # that changed meanwhile is overwritten.
                await Lead.get_motor_collection().update_one(
                    {"_id": lead.id},
                    {"$set": {f"installments.{index}.invoice_number": entry.invoice_number}},
                )
            else:
                lead.installments = ledger
                await lead.save()

        course, plan_label, _ = await self._plan(lead)
        amount = entry.collected()
        gst = entry.gst_amount if entry.gst_amount is not None else Decimal(0)
        details = InvoiceDetails(
            institute_name=app_settings.institute_name,
            institute_address=app_settings.institute_address,
            institute_email=app_settings.institute_email,
            institute_phone=app_settings.institute_phone,
            invoice_number=entry.invoice_number,
            issued_on=(entry.finance_approved_at or utcnow()).date(),
            student_name=student.full_name,
            student_code=student.student_code,
            student_email=student.email,
            student_phone=student.phone,
            course=course,
            plan=plan_label,
            description=entry.label,
            paid_on=entry.paid_at,
            mode=MODE_LABELS.get(entry.mode, str(entry.mode)) if entry.mode else None,
            transaction_id=entry.transaction_id,
            amount=Decimal(amount),
            gst_rate=Decimal(entry.gst_rate) if entry.gst_rate is not None else None,
            gst_amount=Decimal(gst),
            finance_approved_by=entry.finance_approved_by_name,
            coordinator_approved_by=entry.coordinator_approved_by_name,
        )
        return f"invoice-{entry.invoice_number}.pdf", build_invoice_pdf(details)
