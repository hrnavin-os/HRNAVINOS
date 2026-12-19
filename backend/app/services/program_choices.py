"""The Certification Course or Value-Added Program a student picks.

The price summary sells four plans. Only Recruitment comes with neither;
Recruitment + Generalist + Internship comes with both. The two in between,
Recruitment + Internship and Recruitment + Generalist, come with one of the
two *of the student's choice*: the Certification Course (both certification
courses) or the Value-Added Program (both value-added programs). The student
makes that choice on their first visit to the Student portal, before
anything else on it opens.

Which plans ask is decided by the pricing category the student's program is
in, not by the program itself: the two that ask share the
"internship_or_generalist" category, and a program an admin adds to that
category later comes with the same choice.

The options are fixed here, not admin-editable: changing them is a code
change. Their codes are what is stored on the student, so a title can be
reworded without touching anyone's choice, but a code must never be reused
for a different course.
"""
import uuid

from app.database.base import utcnow
from app.exceptions.base import BadRequestError, ConflictError
from app.models.enums import LeadStatus
from app.models.lead import Lead
from app.models.program import Program
from app.models.student import Student, StudentProgramChoices
from app.repositories.program_repository import ProgramRepository
from app.schemas.student_account_schema import (
    ProgramChoiceCourse,
    ProgramChoiceOption,
    ProgramChoiceRequest,
    ProgramChoiceState,
)
from app.schemas.student_portal_schema import LeadProgramChoices
from app.services.audit_service import AuditService

CERTIFICATION_COURSES: dict[str, tuple[str, str]] = {
    "ai_in_recruitment": (
        "AI in Recruitment",
        "Use AI tools to hire faster, smarter and more effectively.",
    ),
    "strategic_hr_analytics": (
        "Strategic HR Analytics",
        "Turn employee data into strategic business decisions.",
    ),
}

VALUE_ADDED_PROGRAMS: dict[str, tuple[str, str]] = {
    "specialized_communication": (
        "Specialized Communication Program",
        "Communicate confidently and professionally at work.",
    ),
    "experienced_career_support": (
        "Experienced Professional Career Support",
        "Upgrade your career and move to senior HR roles.",
    ),
}

# The two options, by the code stored on the student: (title, description,
# the courses it includes).
TRACKS: dict[str, tuple[str, str, dict[str, tuple[str, str]]]] = {
    "certification": (
        "Certification Course",
        "Industry-focused courses with certification",
        CERTIFICATION_COURSES,
    ),
    "value_added": (
        "Value-Added Program",
        "Skill-building and career-growth support",
        VALUE_ADDED_PROGRAMS,
    ),
}

# The pricing categories whose students pick one of the two.
CHOOSE_ONE_CATEGORIES = frozenset({"internship_or_generalist"})


async def program_of(lead: Lead | None, programs: ProgramRepository | None = None) -> Program | None:
    """The program a lead is on: by its program value, or failing that by
    the Course column's name, which is the program's name."""
    if lead is None:
        return None
    programs = programs or ProgramRepository()
    if lead.program_interest:
        program = await programs.get_by_value(lead.program_interest)
        if program is not None:
            return program
    if lead.course_interest:
        return await Program.find_one({"name": lead.course_interest.strip(), "is_deleted": False})
    return None


def asks_for_choice(program: Program | None) -> bool:
    return program is not None and program.category in CHOOSE_ONE_CATEGORIES


def _options() -> list[ProgramChoiceOption]:
    return [
        ProgramChoiceOption(
            code=code,
            title=title,
            description=text,
            includes=[ProgramChoiceCourse(title=t, description=d) for t, d in courses.values()],
        )
        for code, (title, text, courses) in TRACKS.items()
    ]


def summary(choices: StudentProgramChoices) -> dict[str, str | None]:
    """What the student picked, for the audit log: the option, or under the
    earlier rule one course from each list."""
    if choices.track:
        return {"track": choices.track_title}
    return {"certification": choices.certification_title, "value_added": choices.value_added_title}


class ProgramChoiceService:
    def __init__(self) -> None:
        self.programs = ProgramRepository()
        self.audit = AuditService()

    async def asks(self, lead: Lead | None) -> bool:
        """Whether the course on this lead comes with a choice. A lead marked
        Lost holds no course, so it asks nothing."""
        if lead is None or lead.status == LeadStatus.LOST:
            return False
        return asks_for_choice(await program_of(lead, self.programs))

    async def state(self, student: Student, lead: Lead | None) -> ProgramChoiceState | None:
        """The choice as the Student portal shows it, or None when the
        student's course comes with no choice."""
        if not await self.asks(lead):
            return None
        return ProgramChoiceState(
            pending=student.program_choices is None,
            options=_options(),
            chosen=student.program_choices,
        )

    async def choose(self, student: Student, lead: Lead | None, data: ProgramChoiceRequest) -> None:
        """Records the student's pick. Once only: changing it is for staff,
        who clear it so the student is asked again."""
        if not await self.asks(lead):
            raise BadRequestError("Your course does not come with a choice of programs.")
        if student.program_choices is not None:
            raise ConflictError("You have already chosen your programs. Please contact the institute to change them.")
        track = TRACKS.get(data.track)
        if track is None:
            raise BadRequestError("Choose the Certification Course or the Value-Added Program.")
        title, _, courses = track
        choices = StudentProgramChoices(
            track=data.track,
            track_title=title,
            includes=[course_title for course_title, _ in courses.values()],
            chosen_at=utcnow(),
        )
        await student.set({"program_choices": choices})

    @staticmethod
    async def student_of(lead: Lead) -> Student | None:
        """The student on a lead: enrolled from it, or who opened it by
        buying a course from their login."""
        return await Student.find_one(
            {"$or": [{"lead_id": lead.id}, {"purchase_lead_id": lead.id}], "is_deleted": False}
        )

    async def for_lead(self, lead: Lead) -> LeadProgramChoices:
        """The choice of the student on this lead, for the lead's detail view."""
        student = await self.student_of(lead)
        return LeadProgramChoices(
            student_id=student.id if student else None,
            asks=await self.asks(lead),
            chosen=student.program_choices if student else None,
        )

    async def reset(self, student: Student, *, actor_id: uuid.UUID | None) -> None:
        """Clears the student's pick, so the Student portal asks again."""
        previous = student.program_choices
        if previous is None:
            return
        await student.set({"program_choices": None})
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="Student",
            entity_id=str(student.id),
            changes={"program_choices_cleared": summary(previous)},
        )
