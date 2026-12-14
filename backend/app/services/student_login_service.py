"""Student Portal logins for the students at Batch Confirmation.

Every lead that reaches Batch Confirmation is enrolled as a student (see
StudentEnrollmentService). This gives each of those students a login of their
own: their email is the user ID and their mobile number - the 10 digits,
without +91 or spaces - is the password.

Only students enrolled from a lead at Batch Confirmation get one made here.
A login already linked to a student is left exactly as it is, so a student
who has changed their password keeps it.

Made at enrolment, and again on the first sign-in attempt with an email that
has no login yet: a lead can reach the stage from many places, and the student
must not have to wait for somebody to open the Student Portal before they can
sign in.
"""
import logging
import re

from pymongo.errors import DuplicateKeyError

from app.core.security import hash_password
from app.models.enums import LeadStatus
from app.models.lead import Lead
from app.models.student import Student
from app.models.user import User
from app.repositories.role_repository import RoleRepository
from app.services.audit_service import AuditService
from app.utils.phone import normalize_phone

logger = logging.getLogger(__name__)

STUDENT_ROLE = "Student"
LOST_MESSAGE = "Your Student Portal access has been closed. Please contact the institute."


async def is_lost(student: Student | None) -> bool:
    """Whether this student's access is closed: their lead was marked Lost.
    Every lead of theirs - the one they were enrolled from and any order
    they placed since - must be Lost, so a student with a live order keeps
    their login. A student with no lead at all (one buying their first
    course) is not Lost."""
    if student is None:
        return False
    leads = [
        lead
        for lead_id in dict.fromkeys(i for i in (student.lead_id, student.purchase_lead_id) if i is not None)
        if (lead := await Lead.get(lead_id)) is not None and not lead.is_deleted
    ]
    return bool(leads) and all(lead.status == LeadStatus.LOST for lead in leads)


async def is_login_closed(user: User) -> bool:
    """Whether this login belongs to a student whose lead was marked Lost."""
    return await is_lost(await Student.find_one({"user_id": user.id, "is_deleted": False}))


class StudentLoginService:
    def __init__(self) -> None:
        self.roles = RoleRepository()
        self.audit = AuditService()

    async def ensure_logins(self, leads: list[Lead]) -> None:
        """Gives each student enrolled from one of these leads a login, if
        they have none. Leads not at Batch Confirmation are passed over."""
        at_stage = {lead.id: lead for lead in leads if lead.status == LeadStatus.BATCH_CONFIRMATION}
        if not at_stage:
            return
        waiting = await Student.find(
            {"lead_id": {"$in": list(at_stage)}, "is_deleted": False, "user_id": None}
        ).to_list()
        if not waiting:
            return
        role = await self.roles.get_by_name(STUDENT_ROLE)
        if role is None:
            logger.warning("No %s role, so no Student Portal logins were made.", STUDENT_ROLE)
            return
        for student in waiting:
            try:
                await self._ensure_login(student, at_stage[student.lead_id], role.id)
            except Exception:
                logger.exception("Couldn't make a Student Portal login for student %s.", student.id)

    async def _ensure_login(self, student: Student, lead: Lead, role_id) -> None:
        email = (student.email or lead.email or "").strip().lower()
        password = normalize_phone(lead.phone or student.phone)
        if not email or not password:
            # Nothing to sign in with: the login is made once both are on the lead.
            return

        user = await User.find_one({"email": email})
        if user is not None:
            # A Student login nobody else holds is theirs to keep, password and
            # all. Anybody else's account - a member of staff's - is not touched.
            if user.is_deleted or user.role_id != role_id:
                logger.warning("Email %s already has a login that isn't a student's; none was made.", email)
                return
            if await Student.find_one({"user_id": user.id, "_id": {"$ne": student.id}}):
                return
            student.user_id = user.id
            student.touch()
            await student.save()
            return

        user = User(
            email=email,
            password_hash=hash_password(password),
            first_name=student.first_name or "Student",
            last_name=student.last_name or "",
            phone=password,
            role_id=role_id,
            is_active=True,
            is_verified=True,
        )
        try:
            await user.insert()
        except DuplicateKeyError:
            # Made by another process in the meantime; the next sync links it.
            return
        student.user_id = user.id
        student.touch()
        await student.save()
        await self.audit.record(
            user_id=None,
            action="CREATE",
            entity_type="User",
            entity_id=str(user.id),
            changes={"student_id": str(student.id), "reason": "Student Portal login at Batch Confirmation"},
        )

    @staticmethod
    async def provision_for(email: str) -> None:
        """On a sign-in with an email that has no login: if a lead at Batch
        Confirmation has that email, enrols it now, which makes the login."""
        lead = await Lead.find_one(
            {
                "email": {"$regex": f"^{re.escape(email.strip())}$", "$options": "i"},
                "is_deleted": False,
                "reviewed": {"$ne": False},
                "status": LeadStatus.BATCH_CONFIRMATION,
            }
        )
        if lead is None:
            return
        # Imported here: the enrolment service pulls in the portal's modules,
        # which every sign-in has no need of.
        from app.services.student_enrollment_service import StudentEnrollmentService

        await StudentEnrollmentService().sync()

