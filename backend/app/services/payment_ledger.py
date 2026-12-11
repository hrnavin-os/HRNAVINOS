"""A lead's payment collection, as the list stored in Lead.installments.

The plan (single shot, two shot, EMI) prices the fee; it no longer dictates
how the money comes in. What is collected is recorded as it arrives:

    [token?] [payment, payment, ...] [balance?]

- token   - optional, taken up front to hold the seat. At most one, first.
- payment - each amount actually received, numbered in the order recorded.
- balance - what is still owed, carrying the date the student promised it for
            and any remark about it. Last, and only there while it is owed.

Received entries have `amount == received_amount` and `paid=True`, and the
balance is `fee - received`, so the amounts always add up to the fee. That is
the invariant the readers rely on: the fee is the sum of `amount`, collected is
the sum of `collected()`, the due date is the unpaid entry's `scheduled_at`, and
fully paid is every entry paid - exactly what they read off the old plan slots,
which is why the dashboards, reminders, cashbook and batch confirmation needed
no change.

GST is collected on top of every token and payment and held beside it, in
`gst_amount`. It is not part of the fee, so none of the amounts above include it
and the invariant holds with or without it: a student paying 10,000 off a 15,000
fee hands over 11,800 and still owes 5,000 (plus GST on that when it comes).

The old shape was one slot per plan installment (Week 1..6, Payment 1/2), each
priced up front. `to_ledger` converts it, and the startup backfill runs that
over every lead once.
"""
from decimal import ROUND_HALF_UP, Decimal

from app.models.enums import LeadStatus, PaymentEntryKind
from app.models.lead import PaymentInstallment

TOKEN_LABEL = "Token Amount"
BALANCE_LABEL = "Balance Due"

RECEIVED_KINDS = (PaymentEntryKind.TOKEN, PaymentEntryKind.PAYMENT)

# Percent. Each entry keeps the rate it was recorded at, so changing this only
# affects money recorded from then on. Mirrored by GST_RATE in the frontend's
# utils/leadPayment.js, which previews the figure before it is saved.
GST_RATE = Decimal(18)


def gst_on(amount: Decimal, rate: Decimal) -> Decimal:
    """GST at `rate` percent on top of `amount`, to the paisa."""
    return (Decimal(amount) * Decimal(rate) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def is_ledger(entries: list[PaymentInstallment]) -> bool:
    """Whether these are already in the free-form shape. An empty list is -
    there is nothing to convert."""
    return all(entry.kind for entry in entries)


def fee_of(entries: list[PaymentInstallment]) -> Decimal:
    return sum((Decimal(entry.amount or 0) for entry in entries), Decimal(0))


def received_of(entries: list[PaymentInstallment]) -> Decimal:
    return sum((entry.collected() for entry in entries if entry.kind in RECEIVED_KINDS), Decimal(0))


def balance_of(entries: list[PaymentInstallment]) -> PaymentInstallment | None:
    return next((entry for entry in entries if entry.kind == PaymentEntryKind.BALANCE), None)


def token_of(entries: list[PaymentInstallment]) -> PaymentInstallment | None:
    """The token, if one has actually been paid."""
    return next((entry for entry in entries if entry.kind == PaymentEntryKind.TOKEN and entry.collected()), None)


def awaiting_finance(entries: list[PaymentInstallment]) -> list[PaymentInstallment]:
    """The money received that Finance has neither approved nor rejected."""
    return [
        entry
        for entry in entries
        if entry.kind in RECEIVED_KINDS
        and entry.paid
        and entry.finance_approved_at is None
        and entry.finance_rejected_at is None
    ]


# `awaiting_finance` as a Mongo condition, for a student already at Batch
# Confirmation - in class, with a payment still to check. `None` also matches
# entries from before the fields, where the keys are absent.
BATCH_PAYMENT_AWAITING = {
    "status": LeadStatus.BATCH_CONFIRMATION.value,
    "installments": {
        "$elemMatch": {
            "kind": {"$in": [kind.value for kind in RECEIVED_KINDS]},
            "paid": True,
            "finance_approved_at": None,
            "finance_rejected_at": None,
        }
    },
}

# Everything waiting on Finance: the leads in Financial Approval, and the
# students past it with a payment Finance hasn't decided on.
AWAITING_FINANCE = {"$or": [{"status": LeadStatus.FINANCIAL_APPROVAL.value}, BATCH_PAYMENT_AWAITING]}

# A lead no Form Collection section owns, holding a payment the student sent
# themselves - a course bought from the student portal's Discover page. A
# Finance role kept to one section must still see and approve these, or every
# portal purchase is hidden from it. `None` also matches a missing key.
STUDENT_PORTAL_PAYMENT = {"section": None, "installments": {"$elemMatch": {"submitted_by_student": True}}}


def is_student_portal_payment(lead) -> bool:
    """`STUDENT_PORTAL_PAYMENT` for a lead already loaded."""
    return not lead.section and any(entry.submitted_by_student for entry in lead.installments)


def rebalance(entries: list[PaymentInstallment], fee: Decimal) -> list[PaymentInstallment]:
    """Puts the entries back in order and works the balance out again against
    `fee`. The balance keeps its promised date and remark - those are about the
    money still owed, not about how much of it there is."""
    token = [entry for entry in entries if entry.kind == PaymentEntryKind.TOKEN][:1]
    payments = [entry for entry in entries if entry.kind == PaymentEntryKind.PAYMENT]
    for number, entry in enumerate(payments, start=1):
        entry.label = f"Payment {number}"
    for entry in token:
        entry.label = TOKEN_LABEL
    ledger = [*token, *payments]
    due = Decimal(fee) - received_of(ledger)
    if due > 0:
        previous = balance_of(entries)
        ledger.append(
            PaymentInstallment(
                kind=PaymentEntryKind.BALANCE,
                label=BALANCE_LABEL,
                amount=due,
                scheduled_at=previous.scheduled_at if previous else None,
                remarks=previous.remarks if previous else None,
            )
        )
    return ledger


def opening_ledger(fee: Decimal) -> list[PaymentInstallment]:
    """A plan nobody has paid anything against yet: the whole fee, due."""
    return rebalance([], fee)


def to_ledger(entries: list[PaymentInstallment]) -> list[PaymentInstallment]:
    """The free-form collection for a lead, converting old plan slots.

    Every slot with money on it becomes a payment of what was received, in plan
    order, keeping its mode, account, proofs and remark. Whatever the slots
    still had owing becomes the balance, due on the earliest date one of them
    was promised for. A slot with details typed in but no money recorded (a
    mode with no proof yet) carried nothing collected, so it is not kept - the
    startup backfill saves the original slots before converting.
    """
    if is_ledger(entries):
        return [entry.model_copy(deep=True) for entry in entries]
    fee = fee_of(entries)
    payments = []
    for entry in entries:
        got = entry.collected()
        if got <= 0:
            continue
        payments.append(
            entry.model_copy(
                deep=True,
                update={
                    "kind": PaymentEntryKind.PAYMENT,
                    "amount": got,
                    "received_amount": got,
                    "paid": True,
                    "scheduled_at": None,
                },
            )
        )
    promised = sorted(entry.scheduled_at for entry in entries if not entry.paid and entry.scheduled_at)
    seed = PaymentInstallment(
        kind=PaymentEntryKind.BALANCE,
        label=BALANCE_LABEL,
        scheduled_at=promised[0] if promised else None,
    )
    return rebalance([*payments, seed], fee)
