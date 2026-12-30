"""Demo logins for showing the Student and Teacher portals and the payment
approval loop: a student, a teacher, a Finance user and an Operation Coordinator.

They are real records, not a sandbox: the student buys and pays through the
same leads, Income Approvals and invoices as everybody else, so what they do
shows up on the real boards. The demo teacher teaches the "Demo Batch" the
demo student is placed in, with two classes scheduled. Once the accounts are
in place, the demo student buys a course and pays its first part, so a payment
is waiting on Finance's Awaiting Approval and the Operation Coordinators from the
start (seed_demo_payment).

Created once, at startup, recorded in the `migrations` collection. A demo
account somebody deletes afterwards stays deleted, and an email already in use
is left alone. Only the password hashes are kept here; the passwords
themselves were handed to the institute separately. Change them, or deactivate
the accounts from Users, once the demo is over.
"""
import logging
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from fastapi import UploadFile
from pymongo.errors import DuplicateKeyError

from app.database.base import utcnow
from app.models.batch import Batch
from app.models.class_session import ClassSession
from app.models.enums import BatchStatus, InstallmentPaymentMode, LeadStatus, StudentStatus, TutorStatus
from app.models.permission import Permission
from app.models.role import Role
from app.models.student import Student
from app.models.tutor import Tutor
from app.models.user import User
from app.permissions.role_definitions import DEFAULT_ROLE_PERMISSIONS
from app.schemas.student_account_schema import PurchaseRequest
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
        "demo.coordinator@hrnavinos.com", "Demo", "Coordinator", "Operation Coordinator",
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


# ---------- The demo payment, waiting on Finance and the Operation Coordinator ----------

# v2: a demo student whose earlier test order was already paid in full got no
# payment from v1. v2 starts a fresh order for them (see _restart_demo_order).
DEMO_PAYMENT_MIGRATION = "demo_portal_payment_v3"
DEMO_RESET_REASON = "Demo order closed so the demo student could start a fresh demo payment."
DEMO_TRANSACTION_ID = "DEMO-UPI-000001"
# 2 Shot where the course offers it, so after both approvals the demo student
# still has a second half to pay; Full otherwise.
DEMO_PAYMENT_OPTIONS = ("two_shot", "full")


def _font(size: int):
    from PIL import ImageFont

    try:
        return ImageFont.load_default(size=size)
    except (TypeError, OSError):  # Pillow before 10.1, or no FreeType
        return ImageFont.load_default()


def payment_screenshot(*, amount: Decimal, transaction_id: str, paid_on: date, course: str | None) -> bytes:
    """A PNG like the confirmation the student portal's dummy payment screen
    shows, standing in for the screenshot a student uploads. Marked as a demo
    on its face, so nobody takes it for real money."""
    from PIL import Image, ImageDraw

    width, height = 540, 760
    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, width, 300), fill="#ecfdf5")
    draw.ellipse((width // 2 - 56, 50, width // 2 + 56, 162), fill="#10b981")
    draw.line(
        [(width // 2 - 26, 108), (width // 2 - 6, 128), (width // 2 + 30, 88)], fill="#ffffff", width=12, joint="curve"
    )

    def centred(y: int, text: str, size: int, fill: str) -> None:
        font = _font(size)
        left, _, right, _ = draw.textbbox((0, 0), text, font=font)
        draw.text(((width - (right - left)) / 2, y), text, font=font, fill=fill)

    centred(186, "Payment Successful", 34, "#065f46")
    centred(240, f"Rs. {amount:,.2f}", 30, "#111827")

    rows = [
        ("Paid to", "HRNAVINOS"),
        ("Course", (course or "Course fee")[:30]),
        ("Mode", "UPI"),
        ("Transaction ID", transaction_id),
        ("Date", paid_on.strftime("%d %b %Y")),
        ("Status", "Success"),
    ]
    y = 340
    for label, value in rows:
        draw.text((48, y), label, font=_font(20), fill="#6b7280")
        font = _font(20)
        left, _, right, _ = draw.textbbox((0, 0), value, font=font)
        draw.text((width - 48 - (right - left), y), value, font=font, fill="#111827")
        draw.line([(48, y + 38), (width - 48, y + 38)], fill="#e5e7eb", width=1)
        y += 56
    centred(height - 60, "DEMO PAYMENT - no money was moved", 18, "#b45309")

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


async def _restart_demo_order(student: Student, service) -> None:
    """Closes the demo student's finished order so they can buy again: its
    lead is marked Lost, with the reason, and unlinked from the student. The
    lead itself is kept, with its payments and Finance's approval, so it stays
    on Approved Students as a record. Only ever done to the demo student."""
    lead = await service.payments.lead_of(student)
    if lead is not None:
        lead.status = LeadStatus.LOST
        lead.lost_reason = DEMO_RESET_REASON
        lead.lost_at = utcnow()
        lead.touch()
        await lead.save()
        await service.leads.audit.record(
            user_id=None,
            action="UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"status": LeadStatus.LOST, "reason": "demo_reset"},
        )
    student.lead_id = None
    student.purchase_lead_id = None
    student.touch()
    await student.save()
    logger.info("Closed the demo student's finished order %s for a fresh demo payment.", lead.id if lead else None)


async def _demo_payment() -> bool:
    """The demo student buys a course and pays its first part from their
    portal - through the portal's own purchase and payment calls, so the
    payment lands on Finance's Awaiting Approval and the Operation
    Coordinator's Invoice Approvals exactly as a real one does, and both are notified.

    A demo student with a payment already waiting on Finance is left alone:
    it is on Awaiting Approval already. One who owes the next part of their
    fee pays it. One whose order has nothing left to pay - an earlier test
    paid it in full - has that order closed and buys afresh."""
    from starlette.datastructures import Headers

    from app.services.student_account_service import StudentAccountService

    user = await User.find_one({"email": DEMO_USERS[0][0], "is_deleted": False})
    if user is None:
        logger.info("No demo student account; no demo payment made.")
        return False
    service = StudentAccountService()
    student = await Student.find_one({"user_id": user.id, "is_deleted": False})
    if student is None:
        logger.info("The demo student has no student record; no demo payment made.")
        return False

    page = await service.view(user)
    if not page.can_buy and page.next_payment is None:
        if page.payments is not None and Decimal(page.payments.awaiting_amount) > 0:
            logger.info("The demo student's payment is already waiting on Finance; no demo payment made.")
            return False
        await _restart_demo_order(student, service)
        page = await service.view(user)
    if page.can_buy:
        offer = None
        for option in DEMO_PAYMENT_OPTIONS:
            offer = next((course for course in page.courses if getattr(course, option) is not None), None)
            if offer is not None:
                break
        if offer is None:
            logger.warning("No course is on offer; no demo payment made.")
            return False
        page = await service.purchase(
            user,
            PurchaseRequest(
                course_code=offer.code,
                program_value=offer.programs[0].value,
                option=option,
                agree_terms=True,
                signed_name=student.full_name,
            ),
        )
    due = page.next_payment
    if due is None:
        logger.info("The demo student has nothing to pay right now; no demo payment made.")
        return False

    course = page.my_courses[0].program_name if page.my_courses else None
    screenshot = payment_screenshot(
        amount=Decimal(due.total), transaction_id=DEMO_TRANSACTION_ID, paid_on=local_today(), course=course
    )
    await service.pay(
        user,
        mode=InstallmentPaymentMode.UPI,
        transaction_id=DEMO_TRANSACTION_ID,
        file=UploadFile(
            file=BytesIO(screenshot),
            filename="payment-successful.png",
            headers=Headers({"content-type": "image/png"}),
        ),
    )
    logger.info("The demo student's %s of %s is waiting on Finance and the Operation Coordinator.", due.label, due.total)
    return True


async def seed_demo_payment() -> bool:
    """Makes the demo student's payment once, after the demo accounts exist.
    Claimed first like seed_demo_accounts; let go again if it fails, so the
    next start tries again."""
    migrations = User.get_motor_collection().database["migrations"]
    try:
        await migrations.insert_one({"_id": DEMO_PAYMENT_MIGRATION, "applied_at": utcnow()})
    except DuplicateKeyError:
        return False
    try:
        return await _demo_payment()
    except Exception:
        await migrations.delete_one({"_id": DEMO_PAYMENT_MIGRATION})
        raise
