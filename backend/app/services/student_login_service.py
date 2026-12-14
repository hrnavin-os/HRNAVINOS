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

from app.core.security import hash_password, verify_password
from app.models.enums import LeadStatus
from app.models.lead import Lead
from app.models.role import Role
from app.models.student import Student
from app.models.user import User
from app.repositories.role_repository import RoleRepository
from app.schemas.student_portal_schema import PortalLoginStatus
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


async def is_student_account(user: User) -> bool:
    """Whether this is a student's login: one with the Student role, or one a
    student record is linked to. Never a member of staff's."""
    if user.role_id is not None:
        role = await Role.get(user.role_id)
        if role is not None and role.name == STUDENT_ROLE:
            return True
    return await Student.find_one({"user_id": user.id, "is_deleted": False}) is not None


async def is_login_closed(user: User) -> bool:
    """Whether this login belongs to a student whose lead was marked Lost."""
    return await is_lost(await Student.find_one({"user_id": user.id, "is_deleted": False}))


class StudentLoginService:
    def __init__(self) -> None:
        self.roles = RoleRepository()
        self.audit = AuditService()

    async def ensure_logins(self, leads: list[Lead]) -> None:
        """Gives each student enrolled from one of these leads a login, if
        they have none, and keeps an existing one on the lead's current email
        and mobile number. Leads not at Batch Confirmation are passed over."""
        at_stage = {lead.id: lead for lead in leads if lead.status == LeadStatus.BATCH_CONFIRMATION}
        if not at_stage:
            return
        students = await Student.find({"lead_id": {"$in": list(at_stage)}, "is_deleted": False}).to_list()
        if not students:
            return
        role = await self.roles.get_by_name(STUDENT_ROLE)
        if role is None:
            logger.warning("No %s role, so no Student Portal logins were made.", STUDENT_ROLE)
            return
        linked = [student.user_id for student in students if student.user_id is not None]
        users = {user.id: user for user in await User.find({"_id": {"$in": linked}}).to_list()} if linked else {}
        for student in students:
            lead = at_stage[student.lead_id]
            try:
                if student.user_id is None:
                    await self._make_login(student, lead, role.id)
                elif (user := users.get(student.user_id)) is not None:
                    await self._keep_in_step(user, lead, role.id)
            except Exception:
                logger.exception("Couldn't make a Student Portal login for student %s.", student.id)

    @staticmethod
    def _credentials(student: Student, lead: Lead) -> tuple[str | None, str | None]:
        """(email, password) from the lead as it stands now: the lead is where
        staff correct a student's details, and the student record keeps the
        email it was enrolled with."""
        email = (lead.email or student.email or "").strip().lower() or None
        return email, normalize_phone(lead.phone or student.phone)

    async def _make_login(self, student: Student, lead: Lead, role_id) -> None:
        email, password = self._credentials(student, lead)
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

    async def _keep_in_step(self, user: User, lead: Lead, role_id) -> None:
        """Follows a change of email or mobile number on the lead. The password
        follows the mobile number only while it is still the old number - a
        student who chose a password of their own keeps it."""
        if user.is_deleted or user.role_id != role_id:
            return
        email = (lead.email or "").strip().lower() or None
        password = normalize_phone(lead.phone)
        changes: dict = {}
        if email and email != user.email and await User.find_one({"email": email}) is None:
            changes["email"] = email
        old = normalize_phone(user.phone)
        if password and password != old and old and verify_password(old, user.password_hash):
            changes["password_hash"] = hash_password(password)
            changes["phone"] = password
        if not changes:
            return
        for field, value in changes.items():
            setattr(user, field, value)
        user.touch()
        await user.save()
        await self.audit.record(
            user_id=None,
            action="UPDATE",
            entity_type="User",
            entity_id=str(user.id),
            changes={field: "updated" if field == "password_hash" else value for field, value in changes.items()},
        )

    async def status(self, student: Student) -> PortalLoginStatus:
        """The student's login as staff see it - and, when there is none, why.
        Brings the login up to date with the lead first, so what is shown is
        what the student meets when they sign in."""
        lead = await Lead.get(student.lead_id) if student.lead_id else None
        if lead is not None and not lead.is_deleted and lead.status == LeadStatus.BATCH_CONFIRMATION:
            await self.ensure_logins([lead])
            student = await Student.get(student.id) or student

        user = await User.get(student.user_id) if student.user_id else None
        if user is not None and not user.is_deleted:
            mobile = normalize_phone(lead.phone) if lead else None
            return PortalLoginStatus(
                state="closed" if await is_lost(student) else "active" if user.is_active else "none",
                email=user.email,
                password_is_mobile=bool(mobile and user.password_hash and verify_password(mobile, user.password_hash)),
                note=None if user.is_active else "The login has been deactivated.",
            )
        return PortalLoginStatus(state="none", note=await self._why_none(student, lead))

    async def _why_none(self, student: Student, lead: Lead | None) -> str:
        if lead is None or lead.is_deleted:
            return "Not enrolled from a lead, so no login is made for them."
        if lead.status != LeadStatus.BATCH_CONFIRMATION:
            return "Their lead is not at Batch Confirmation."
        if lead.reviewed is False:
            return "Their lead has not been reviewed yet."
        email, password = self._credentials(student, lead)
        if not email:
            return "Their lead has no email. Add one to make the login."
        if not password:
            return "Their lead has no mobile number. Add one to make the login."
        if student.is_deleted:
            return "The student was removed from the Student Portal."
        other = await User.find_one({"email": email})
        if other is not None:
            if other.is_deleted:
                return f"{email} belongs to a deleted account. Restore or rename it to free the email."
            role = await self.roles.get_by_id(other.role_id, include_deleted=True) if other.role_id else None
            if role is None or role.name != STUDENT_ROLE:
                return f"{email} already belongs to a {role.name if role else 'staff'} account."
            return f"{email} already belongs to another student's login."
        if await self.roles.get_by_name(STUDENT_ROLE) is None:
            return "There is no Student role. Create it to make student logins."
        return "Not made yet. It is made the next time the student signs in."

    @staticmethod
    async def mobile_opens(user: User, email: str, password: str) -> bool:
        """Whether this password is the mobile number on the student's lead at
        Batch Confirmation - in any shape, +91, spaces or a leading 0 - for a
        student's own login. The leads are found by the email signed in with
        and by the student record linked to the login."""
        typed = normalize_phone(password)
        if not typed or len(typed) != 10 or not await is_student_account(user):
            return False
        at_stage = {"is_deleted": False, "reviewed": {"$ne": False}, "status": LeadStatus.BATCH_CONFIRMATION}
        leads = await Lead.find(
            {**at_stage, "email": {"$regex": rf"^\s*{re.escape(email.strip())}\s*$", "$options": "i"}}
        ).to_list()
        student = await Student.find_one({"user_id": user.id, "is_deleted": False})
        if student is not None and student.lead_id is not None:
            lead = await Lead.find_one({**at_stage, "_id": student.lead_id})
            if lead is not None:
                leads.append(lead)
        return any(normalize_phone(lead.phone) == typed for lead in leads)

    @staticmethod
    async def provision_for(email: str) -> None:
        """On a sign-in that found no login, or a student's login whose
        password didn't match: if a lead at Batch Confirmation has that email,
        enrols it now, which makes the login or brings it up to date."""
        lead = await Lead.find_one(
            {
                "email": {"$regex": rf"^\s*{re.escape(email.strip())}\s*$", "$options": "i"},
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

