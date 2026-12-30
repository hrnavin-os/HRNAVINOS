"""The Course Fee Invoice a student downloads, as a PDF, in the HR Learners
Hub layout: logo and name, who it is issued to, the fee structure, the
payments made so far, and the founder's signature.

Issued only once both Finance and an Operation Coordinator have approved the payment
(see StudentPaymentService.invoice_pdf). Amounts are the fee alone, without
GST: the institute issues it as a non-GST registered entity, as its note says.

Set in Noto Sans, bundled with the logo, watermark and signature in
app/assets/invoice, because fpdf2's built-in fonts carry no rupee sign.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from fpdf import FPDF

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "invoice"
FONT = "NotoSans"

PAGE_W = 210
PAGE_H = 297
LEFT = 20
RIGHT = 190
WIDTH = RIGHT - LEFT

BLUE = (44, 87, 160)
INK = (0, 0, 0)
GRID = (60, 60, 60)

# The three ways to pay, as the Payment Terms line lists them; the student's
# own is set in bold.
PAYMENT_TERMS = (
    ("single", "Immediate (Full)"),
    ("two", "2 Installments"),
    ("emi", "6 Installments"),
)

NOTES = (
    "Discount applicable on After Placement Fees only, if applicable.",
    "This invoice is issued by a non-GST registered entity. Please retain this for your records.",
)


@dataclass
class InvoicePayment:
    description: str
    paid_on: date | None
    amount: Decimal


@dataclass
class InvoiceDetails:
    invoice_number: str
    issued_on: date
    student_name: str
    student_phone: str | None
    student_email: str | None
    batch: str | None
    course_name: str
    course_mode: str
    total_course_fee: Decimal
    # "single", "two" or "emi"; None for a plan outside those three.
    plan_kind: str | None
    discount: Decimal
    program: str | None
    training_fee: Decimal
    after_placement_fee: Decimal
    payments: list[InvoicePayment] = field(default_factory=list)
    contact_email: str | None = None


def rupees(amount: Decimal) -> str:
    """₹ in the Indian grouping - 1,25,000 - without paise when there are none."""
    amount = Decimal(amount).quantize(Decimal("0.01"))
    whole, paise = divmod(abs(amount), 1)
    digits = str(int(whole))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    text = digits + (f".{int(paise * 100):02d}" if paise else "")
    return f"₹ {'-' if amount < 0 else ''}{text}"


def _date(value: date | None) -> str:
    return value.strftime("%d-%m-%Y") if value else "-"


class _InvoicePDF(FPDF):
    """Draws the watermark under every page and the notes, signature and
    blue band at the foot of it, so a long payment list that runs onto a
    second page still carries them."""

    contact_email: str | None = None

    def header(self) -> None:
        width = 110
        self.image(str(ASSETS / "watermark.png"), x=(PAGE_W - width) / 2, y=112, w=width)

    def footer(self) -> None:
        self.image(str(ASSETS / "signature.png"), x=RIGHT - 46, y=PAGE_H - 46, w=46)

        y = PAGE_H - 28
        self.set_text_color(*INK)
        self.set_font(FONT, "BI", 5)
        self.set_xy(LEFT - 6, y)
        self.cell(0, 2.6, "Note:", new_x="LMARGIN", new_y="NEXT")
        for note in NOTES:
            self.set_x(LEFT - 6)
            self.cell(0, 2.6, f"- {note}", new_x="LMARGIN", new_y="NEXT")
        if self.contact_email:
            self.set_x(LEFT - 6)
            self.cell(self.get_string_width("- For any queries, contact us at ") + 0.5, 2.6,
                      "- For any queries, contact us at ")
            self.set_text_color(*BLUE)
            self.cell(0, 2.6, self.contact_email, link=f"mailto:{self.contact_email}")
            self.set_text_color(*INK)

        self.set_fill_color(*BLUE)
        self.rect(0, PAGE_H - 7, PAGE_W, 7, style="F")


def _letterhead(pdf: FPDF) -> None:
    pdf.image(str(ASSETS / "logo.png"), x=LEFT + 2, y=12, h=26)
    pdf.set_text_color(*BLUE)
    pdf.set_font(FONT, "B", 27)
    pdf.set_xy(LEFT + 36, 17)
    pdf.cell(0, 14, "HR LEARNERS HUB")
    pdf.set_draw_color(*BLUE)
    pdf.set_line_width(0.6)
    pdf.line(LEFT, 42, RIGHT, 42)
    pdf.set_text_color(*INK)


def _field(pdf: FPDF, x: float, width: float, label: str, value: str, *, bold_value: bool = False) -> None:
    pdf.set_x(x)
    pdf.set_font(FONT, "BI", 7.5)
    label = f"{label} : "
    pdf.cell(pdf.get_string_width(label) + 0.3, 4.6, label)
    pdf.set_font(FONT, "BI" if bold_value else "I", 7.5)
    pdf.cell(width - pdf.get_string_width(label) - 0.3, 4.6, value, new_x="LMARGIN", new_y="NEXT")


def _issued_to(pdf: FPDF, d: InvoiceDetails) -> None:
    pdf.set_font(FONT, "BU", 10)
    pdf.set_xy(LEFT, 46)
    pdf.cell(WIDTH, 6, "Course Fee Invoice", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(FONT, "BI", 7.5)
    pdf.set_xy(LEFT, 55)
    pdf.cell(0, 5, "ISSUED TO :", new_x="LMARGIN", new_y="NEXT")

    top = 62
    left_w, right_x = 95, LEFT + 100
    pdf.set_y(top)
    for label, value in (
        ("Invoice  no", d.invoice_number),
        ("Issued Date", _date(d.issued_on)),
        ("Student Name", d.student_name),
        ("Student Ph No", d.student_phone or "-"),
        ("Student Mail Id", d.student_email or "-"),
    ):
        _field(pdf, LEFT, left_w, label, value)
    pdf.ln(1.6)
    _field(pdf, LEFT, left_w, "Batch No & Duration", d.batch or "-")
    left_bottom = pdf.get_y()

    pdf.set_y(top)
    _field(pdf, right_x, RIGHT - right_x, "Course Name", d.course_name)
    _field(pdf, right_x, RIGHT - right_x, "Course Mode", d.course_mode)
    _field(pdf, right_x, RIGHT - right_x, "Total Course Fee", rupees(d.total_course_fee))
    pdf.set_x(right_x)
    pdf.set_font(FONT, "BI", 7.5)
    pdf.cell(0, 4.6, "Payment Terms:", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(right_x)
    for i, (kind, label) in enumerate(PAYMENT_TERMS):
        if i:
            pdf.set_font(FONT, "I", 7.5)
            pdf.cell(pdf.get_string_width(" | "), 4.2, " | ")
        pdf.set_font(FONT, "BI" if kind == d.plan_kind else "I", 7.5)
        pdf.cell(pdf.get_string_width(label), 4.2, label)
    pdf.ln(5.6)
    discount = rupees(d.discount).replace(" ", "") if d.discount > 0 else "₹ Not Applicable"
    _field(pdf, right_x, RIGHT - right_x, "Discount Offered", discount, bold_value=True)

    pdf.set_y(max(left_bottom, pdf.get_y()) + 9)


def _section_title(pdf: FPDF, text: str) -> None:
    pdf.set_font(FONT, "BI", 7.5)
    pdf.set_x(LEFT)
    pdf.cell(0, 5, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2.5)


def _header_row(pdf: FPDF, columns: list[tuple[str, float]], height: float = 9) -> None:
    pdf.set_fill_color(*BLUE)
    pdf.set_draw_color(*GRID)
    pdf.set_line_width(0.3)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(FONT, "B", 9)
    x, y = LEFT, pdf.get_y()
    for title, width in columns:
        pdf.rect(x, y, width, height, style="DF")
        lines = title.split("\n")
        line_h = 4.2
        pdf.set_xy(x, y + (height - line_h * len(lines)) / 2)
        for line in lines:
            pdf.set_x(x)
            pdf.cell(width, line_h, line, align="C", new_x="LEFT", new_y="NEXT")
        x += width
    pdf.set_xy(LEFT, y + height)
    pdf.set_text_color(*INK)


def _row(pdf: FPDF, cells: list[tuple[str, float, str]], *, height: float = 8, bold: bool = False) -> None:
    pdf.set_font(FONT, "B" if bold else "", 9)
    pdf.set_x(LEFT)
    for i, (text, width, align) in enumerate(cells):
        last = i == len(cells) - 1
        pdf.cell(width, height, text, border=1, align=align,
                 new_x="LMARGIN" if last else "RIGHT", new_y="NEXT" if last else "TOP")


def _fees_structure(pdf: FPDF, d: InvoiceDetails) -> None:
    _section_title(pdf, "Fees Structure")
    desc_w, amt_w = 124, WIDTH - 124
    _header_row(pdf, [("Description", desc_w), ("Amount", amt_w)])
    training = f"Training Fee ({d.program})" if d.program else "Training Fee"
    _row(pdf, [(training, desc_w, "L"), (rupees(d.training_fee), amt_w, "C")])
    _row(pdf, [("After Placement Fees", desc_w, "L"), (rupees(d.after_placement_fee), amt_w, "C")])
    pdf.set_font(FONT, "B", 9)
    pdf.set_x(LEFT)
    pdf.cell(desc_w, 8.5, "Total  ", border=1, align="R")
    pdf.cell(amt_w, 8.5, rupees(d.training_fee + d.after_placement_fee), border=1, align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(7)


def _payment_details(pdf: FPDF, d: InvoiceDetails) -> None:
    _section_title(pdf, "Payment Details")
    desc_w, date_w = 106, 32
    amt_w = WIDTH - desc_w - date_w
    _header_row(pdf, [("Description", desc_w), ("Date of\nPayment", date_w), ("Amount", amt_w)], height=11)
    for payment in d.payments:
        _row(pdf, [
            (payment.description, desc_w, "L"),
            (_date(payment.paid_on), date_w, "C"),
            (rupees(payment.amount), amt_w, "C"),
        ])
    pdf.set_font(FONT, "B", 9)
    pdf.set_x(LEFT)
    pdf.cell(desc_w + date_w, 8.5, "Total Fees Paid ", border=1, align="R")
    total = sum((payment.amount for payment in d.payments), Decimal(0))
    pdf.cell(amt_w, 8.5, rupees(total), border=1, align="C", new_x="LMARGIN", new_y="NEXT")


def build_invoice_pdf(d: InvoiceDetails) -> bytes:
    pdf = _InvoicePDF(orientation="P", unit="mm", format="A4")
    for style, name in (("", "Regular"), ("B", "Bold"), ("I", "Italic"), ("BI", "BoldItalic")):
        pdf.add_font(FONT, style, str(ASSETS / f"NotoSans-{name}.ttf"))
    pdf.contact_email = d.contact_email
    pdf.set_title(f"Course Fee Invoice {d.invoice_number}")
    pdf.set_margins(LEFT, 14, PAGE_W - RIGHT)
    # Room at the foot of each page for the signature and notes.
    pdf.set_auto_page_break(auto=True, margin=52)
    pdf.add_page()

    _letterhead(pdf)
    _issued_to(pdf, d)
    _fees_structure(pdf, d)
    _payment_details(pdf, d)

    return bytes(pdf.output())
