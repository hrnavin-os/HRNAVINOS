"""Request/response DTOs for the logged-in Student and Teacher portals.

The student's own page when they sign in (rather than open their private
link): the courses they can buy, Full or EMI, and their payments. The
teacher's page: the batches they teach, with the students and classes in each.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import PaymentPlanOption, StudentStatus
from app.models.student import (
    StudentEducation,
    StudentLinks,
    StudentLocation,
    StudentPersonalInfo,
    StudentProfessional,
    StudentProfile,
    StudentProgramChoices,
)
from app.schemas.student_portal_schema import PublicClass, StudentPaymentSummary, StudentPaymentType

# "full" buys the course on its single-shot plan, "two_shot" on its two
# halves a month apart, "emi" on its weekly EMI plan.
PurchaseOption = Literal["full", "two_shot", "emi"]

# Where a bought course stands, as My Courses and Orders show it:
#   payment_due        bought, nothing paid (or every payment was rejected)
#   awaiting_approval  a payment waits on Finance or the Operation Coordinator
#   approved           a payment both have approved: the place is confirmed
CourseApprovalStatus = Literal["payment_due", "awaiting_approval", "approved"]


# ---------- Student ----------


class CourseProgram(BaseModel):
    value: str
    name: str


class CoursePlanOffer(BaseModel):
    payment_plan: PaymentPlanOption
    label: str
    summary: str
    after_placement: str
    total: Decimal
    installments: list[Decimal]


class CourseOffer(BaseModel):
    """One course on the student's page: a pricing category, with the
    programs taught under it and its Full and EMI prices."""

    code: str
    title: str
    training_fee: str
    after_placement_fee: str
    programs: list[CourseProgram]
    full: CoursePlanOffer | None = None
    two_shot: CoursePlanOffer | None = None
    emi: CoursePlanOffer | None = None


class NextPayment(BaseModel):
    """What the student pays next on the dummy payment screen."""

    payment_type: StudentPaymentType
    # "Full Payment", "Half payment 1 of 2", "EMI installment 3 of 6".
    label: str
    amount: Decimal
    gst_amount: Decimal
    total: Decimal
    # The account the QR code pays into, recorded on the payment as Finance's
    # QR Code column shows it.
    qr_code: str | None = None


class MyCourse(BaseModel):
    """A course the student has bought, as My Courses shows it."""

    course_code: str | None
    title: str
    program_name: str | None
    teacher_name: str | None
    batch_name: str | None
    # The student's own: classes attended and recorded lessons completed, out
    # of all of both, in percent.
    progress: Decimal
    classes_held: int
    classes_total: int
    classes_attended: int = 0
    # Of the classes held so far. None before the first.
    attendance_percent: Decimal | None = None
    # How much of the fee is paid and verified, in percent.
    paid_percent: Decimal
    # Finance has approved at least one payment: the place is confirmed.
    confirmed: bool
    approval_status: CourseApprovalStatus = "payment_due"
    payment_plan: PaymentPlanOption | None = None


class StudentCourseResource(BaseModel):
    kind: Literal["file", "link"]
    title: str
    url: str


class StudentCourseLesson(BaseModel):
    """A recorded lesson of the student's course, with whether they have
    marked it complete. Draft lessons are never sent."""

    id: uuid.UUID
    title: str
    description: str | None
    video_url: str | None
    duration_seconds: int | None
    resources: list[StudentCourseResource]
    completed: bool


class StudentCourseModule(BaseModel):
    id: uuid.UUID
    title: str
    lessons: list[StudentCourseLesson]


class StudentCourseContent(BaseModel):
    """The program's course page and curriculum, as the student sees it."""

    subtitle: str | None
    thumbnail_url: str | None
    intro_video_url: str | None
    level: str | None
    language: str | None
    learning_outcomes: list[str]
    requirements: list[str]
    modules: list[StudentCourseModule]
    lessons_total: int
    lessons_completed: int


class LessonProgressUpdate(BaseModel):
    completed: bool = True


class ProgramChoiceCourse(BaseModel):
    code: str
    title: str
    description: str


class ProgramChoiceOption(BaseModel):
    """One of the two lists, the Certification Courses or the Value-Added
    Programs, with the courses on it. The student picks one from each."""

    code: str
    title: str
    description: str
    includes: list[ProgramChoiceCourse]


class ProgramChoiceState(BaseModel):
    """The Certification Course and Value-Added Program choice, on a plan
    that comes with one of each (see app/services/program_choices.py)."""

    # Still to be made: the portal shows the choice before anything else.
    pending: bool
    options: list[ProgramChoiceOption]
    chosen: StudentProgramChoices | None = None


class ProgramChoiceRequest(BaseModel):
    certification: str = Field(min_length=1, max_length=64)
    value_added: str = Field(min_length=1, max_length=64)


class StudentAccountResponse(BaseModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    student_code: str | None
    batch_name: str | None
    status: StudentStatus
    admission_date: date
    # When they agreed to the Terms & Conditions, if they have.
    terms_signed_at: datetime | None
    # The Terms & Conditions in force, shown before a student's first purchase.
    terms_title: str = ""
    terms_body: str = ""
    courses: list[CourseOffer]
    my_courses: list[MyCourse]
    # Whether the student can buy a course now: not while they hold one.
    can_buy: bool
    payments: StudentPaymentSummary | None
    next_payment: NextPayment | None
    # Their batch's classes, the lessons of the course page. Empty until the
    # bought course is approved by both Finance and the Operation Coordinator.
    classes: list[PublicClass] = []
    # The program's recorded course: its introduction and its modules of
    # lessons. Like `classes`, None until the course is approved.
    course_content: StudentCourseContent | None = None
    # What the student has filled in on My Profile.
    profile: StudentProfile = StudentProfile()
    # Their profile picture, served from /uploads; None until they add one.
    photo_url: str | None = None
    # None unless their plan comes with a Certification Course and
    # Value-Added Program of their choice.
    program_choice: ProgramChoiceState | None = None


class StudentProfileUpdate(BaseModel):
    """Everything on My Profile the student types in. Documents are uploaded
    and removed one at a time, so they are not part of it."""

    personal: StudentPersonalInfo = StudentPersonalInfo()
    current_location: StudentLocation = StudentLocation()
    native_same_as_current: bool = False
    native_location: StudentLocation = StudentLocation()
    education: StudentEducation = StudentEducation()
    professional: StudentProfessional = StudentProfessional()
    links: StudentLinks = StudentLinks()


class PurchaseRequest(BaseModel):
    course_code: str
    program_value: str
    option: PurchaseOption
    # A student who hasn't agreed to the Terms & Conditions yet does so here,
    # as the first step of buying: the box ticked and their full name typed
    # as the signature. Ignored once they have agreed.
    agree_terms: bool = False
    signed_name: str | None = Field(default=None, max_length=150)


# ---------- Teacher ----------


class TeacherStudent(BaseModel):
    id: uuid.UUID
    name: str
    student_code: str | None
    email: str | None
    phone: str | None
    status: StudentStatus
    # Over the batch's classes held so far; a recording watched counts.
    classes_attended: int = 0
    attendance_percent: float | None = None


class TeacherClass(BaseModel):
    id: uuid.UUID
    sequence: int
    title: str
    held_on: date
    start_time: str | None
    end_time: str | None
    meet_url: str | None
    has_recording: bool
    # held_on is today or earlier.
    held: bool = False
    # Students counted present; None for a class still to come.
    attended: int | None = None


class TeacherBatch(BaseModel):
    id: uuid.UUID
    name: str
    schedule: str | None
    start_date: date | None
    end_date: date | None
    status: str
    students: list[TeacherStudent]
    classes: list[TeacherClass]
    classes_held: int = 0


class TeacherPortalResponse(BaseModel):
    name: str
    email: str | None
    specialization: str | None
    # False for a Tutor login with no teaching profile behind it yet.
    has_profile: bool
    phone: str | None = None
    bio: str | None = None
    joining_date: date | None = None
    tutor_status: str | None = None
    # The institute's date, so "today" and "upcoming" agree with the server.
    today: date
    batches: list[TeacherBatch]
