"""Student document — an enrolled learner, optionally linked to a portal User account."""
import uuid
from datetime import date, datetime
from typing import Literal

from pymongo import IndexModel
from pydantic import BaseModel, Field, field_validator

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
    # "link" when the student signed on their own private link; "portal" when
    # they agreed in the logged-in Student portal, as the first step of buying
    # a course; "staff" when a member of staff recorded a signature taken some
    # other way (on paper, on WhatsApp) on the student's behalf.
    source: Literal["link", "portal", "staff"]
    recorded_by: uuid.UUID | None = None
    recorded_by_name: str | None = Field(default=None, max_length=150)
    ip: str | None = Field(default=None, max_length=64)


class StudentProgramChoices(BaseModel):
    """What a student on Recruitment + Internship or Recruitment + Generalist
    picked on their first visit to the Student portal: one Certification
    Course and one Value-Added Program. See app/services/program_choices.py.

    Locked once made: only staff can clear it, and the student is then asked
    again. The titles are kept as they read when the student chose, so the
    record still says what they picked if a title is later reworded.

    The track fields are from the earlier rule, when the student picked a
    whole option (every Certification Course, or every Value-Added Program)
    instead of one course from each list. They are kept so a pick made then
    still reads; a new pick fills certification and value_added.
    """

    track: str | None = Field(default=None, max_length=64)
    track_title: str | None = Field(default=None, max_length=200)
    # The titles of every course the pick comes with.
    includes: list[str] = Field(default_factory=list)
    certification: str | None = Field(default=None, max_length=64)
    certification_title: str | None = Field(default=None, max_length=200)
    value_added: str | None = Field(default=None, max_length=64)
    value_added_title: str | None = Field(default=None, max_length=200)
    chosen_at: datetime


# ---------- The student's own profile ----------
# Filled in by the student from My Profile in the Student portal. Every field
# is optional: a student who has filled in nothing yet still has a profile,
# and the placement team works with whatever is there.


class StudentPersonalInfo(BaseModel):
    gender: str | None = Field(default=None, max_length=20)
    date_of_birth: date | None = None
    father_or_guardian_name: str | None = Field(default=None, max_length=150)
    alternate_phone: str | None = Field(default=None, max_length=20)
    whatsapp_number: str | None = Field(default=None, max_length=20)
    marital_status: str | None = Field(default=None, max_length=20)
    languages_known: str | None = Field(default=None, max_length=200)

    @field_validator("date_of_birth", mode="before")
    @classmethod
    def _empty_date(cls, value):
        # A cleared date field on the form arrives as "".
        return value or None


class StudentLocation(BaseModel):
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=10)
    country: str | None = Field(default=None, max_length=100)


class StudentEducation(BaseModel):
    highest_qualification: str | None = Field(default=None, max_length=100)
    degree: str | None = Field(default=None, max_length=150)
    specialization: str | None = Field(default=None, max_length=150)
    institution: str | None = Field(default=None, max_length=200)
    university: str | None = Field(default=None, max_length=200)
    year_of_passing: str | None = Field(default=None, max_length=10)
    score: str | None = Field(default=None, max_length=20)  # 78% or 8.2 CGPA


class StudentProfessional(BaseModel):
    # "Fresher" or "Experienced" - free text, as on the staff forms.
    experience_level: str | None = Field(default=None, max_length=20)
    total_experience: str | None = Field(default=None, max_length=50)
    current_company: str | None = Field(default=None, max_length=150)
    current_designation: str | None = Field(default=None, max_length=150)
    current_ctc: str | None = Field(default=None, max_length=50)
    expected_ctc: str | None = Field(default=None, max_length=50)
    notice_period: str | None = Field(default=None, max_length=50)
    skills: str | None = Field(default=None, max_length=1000)
    preferred_job_location: str | None = Field(default=None, max_length=200)


class StudentDocument(BaseModel):
    """One uploaded file: the resume, a certificate, an ID copy."""

    label: str = Field(max_length=100)
    url: str = Field(max_length=500)
    file_name: str | None = Field(default=None, max_length=255)
    uploaded_at: datetime | None = None


class StudentLinks(BaseModel):
    linkedin_url: str | None = Field(default=None, max_length=300)
    github_url: str | None = Field(default=None, max_length=300)
    portfolio_url: str | None = Field(default=None, max_length=300)
    naukri_url: str | None = Field(default=None, max_length=300)
    other_url: str | None = Field(default=None, max_length=300)


class StudentProfile(BaseModel):
    personal: StudentPersonalInfo = Field(default_factory=StudentPersonalInfo)
    current_location: StudentLocation = Field(default_factory=StudentLocation)
    # Same as current: the flag is kept, not only the copy, so the form can
    # show the tick again when reopened.
    native_same_as_current: bool = False
    native_location: StudentLocation = Field(default_factory=StudentLocation)
    education: StudentEducation = Field(default_factory=StudentEducation)
    professional: StudentProfessional = Field(default_factory=StudentProfessional)
    links: StudentLinks = Field(default_factory=StudentLinks)
    documents: list[StudentDocument] = Field(default_factory=list)
    updated_at: datetime | None = None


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

    # What the student tells us about themselves from My Profile: personal
    # details, where they live and come from, their education and work, and
    # their resume and profile links. See StudentAccountService.save_profile.
    profile: StudentProfile = Field(default_factory=StudentProfile)

    # The recorded lessons of their program's course the student has marked
    # complete (CourseLesson.id). A lesson removed from the course simply
    # stops counting; its id here is harmless.
    completed_lessons: list[uuid.UUID] = Field(default_factory=list)

    # The Certification Course or Value-Added Program they picked, on a plan
    # that comes with one of each. None until they pick, or after staff clear
    # it. See app/services/program_choices.py.
    program_choices: StudentProgramChoices | None = None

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
