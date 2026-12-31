"""How far one student has got with their course.

Their own figure, not the batch's: the classes they attended and the recorded
lessons they completed, out of all there are. Counting the classes the batch
had held instead put every student at 100% the day the last one was held,
whether or not they had come to any. The student's portal and the staff's
Onboarded Students page both read this, so they show the same.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.models.batch import Batch
from app.models.class_session import ClassSession, SessionAttendance, resolve
from app.models.program import Program
from app.models.student import Student
from app.services.class_attendance_service import local_today


def percent(part: Decimal | int, whole: Decimal | int) -> Decimal:
    if not whole:
        return Decimal(0)
    return (Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.01"))


@dataclass
class StudentProgress:
    classes_total: int = 0
    classes_held: int = 0
    classes_attended: int = 0
    lessons_total: int = 0
    lessons_completed: int = 0

    @property
    def percent(self) -> Decimal:
        return percent(self.classes_attended + self.lessons_completed, self.classes_total + self.lessons_total)

    @property
    def attendance_percent(self) -> Decimal | None:
        """Of the classes held so far; None before the first."""
        return percent(self.classes_attended, self.classes_held) if self.classes_held else None


async def progress_of(student: Student | None, batch: Batch | None, program: Program | None) -> StudentProgress:
    progress = StudentProgress()
    if program is not None:
        done = set(student.completed_lessons) if student else set()
        lessons = [lesson for module in program.course.modules for lesson in module.lessons if lesson.is_published]
        progress.lessons_total = len(lessons)
        progress.lessons_completed = sum(1 for lesson in lessons if lesson.id in done)
    if batch is None:
        return progress

    sessions = await ClassSession.find({"batch_id": batch.id, "is_deleted": False}).to_list()
    today = local_today()
    held = [session for session in sessions if session.held_on <= today]
    progress.classes_total = len(sessions)
    progress.classes_held = len(held)
    if student is not None and held:
        rows = {
            row.session_id: row
            for row in await SessionAttendance.find(
                {"student_id": student.id, "session_id": {"$in": [session.id for session in held]}, "is_deleted": False}
            ).to_list()
        }
        progress.classes_attended = sum(1 for session in held if resolve(rows.get(session.id), held=True)[0])
    return progress


def midnight_today() -> datetime:
    """Today, as a `date` field is stored and queried."""
    return datetime.combine(local_today(), datetime.min.time())
