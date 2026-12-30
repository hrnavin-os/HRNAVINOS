"""The invoice for one payment a student made, as a PDF.

Issued only once both Finance and an Operation Coordinator have approved the payment
(see StudentPaymentService.invoice_pdf). Built with fpdf2's core Helvetica,
which only carries Latin-1, so text is folded into Latin-1 on the way in and
amounts are written "Rs." rather than with the rupee sign.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fpdf import FPDF

WIDTH = 190  # A4 portrait, 10mm margins.


@dataclass
class InvoiceDetails:
    institute_name: str
    institute_address: str | None
    institute_email: str | None
    institute_phone: str | None
    invoice_number: str
    issued_on: date
    student_name: str
    student_code: str | None
    student_email: str | None
    student_phone: str | None
    course: str | None
    plan: str | None
    description: str
    paid_on: date | None
    mode: str | None
    transaction_id: str | None
    amount: Decimal
    gst_rate: Decimal | None
    gst_amount: Decimal
    finance_approved_by: str | None
    coordinator_approved_by: str | None


def _text(value: object) -> str:
    return str(value).encode("latin-1", "replace").decode("latin-1")


def _money(amount: Decimal) -> str:
    return f"Rs. {Decimal(amount):,.2f}"


def _date(value: date | None) -> str:
    return value.strftime("%d %b %Y") if value else "-"


def build_invoice_pdf(d: InvoiceDetails) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(10, 12, 10)
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    # Institute and title
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(WIDTH * 0.6, 8, _text(d.institute_name))
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(WIDTH * 0.4, 8, "INVOICE", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(90, 90, 90)
    for line in (d.institute_address, d.institute_email, d.institute_phone):
        if line:
            pdf.cell(0, 5, _text(line), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)

    # Invoice meta and bill-to, side by side
    top = pdf.get_y()
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Billed to", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for line in (
        d.student_name,
        f"Student ID: {d.student_code}" if d.student_code else None,
        d.student_email,
        d.student_phone,
    ):
        if line:
            pdf.cell(WIDTH / 2, 5, _text(line), new_x="LMARGIN", new_y="NEXT")
    left_bottom = pdf.get_y()

    pdf.set_xy(10 + WIDTH / 2, top)
    for label, value in (
        ("Invoice no.", d.invoice_number),
        ("Invoice date", _date(d.issued_on)),
        ("Payment date", _date(d.paid_on)),
        ("Payment mode", d.mode or "-"),
        ("Transaction ID", d.transaction_id or "-"),
    ):
        pdf.set_x(10 + WIDTH / 2)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(32, 6, _text(label))
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(WIDTH / 2 - 32, 6, _text(value), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(max(left_bottom, pdf.get_y()) + 6)

    # Line items
    pdf.set_fill_color(241, 245, 249)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(WIDTH * 0.7, 8, "Description", border=1, fill=True)
    pdf.cell(WIDTH * 0.3, 8, "Amount", border=1, fill=True, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    item = " - ".join(part for part in (d.course, d.plan, d.description) if part)
    pdf.cell(WIDTH * 0.7, 8, _text(item or "Course fee"), border=1)
    pdf.cell(WIDTH * 0.3, 8, _money(d.amount), border=1, align="R", new_x="LMARGIN", new_y="NEXT")
    gst_label = f"GST ({d.gst_rate.normalize():f}%)" if d.gst_rate is not None else "GST"
    pdf.cell(WIDTH * 0.7, 8, _text(gst_label), border=1)
    pdf.cell(WIDTH * 0.3, 8, _money(d.gst_amount), border=1, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(WIDTH * 0.7, 9, "Total paid", border=1, fill=True)
    pdf.cell(
        WIDTH * 0.3, 9, _money(d.amount + d.gst_amount), border=1, fill=True, align="R", new_x="LMARGIN", new_y="NEXT"
    )
    pdf.ln(8)

    # Approvals
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Status: PAID - verified", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(90, 90, 90)
    if d.finance_approved_by:
        pdf.cell(0, 5, _text(f"Approved by Finance: {d.finance_approved_by}"), new_x="LMARGIN", new_y="NEXT")
    if d.coordinator_approved_by:
        pdf.cell(0, 5, _text(f"Approved by Coordinator: {d.coordinator_approved_by}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.cell(0, 5, "This is a computer-generated invoice and needs no signature.", new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())
