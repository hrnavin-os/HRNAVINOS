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

# v2: a server where the first version stopped half-way runs it again; it
# only fills in what is missing.
DEMO_ACCOUNTS_MIGRATION = "demo_portal_accounts_v2"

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
    """The role of that name, created from its definition if the database
    has none. A deleted one is restored: role names stay unique among deleted
    roles too, so a new role of the same name can't be made beside it, and
    the portals are reached by this exact role name."""
    role = await Role.find_one({"name": name, "is_deleted": False})
    if role is not None:
        return role
    role = await Role.find_one({"name": name})
    if role is not None:
        role.restore()
        role.touch()
        await role.save()
        logger.warning("Restored the deleted %s role for the demo accounts.", name)
        return role
    codes = set(DEFAULT_ROLE_PERMISSIONS.get(name, []))
    permission_ids = [p.id for p in await Permission.find({}).to_list() if p.code in codes]
    role = Role(name=name, permission_ids=permission_ids)
    await role.insert()
    logger.info("Created the %s role for the demo accounts.", name)
    return role


async def _account(email: str, first_name: str, last_name: str, role_name: str, password_hash: str) -> User | None:
    """The demo login, created if the email is free. An account already on
    that email is left exactly as it is - and used for the demo profile only
    if it is live."""
    existing = await User.find_one({"email": email})
    if existing is not None:
        logger.info("Demo account %s already exists; left as it is.", email)
        return None if existing.is_deleted else existing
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
    logger.info("Created demo account %s (%s).", email, role_name)
    return user


async def _classroom(teacher: User | None, student: User | None) -> None:
    """The demo teacher's profile, the Demo Batch they teach with its two
    classes, and the demo student in it - each made only if missing, so a
    run that stopped half-way is finished by the next one."""
    today = local_today()
    tutor = None
    if teacher is not None:
        tutor = await Tutor.find_one({"user_id": teacher.id})
        if tutor is None:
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

    if student is not None and not await Student.find_one(
        {"$or": [{"user_id": student.id}, {"email": student.email}]}
    ):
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
    it creates anything. Each account is made on its own, so one that fails
    doesn't hold back the others; if anything failed, the claim is let go and
    the next start finishes the job."""
    migrations = User.get_motor_collection().database["migrations"]
    try:
        await migrations.insert_one({"_id": DEMO_ACCOUNTS_MIGRATION, "applied_at": utcnow()})
    except DuplicateKeyError:
        return False
    users: dict[str, User | None] = {}
    failed = False
    for email, first_name, last_name, role_name, password_hash in DEMO_USERS:
        try:
            users[role_name] = await _account(email, first_name, last_name, role_name, password_hash)
        except Exception:
            failed = True
            logger.exception("Couldn't create demo account %s.", email)
    try:
        await _classroom(users.get("Tutor"), users.get("Student"))
    except Exception:
        failed = True
        logger.exception("Couldn't set up the Demo Batch for the demo accounts.")
    if failed:
        await migrations.delete_one({"_id": DEMO_ACCOUNTS_MIGRATION})
        raise RuntimeError("Some demo accounts couldn't be set up; see the errors above.")
    return True
