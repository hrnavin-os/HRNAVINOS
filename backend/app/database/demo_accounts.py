"""Demo logins for showing the Student and Teacher portals and the payment
approval loop: a student, a teacher, a Finance user and an HR Coordinator.

They are real records, not a sandbox: the student buys and pays through the
same leads, Income Approvals and invoices as everybody else, so what they do
shows up on the real boards. The demo teacher teaches the "Demo Batch" the
demo student is placed in, with two classes scheduled.

Created once, at startup, recorded in the `migrations` collection. A demo
account somebody deletes afterwards stays deleted, and an email already in use
is left alone. Only the password hashes are kept here; the passwords
themselves were handed to the institute separately. Change them, or deactivate
the accounts from Users, once the demo is over.
"""
import logging
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from app.database.base import utcnow
from app.models.batch import Batch
from app.models.class_session import ClassSession
from app.models.enums import BatchStatus, StudentStatus, TutorStatus
from app.models.permission import Permission
from app.models.role import Role
from app.models.student import Student
from app.models.tutor import Tutor
from app.models.user import User
from app.permissions.role_definitions import DEFAULT_ROLE_PERMISSIONS
from app.services.class_attendance_service import local_today

logger = logging.getLogger(__name__)

DEMO_ACCOUNTS_MIGRATION = "demo_portal_accounts"

DEMO_BATCH = "Demo Batch"
DEMO_STUDENT_PHONE = "9000000101"

# (email, first name, last name, role, bcrypt hash of the password)
DEMO_USERS = [
    (
        "demo.student@hrnavinos.com", "Demo", "Student", "Student",
        "$2b$12$rlQL/mGq0BeQZhCuQYv.JeqTLwYcC6T36H5s1y6lsw9OghYj0h0EK",
    ),
    (
        "demo.teacher@hrnavinos.com", "Demo", "Teacher", "Tutor",
        "$2b$12$WJjxyJ0wpEOh4Z8sHmhSxODc9yilaJMvegKVhdhFxN1G.4xU.MUHK",
    ),
    (
        "demo.finance@hrnavinos.com", "Demo", "Finance", "Finance",
        "$2b$12$eJv64URqgRxyPJc2ePf09.pCBeUXUrHVIyiExasJw2Ny2a7FNapfO",
    ),
    (
        "demo.coordinator@hrnavinos.com", "Demo", "Coordinator", "HR Coordinator",
        "$2b$12$TVMwnMTbcS9yJI5gUej5meO1QuzNxH780i5N4qlHXVnTTmgoUCRJ2",
    ),
]

DEMO_CLASSES = [
    (1, "Orientation: Introduction to HR Recruitment", 1),
    (2, "Sourcing and Screening Candidates", 3),
]


async def _role(name: str) -> Role:
    """The live role of that name, created from its definition if the
    database has none - a role deleted on purpose is not brought back."""
    role = await Role.find_one({"name": name, "is_deleted": False})
    if role is not None:
        return role
    codes = set(DEFAULT_ROLE_PERMISSIONS.get(name, []))
    permission_ids = [p.id for p in await Permission.find({}).to_list() if p.code in codes]
    role = Role(name=name, permission_ids=permission_ids)
    await role.insert()
    logger.info("Created the %s role for the demo accounts.", name)
    return role


async def _create_accounts() -> dict[str, User]:
    created: dict[str, User] = {}
    for email, first_name, last_name, role_name, password_hash in DEMO_USERS:
        if await User.find_one({"email": email}):
            logger.info("Demo account %s already exists; left as it is.", email)
            continue
        role = await _role(role_name)
        user = User(
            email=email,
            password_hash=password_hash,
            first_name=first_name,
            last_name=last_name,
            phone=DEMO_STUDENT_PHONE if role_name == "Student" else None,
            role_id=role.id,
            is_active=True,
            is_verified=True,
        )
        await user.insert()
        created[role_name] = user
        logger.info("Created demo account %s (%s).", email, role_name)
    return created


async def _create_classroom(teacher: User | None, student: User | None) -> None:
    today = local_today()
    tutor = None
    if teacher is not None:
        tutor = Tutor(
            user_id=teacher.id,
            specialization="HR Recruitment",
            bio="Demo teacher account for the Teacher portal.",
            joining_date=today,
            status=TutorStatus.ACTIVE,
        )
        await tutor.insert()

    batch = await Batch.find_one({"lead_batch": DEMO_BATCH, "is_deleted": False})
    if batch is None:
        batch = Batch(
            name=DEMO_BATCH,
            lead_batch=DEMO_BATCH,
            tutor_id=tutor.id if tutor else None,
            start_date=today,
            end_date=today + timedelta(weeks=6),
            schedule="Mon - Fri, 7:00 PM",
            status=BatchStatus.ONGOING,
        )
        await batch.insert()
        for sequence, title, days_ahead in DEMO_CLASSES:
            await ClassSession(
                batch_id=batch.id,
                sequence=sequence,
                title=title,
                held_on=today + timedelta(days=days_ahead),
                start_time="19:00",
                end_time="20:30",
            ).insert()
    elif tutor is not None and batch.tutor_id is None:
        batch.tutor_id = tutor.id
        batch.touch()
        await batch.save()

    if student is not None and not await Student.find_one({"email": student.email}):
        await Student(
            user_id=student.id,
            first_name=student.first_name,
            last_name=student.last_name,
            email=student.email,
            phone=student.phone,
            batch_id=batch.id,
            admission_date=today,
            status=StudentStatus.ACTIVE,
        ).insert()


async def seed_demo_accounts() -> bool:
    """Creates the demo accounts once. Every worker runs the startup
    backfills, so the marker is claimed first and only the worker that wins
    it creates anything; if creating fails, the claim is let go so the next
    boot tries again."""
    migrations = User.get_motor_collection().database["migrations"]
    try:
        await migrations.insert_one({"_id": DEMO_ACCOUNTS_MIGRATION, "applied_at": utcnow()})
    except DuplicateKeyError:
        return False
    try:
        created = await _create_accounts()
        await _create_classroom(created.get("Tutor"), created.get("Student"))
    except Exception:
        await migrations.delete_one({"_id": DEMO_ACCOUNTS_MIGRATION})
        raise
    return True
