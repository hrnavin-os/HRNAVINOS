"""The Attendance Coordinator's Onboarded Students list and its popup."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.models.enums import LeadSource, LeadStatus, PaymentPlanOption
from app.schemas.student_portal_schema import StudentPaymentSummary


class OnboardedStudentRow(BaseModel):
    # The Foundation lead's id: an Onboarded student may not have a student
    # record yet, but always has the lead.
    id: uuid.UUID
    name: str
    phone: str
    email: str | None = None
    student_code: str | None = None
    section: str | None = None
    foundation_group: int | None = None
    course_name: str | None = None
    payment_plan: PaymentPlanOption | None = None
    batch_name: str | None = None
    # At Batch Confirmation, so enrolled in a batch; otherwise still waiting
    # for one.
    in_batch: bool = False
    fee: Decimal = Decimal(0)
    # Received and approved by Finance.
    paid: Decimal = Decimal(0)
    balance: Decimal = Decimal(0)
    created_at: datetime | None = None


class OnboardedStudentStats(BaseModel):
    total: int
    in_batch: int
    awaiting_batch: int


class OnboardedBasicDetails(BaseModel):
    name: str
    phone: str
    email: str | None = None
    student_code: str | None = None
    section: str | None = None
    foundation_group: int | None = None
    source: LeadSource | None = None
    lead_status: LeadStatus
    joined_on: datetime | None = None
    # From the student's own My Profile, once they have filled it in.
    gender: str | None = None
    date_of_birth: date | None = None
    whatsapp_number: str | None = None
    city: str | None = None
    highest_qualification: str | None = None
    has_portal_login: bool = False
    terms_signed_at: datetime | None = None


class OnboardedCourseDetails(BaseModel):
    # The pricing category the program sits in ("HR Generalist").
    course_title: str | None = None
    program_name: str | None = None
    payment_plan: PaymentPlanOption | None = None
    plan_label: str | None = None
    batch_name: str | None = None
    tutor_name: str | None = None
    admission_date: date | None = None


class OnboardedNextClass(BaseModel):
    title: str
    held_on: date
    start_time: str | None = None


class OnboardedProgress(BaseModel):
    """How far the student has got: classes attended and recorded lessons
    completed, the same figure their own portal shows."""

    classes_held: int = 0
    classes_total: int = 0
    classes_attended: int = 0
    # Of the classes held so far. None before the first.
    attendance_percent: Decimal | None = None
    lessons_total: int = 0
    lessons_completed: int = 0
    percent: Decimal = Decimal(0)
    next_class: OnboardedNextClass | None = None


class OnboardedStudentDetail(BaseModel):
    id: uuid.UUID
    basic: OnboardedBasicDetails
    course: OnboardedCourseDetails
    fees: StudentPaymentSummary | None = None
    # None while the student has no batch to make progress in.
    progress: OnboardedProgress | None = None
