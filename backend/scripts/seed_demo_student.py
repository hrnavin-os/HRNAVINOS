"""Demo Student Portal: one demo student in a demo batch, with classes, and
their private link - for showing the portal without using a real student.

Idempotent: running it again keeps the same student, batch, classes and link
and just prints the link. Nothing here touches a lead or a real student.

- The student carries no lead_id, so the portal's enrolment sync
  (StudentEnrollmentService) leaves them alone: it only enrols, moves and
  drops students that came from a lead.
- The batch carries no lead_batch, so it is a hand-made batch the leads
  boards know nothing about.

Usage (from backend/, with the same .env the app uses):
    python scripts/seed_demo_student.py            # create, or print the link
    python scripts/seed_demo_student.py --reset    # unsign the terms, new link
    python scripts/seed_demo_student.py --remove   # take the demo away again

Options for the classes:
    --meet-code abc-defg-hij   Meet code for the upcoming classes
    --recording-url https://...  recording for the classes already held
"""
import argparse
import asyncio
import secrets
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config.settings import settings  # noqa: E402
from app.database.base import utcnow  # noqa: E402
from app.database.mongo import close_mongo_connection, connect_to_mongo  # noqa: E402
from app.models.batch import Batch  # noqa: E402
from app.models.class_session import ClassSession, SessionAttendance  # noqa: E402
from app.models.course import Course  # noqa: E402
from app.models.enums import BatchStatus, StudentStatus  # noqa: E402
from app.models.student import Student  # noqa: E402
from app.models.terms_document import TermsDocument  # noqa: E402
from app.services.class_attendance_service import local_today, parse_drive_file_id  # noqa: E402
from app.services.meet_attendance_service import normalize_meeting_code  # noqa: E402
from app.services.student_portal_service import portal_path  # noqa: E402

DEMO_BATCH_NAME = "Demo Batch"
# example.com never delivers mail, so nothing the app sends this student
# reaches a real inbox.
DEMO_EMAIL = "demo.student@example.com"
DEMO_PHONE = "9000000000"

DEFAULT_MEET_CODE = "abc-defg-hij"
DEFAULT_RECORDING_URL = "https://drive.google.com/file/d/DEMO_RECORDING/view"

# (sequence, title, days from today, start, end). Two held already, so there
# are recordings to open; today's, so there is a live Meet link; one ahead.
DEMO_CLASSES = [
    (1, "Orientation & Course Overview", -7, "19:00", "20:00"),
    (2, "Fundamentals - Part 1", -3, "19:00", "20:00"),
    (3, "Fundamentals - Part 2", 0, "19:00", "20:00"),
    (4, "Hands-on Practice", 4, "19:00", "20:00"),
]


async def _demo_batch() -> Batch:
    batch = await Batch.find_one({"name": DEMO_BATCH_NAME, "lead_batch": None, "is_deleted": False})
    if batch:
        return batch
    # Any active course, so the student's page shows a course name as a real
    # one does. None is fine too: the page simply leaves the course out.
    course = await Course.find_one({"is_active": True, "is_deleted": False})
    today = local_today()
    batch = Batch(
        name=DEMO_BATCH_NAME,
        course_id=course.id if course else None,
        start_date=today - timedelta(days=7),
        end_date=today + timedelta(days=60),
        schedule="Mon / Wed / Fri, 7:00 PM - 8:00 PM",
        status=BatchStatus.ONGOING,
    )
    await batch.insert()
    print(f"Created batch: {batch.name}")
    return batch


async def _demo_student(batch: Batch) -> Student:
    student = await Student.find_one({"email": DEMO_EMAIL})
    if student:
        changed = False
        if student.is_deleted:
            student.restore()
            changed = True
        if student.batch_id != batch.id or student.course_id != batch.course_id:
            student.batch_id, student.course_id = batch.id, batch.course_id
            changed = True
        if student.status != StudentStatus.ACTIVE:
            student.status = StudentStatus.ACTIVE
            changed = True
        if changed:
            await student.save()
        return student
    student = Student(
        first_name="Demo",
        last_name="Student",
        email=DEMO_EMAIL,
        phone=DEMO_PHONE,
        course_id=batch.course_id,
        batch_id=batch.id,
        admission_date=local_today() - timedelta(days=7),
        status=StudentStatus.ACTIVE,
    )
    await student.insert()
    print(f"Created student: {student.full_name} <{DEMO_EMAIL}>")
    return student


async def _demo_classes(batch: Batch, *, meet_code: str | None, recording_url: str) -> None:
    existing = {
        session.sequence
        for session in await ClassSession.find({"batch_id": batch.id, "is_deleted": False}).to_list()
    }
    today = local_today()
    created = 0
    for sequence, title, offset, start, end in DEMO_CLASSES:
        if sequence in existing:
            continue
        held_on = today + timedelta(days=offset)
        held = offset < 0
        await ClassSession(
            batch_id=batch.id,
            sequence=sequence,
            title=title,
            held_on=held_on,
            start_time=start,
            end_time=end,
            meeting_code=meet_code,
            recording_url=recording_url if held else None,
            recording_file_id=parse_drive_file_id(recording_url) if held else None,
        ).insert()
        created += 1
    if created:
        print(f"Created {created} class(es) in {batch.name}.")


async def _issue_link(student: Student, *, regenerate: bool) -> None:
    if student.portal_token and not regenerate:
        return
    student.portal_token = secrets.token_urlsafe(18)
    await student.save()


async def setup(*, meet_code: str | None, recording_url: str) -> None:
    batch = await _demo_batch()
    student = await _demo_student(batch)
    await _demo_classes(batch, meet_code=meet_code, recording_url=recording_url)
    await _issue_link(student, regenerate=False)
    _print_link(student)


async def reset() -> None:
    """Back to a first visit: terms unsigned, recordings unwatched, and a new
    link so any copy handed out at the last demo stops working."""
    student = await Student.find_one({"email": DEMO_EMAIL, "is_deleted": False})
    if not student:
        print("No demo student yet - run without --reset first.")
        return
    student.terms = None
    await student.save()
    await SessionAttendance.find({"student_id": student.id}).delete()
    await _issue_link(student, regenerate=True)
    print("Demo reset: terms unsigned, attendance cleared, new link issued.")
    _print_link(student)


async def remove() -> None:
    """Soft-deletes the demo student, batch and classes, the way the app
    deletes. The student's link stops working at once."""
    student = await Student.find_one({"email": DEMO_EMAIL, "is_deleted": False})
    batch = await Batch.find_one({"name": DEMO_BATCH_NAME, "lead_batch": None, "is_deleted": False})
    if student:
        await SessionAttendance.find({"student_id": student.id}).delete()
        student.portal_token = None
        student.soft_delete(reason="Demo Student Portal removed")
        await student.save()
    if batch:
        for session in await ClassSession.find({"batch_id": batch.id, "is_deleted": False}).to_list():
            session.soft_delete(reason="Demo Student Portal removed")
            await session.save()
        batch.soft_delete(reason="Demo Student Portal removed")
        await batch.save()
    print("Demo removed." if student or batch else "Nothing to remove.")


def _print_link(student: Student) -> None:
    url = f"{settings.FRONTEND_URL.rstrip('/')}{portal_path(student)}"
    print()
    print("Demo student's portal link (open it in a private/incognito window):")
    print(f"  {url}")
    print()
    print("Signed in?  Terms:", "signed" if student.terms else "not signed yet - the link opens on the terms")


async def _warn_if_no_terms() -> None:
    document = await TermsDocument.find_one({})
    if not document or not document.body.strip():
        print(
            "Note: the Terms & Conditions text is empty, so the terms page will have no wording. "
            "Add it in the ERP before the demo."
        )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--reset", action="store_true", help="unsign the terms, clear attendance, issue a new link")
    action.add_argument("--remove", action="store_true", help="delete the demo student, batch and classes")
    parser.add_argument("--meet-code", default=DEFAULT_MEET_CODE, help="Google Meet code for the classes")
    parser.add_argument("--recording-url", default=DEFAULT_RECORDING_URL, help="recording link for held classes")
    args = parser.parse_args()

    if not args.recording_url.startswith("https://"):
        parser.error("--recording-url has to start with https://")
    meet_code = normalize_meeting_code(args.meet_code) if args.meet_code else None
    if args.meet_code and not meet_code:
        parser.error("--meet-code doesn't look like a Meet code (abc-defg-hij)")

    await connect_to_mongo()
    try:
        if args.remove:
            await remove()
        elif args.reset:
            await reset()
        else:
            await setup(meet_code=meet_code, recording_url=args.recording_url)
            await _warn_if_no_terms()
        # Stamped so the change is easy to tell apart in the database.
        print(f"Done at {utcnow():%Y-%m-%d %H:%M} UTC.")
    finally:
        await close_mongo_connection()


if __name__ == "__main__":
    asyncio.run(main())
