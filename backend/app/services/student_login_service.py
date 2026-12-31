"""Student Portal logins for the students at Batch Confirmation, and for
those whose lead carries the payment remark Onboarded.

Every lead that reaches Batch Confirmation is enrolled as a student (see
StudentEnrollmentService). This gives each of those students a login of their
own: their email is the user ID and their mobile number - the 10 digits,
without +91 or spaces - is the password for the first sign-in. The portal then
asks for a password of their own before it opens, and the mobile number stops
working from then on.

Only students enrolled from a lead at Batch Confirmation get one made here.
A login already linked to a student is left exactly as it is, so a student
who has changed their password keeps it.

An Onboarded lead not yet at Batch Confirmation has no enrolled student, so
one is made for it the way a course bought from the portal makes one: a
student with no batch, holding the lead as `purchase_lead_id`. When the lead
reaches Batch Confirmation the enrolment sync finds that student by email and
enrols it - the same record, login and all.

Made at enrolment, and again on the first sign-in attempt with an email that
has no login yet: a lead can reach the stage from many places, and the student
must not have to wait for somebody to open the Student Portal before they can
sign in.
"""
import logging
import re
import uuid

from pymongo.errors import DuplicateKeyError

from app.core.security import hash_password, verify_password
from app.exceptions.base import BadRequestError
from app.models.enums import LeadStatus, PaymentCallRemark, StudentStatus
from app.models.lead import Lead
from app.models.role import Role
from app.models.student import Student
from app.models.user import User
from app.repositories.role_repository import RoleRepository
from app.schemas.auth_schema import TemporaryPasswordResponse
from app.schemas.student_portal_schema import PortalLoginStatus
from app.services.audit_service import AuditService
from app.utils.phone import normalize_phone

logger = logging.getLogger(__name__)

STUDENT_ROLE = "Student"
STAFF_ON_STUDENT_PAGE = "This sign-in page is for students. Staff, please sign in at /login."

# The leads whose student may sign in: at Batch Confirmation, or carrying the
# payment remark Onboarded and not marked Lost.
ELIGIBLE_LEADS = {
    "is_deleted": False,
    "reviewed": {"$ne": False},
    "$or": [
        {"status": LeadStatus.BATCH_CONFIRMATION},
        {"payment_call_remarks": PaymentCallRemark.ONBOARDED, "status": {"$ne": LeadStatus.LOST}},
    ],
}


def is_onboarded(lead: Lead) -> bool:
    """Onboarded on the Foundation board, short of Batch Confirmation and not
    Lost: a lead whose login is made outside the enrolment sync."""
    return (
        lead.payment_call_remarks == PaymentCallRemark.ONBOARDED
        and lead.status not in (LeadStatus.BATCH_CONFIRMATION, LeadStatus.LOST)
        and not lead.is_deleted
        and lead.reviewed is not False
    )


def _email_match(email: str) -> dict:
    return {"$regex": rf"^\s*{re.escape(email.strip())}\s*$", "$options": "i"}


async def lead_of_student(student: Student) -> Lead | None:
    """The lead a student's login follows: the one they were enrolled from,
    or failing that the Onboarded one their record was made for."""
    for lead_id in (student.lead_id, student.purchase_lead_id):
        if lead_id is None:
            continue
        lead = await Lead.get(lead_id)
        if lead is not None and not lead.is_deleted:
            return lead
    return None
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


async def is_mobile_password(user: User, password: str) -> bool:
    """Whether a student signed in with a mobile number: nothing but digits
    and the marks a number is written with. No password a student chooses can
    look like that, since it must have a capital letter."""
    typed = normalize_phone(password)
    return bool(
        typed and len(typed) == 10 and not any(c.isalpha() for c in password) and await is_student_account(user)
    )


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

    async def ensure_onboarded(self, lead: Lead) -> Student | None:
        """Gives the student on an Onboarded lead a login: finds their
        student record, or makes one with no batch, then makes the login or
        keeps it on the lead's email and mobile number. Returns the student,
        or None when there is nobody to give one to yet."""
        if not is_onboarded(lead):
            return None
        role = await self.roles.get_by_name(STUDENT_ROLE)
        if role is None:
            logger.warning("No %s role, so no Student Portal login was made.", STUDENT_ROLE)
            return None
        try:
            student = await self._onboarded_student(lead)
            if student is None:
                return None
            user = await User.get(student.user_id) if student.user_id else None
            if user is None:
                await self._make_login(student, lead, role.id)
            else:
                await self._keep_in_step(user, lead, role.id)
            return await Student.get(student.id) or student
        except Exception:
            logger.exception("Couldn't make a Student Portal login for onboarded lead %s.", lead.id)
            return None

    async def _onboarded_student(self, lead: Lead) -> Student | None:
        student = await Student.find_one(
            {"$or": [{"lead_id": lead.id}, {"purchase_lead_id": lead.id}], "is_deleted": False}
        )
        if student is not None:
            return student
        email = (lead.email or "").strip().lower() or None
        if not email or not normalize_phone(lead.phone):
            return None
        # A student on record already by this email - a rejoiner from an
        # earlier batch: this lead becomes their new order, as a course bought
        # from the portal would. A removed record holds the email, and stays
        # removed.
        other = await Student.find_one({"email": email})
        if other is not None:
            if other.is_deleted:
                return None
            if other.purchase_lead_id is None:
                other.purchase_lead_id = lead.id
                other.touch()
                await other.save()
            return other

        # Imported here: the attendance module pulls in the Meet sync, which a
        # sign-in has no need of.
        from app.services.class_attendance_service import local_today

        parts = lead.name.strip().split(maxsplit=1)
        student = Student(
            first_name=(parts[0] if parts else "Student")[:100],
            last_name=(parts[1] if len(parts) > 1 else "")[:100],
            email=email,
            phone=lead.phone,
            admission_date=local_today(),
            status=StudentStatus.ACTIVE,
            purchase_lead_id=lead.id,
        )
        try:
            await student.insert()
        except DuplicateKeyError:
            return await Student.find_one({"email": email, "is_deleted": False})
        await self.audit.record(
            user_id=None,
            action="CREATE",
            entity_type="Student",
            entity_id=str(student.id),
            changes={"purchase_lead_id": str(lead.id), "reason": "Student Portal login for an Onboarded lead"},
        )
        return student

    async def status_for_lead(self, lead: Lead) -> PortalLoginStatus:
        """The login of the student on this lead, for the lead's Credentials
        tab. Makes it first for an Onboarded lead, so what staff see is what
        the student meets when they sign in."""
        if is_onboarded(lead):
            await self.ensure_onboarded(lead)
        student = await Student.find_one(
            {"$or": [{"lead_id": lead.id}, {"purchase_lead_id": lead.id}], "is_deleted": False}
        )
        if student is None:
            if lead.status == LeadStatus.BATCH_CONFIRMATION:
                note = "Not made yet. It is made the next time the student signs in."
            elif is_onboarded(lead):
                note = "Not made yet. The lead needs an email and a mobile number."
            else:
                note = "Not active yet. The login is made once the lead is Onboarded or reaches Batch Confirmation."
            return PortalLoginStatus(state="none", note=note)
        return await self.status(student)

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
        lead = await lead_of_student(student)
        if lead is not None and lead.status == LeadStatus.BATCH_CONFIRMATION and student.lead_id == lead.id:
            await self.ensure_logins([lead])
            student = await Student.get(student.id) or student
        elif lead is not None and is_onboarded(lead):
            student = await self.ensure_onboarded(lead) or student

        user = await User.get(student.user_id) if student.user_id else None
        if user is not None and not user.is_deleted:
            mobile = normalize_phone(lead.phone) if lead else None
            return PortalLoginStatus(
                state="closed" if await is_lost(student) else "active" if user.is_active else "none",
                email=user.email,
                password_is_mobile=bool(mobile and user.password_hash and verify_password(mobile, user.password_hash)),
                password_is_temporary=user.mobile_password_off and user.must_change_password,
                note=None if user.is_active else "The login has been deactivated.",
            )
        return PortalLoginStatus(state="none", note=await self._why_none(student, lead))

    async def temporary_password_for_lead(self, lead: Lead, *, actor_id: uuid.UUID) -> TemporaryPasswordResponse:
        """A random password for the student on this lead - for one who has
        forgotten theirs, or before the first sign-in so the mobile number
        never opens the account."""
        # Makes the login first, where the lead is due one: at Batch
        # Confirmation that is the enrolment, as on a first sign-in.
        if lead.email:
            await self.provision_for(lead.email)
        if (await self.status_for_lead(lead)).state != "active":
            raise BadRequestError("This student has no working login to give a password for.")
        student = await Student.find_one(
            {"$or": [{"lead_id": lead.id}, {"purchase_lead_id": lead.id}], "is_deleted": False}
        )
        user = await User.get(student.user_id)
        from app.services.auth_service import AuthService

        return await AuthService().give_temporary_password(user, actor_id=actor_id)

    async def _why_none(self, student: Student, lead: Lead | None) -> str:
        if lead is None or lead.is_deleted:
            return "Not enrolled from a lead, so no login is made for them."
        if lead.status != LeadStatus.BATCH_CONFIRMATION and not is_onboarded(lead):
            return "Their lead is neither Onboarded nor at Batch Confirmation."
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
        and by the student record linked to the login. Never once they have a
        password of their own, or a temporary one from staff."""
        if user.mobile_password_off:
            return False
        typed = normalize_phone(password)
        if not typed or len(typed) != 10 or not await is_student_account(user):
            return False
        leads = await Lead.find({"$and": [ELIGIBLE_LEADS, {"email": _email_match(email)}]}).to_list()
        student = await Student.find_one({"user_id": user.id, "is_deleted": False})
        if student is not None:
            for lead_id in (student.lead_id, student.purchase_lead_id):
                if lead_id is None:
                    continue
                lead = await Lead.find_one({"$and": [ELIGIBLE_LEADS, {"_id": lead_id}]})
                if lead is not None:
                    leads.append(lead)
        return any(normalize_phone(lead.phone) == typed for lead in leads)

    @staticmethod
    async def provision_for(email: str) -> None:
        """On a sign-in that found no login, or a student's login whose
        password didn't match: if a lead at Batch Confirmation has that email,
        enrols it now, which makes the login or brings it up to date. Failing
        that, an Onboarded lead with that email gets its login made."""
        lead = await Lead.find_one(
            {
                "email": _email_match(email),
                "is_deleted": False,
                "reviewed": {"$ne": False},
                "status": LeadStatus.BATCH_CONFIRMATION,
            }
        )
        if lead is None:
            onboarded = await Lead.find_one({"$and": [ELIGIBLE_LEADS, {"email": _email_match(email)}]})
            if onboarded is not None:
                await StudentLoginService().ensure_onboarded(onboarded)
            return
        # Imported here: the enrolment service pulls in the portal's modules,
        # which every sign-in has no need of.
        from app.services.student_enrollment_service import StudentEnrollmentService

        await StudentEnrollmentService().sync()

