"""Student document — an enrolled learner, optionally linked to a portal User account."""
import uuid
from datetime import date, datetime
from typing import Literal

from pymongo import IndexModel
from pydantic import BaseModel, Field

from app.database.base import BaseDocument
from app.models.enums import StudentStatus

EMAIL_INDEX_NAME = "email_1"


class StudentTerms(BaseModel):
    """A student's agreement to the Terms & Conditions - the first step of the
    Student Portal, and the gate in front of everything else on it.

    A record of the agreement, not a flag. "Signed" with no name, no time and
    no wording attached is a claim; this is what can be shown back to a
    student who later says they never agreed to the refund terms.
    """

    accepted_at: datetime
    # The full name as the student typed it, which is the signature.
    signed_name: str = Field(max_length=150)
    # Which wording they agreed to. The terms document is edited in place, so
    # its title and last-edit time at the moment of signing are what tell an
    # agreement to last month's terms from one to today's.
    document_title: str = Field(max_length=200)
    document_updated_at: datetime | None = None
    # A signed copy, when there is one: a scan or photo of the paper form, or
    # the PDF the student signed. Path returned by StorageService.
    signed_copy_url: str | None = Field(default=None, max_length=500)
    # "link" when the student signed on their own private link; "staff" when a
    # member of staff recorded a signature taken some other way (on paper, on
    # WhatsApp) on the student's behalf.
    source: Literal["link", "staff"]
    recorded_by: uuid.UUID | None = None
    recorded_by_name: str | None = Field(default=None, max_length=150)
    ip: str | None = Field(default=None, max_length=64)


class Student(BaseDocument):
    user_id: uuid.UUID | None = None
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    # None for a student enrolled from a lead that gave no email.
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=20)
    course_id: uuid.UUID | None = None
    batch_id: uuid.UUID | None = None
    admission_date: date
    status: StudentStatus = StudentStatus.ACTIVE

    # The lead this student was enrolled from, when the Student Portal
    # enrolled them for reaching Batch Confirmation. See
    # StudentEnrollmentService.
    lead_id: uuid.UUID | None = None
    # When the portal dropped this student because their lead left Batch
    # Confirmation (marked Lost, or deleted). It is what lets the portal undo
    # its own drop if the lead comes back, without undoing one a member of
    # staff made by hand.
    lead_left_at: datetime | None = None
    # The lead opened when the student bought a course from their own login
    # (StudentAccountService.purchase). Kept apart from `lead_id` because the
    # enrolment sync drops any student whose `lead_id` is outside Batch
    # Confirmation, and a purchase sits in Financial Approval until Finance
    # approves it. The sync links `lead_id` itself then, matching the lead's
    # email to this student's.
    purchase_lead_id: uuid.UUID | None = None

    # The secret in the student's private link (/s/<token>). Students never
    # log in: the link is how they sign the terms and reach their classes, so
    # whoever holds it is the student as far as that page is concerned.
    # Issued the first time staff ask for the link and replaced on request,
    # which is how a link that has been forwarded around is revoked.
    portal_token: str | None = Field(default=None, max_length=64)
    terms: StudentTerms | None = None

    # The Student ID, "B31G2SB001": batch 31, foundation group 2, the fixed
    # "SB", then the student's number in that batch and group. Issued once,
    # when the student is enrolled (their lead reached Batch Confirmation, which
    # Finance's first approval is what moves them to), and never rewritten -
    # a student who later changes batch or group keeps the ID they were given.
    # None until their batch and group are both known. See StudentCodeService.
    student_code: str | None = Field(default=None, max_length=32)

    class Settings:
        name = "students"
        indexes = [
            # Unique among the students who have an email. Partial, as on
            # users, so two students without one don't collide; connect_to_mongo
            # drops the old plain index of the same name before this is built.
            IndexModel(
                [("email", 1)],
                name=EMAIL_INDEX_NAME,
                unique=True,
                partialFilterExpression={"email": {"$type": "string"}},
            ),
            # One student per lead, so two portal loads at once can't both
            # enrol the same lead.
            IndexModel(
                [("lead_id", 1)],
                unique=True,
                partialFilterExpression={"lead_id": {"$type": "binData"}},
                name="uq_student_lead",
            ),
            IndexModel([("course_id", 1)]),
            IndexModel([("batch_id", 1)]),
            IndexModel([("user_id", 1)]),
            # Partial rather than sparse: every student without a link carries
            # portal_token: null, and a sparse unique index still indexes nulls
            # - the second student without a link would be a duplicate.
            IndexModel(
                [("portal_token", 1)],
                unique=True,
                partialFilterExpression={"portal_token": {"$type": "string"}},
                name="uq_student_portal_token",
            ),
            # Partial for the same reason: every student without an ID yet
            # carries student_code: null.
            IndexModel(
                [("student_code", 1)],
                unique=True,
                partialFilterExpression={"student_code": {"$type": "string"}},
                name="uq_student_code",
            ),
        ]

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def __repr__(self) -> str:
        return f"<Student {self.email}>"
