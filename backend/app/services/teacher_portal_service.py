"""The Teacher portal behind a login: the batches a tutor teaches, with the
students in each, the classes scheduled for it and how many students came to
each class. Read-only - classes and attendance are still run by the
coordinators from the staff Student Portal.

A batch is the tutor's when Batch.tutor_id names their Tutor profile, which
is set from Batches.
"""
from app.models.batch import Batch
from app.models.class_session import ClassSession, SessionAttendance, resolve
from app.models.student import Student
from app.models.tutor import Tutor
from app.models.user import User
from app.schemas.student_account_schema import (
    TeacherBatch,
    TeacherClass,
    TeacherPortalResponse,
    TeacherStudent,
)
from app.services.class_attendance_service import local_today
from app.services.student_portal_service import _meet_url


class TeacherPortalService:
    async def view(self, user: User) -> TeacherPortalResponse:
        today = local_today()
        tutor = await Tutor.find_one({"user_id": user.id, "is_deleted": False})
        batches = (
            await Batch.find({"tutor_id": tutor.id, "is_deleted": False}).sort("-start_date", "+name").to_list()
            if tutor
            else []
        )
        batch_ids = [batch.id for batch in batches]
        students = (
            await Student.find({"batch_id": {"$in": batch_ids}, "is_deleted": False})
            .sort("+first_name", "+last_name")
            .to_list()
            if batch_ids
            else []
        )
        classes = (
            await ClassSession.find({"batch_id": {"$in": batch_ids}, "is_deleted": False})
            .sort("+sequence")
            .to_list()
            if batch_ids
            else []
        )
        rows = (
            {
                (row.session_id, row.student_id): row
                for row in await SessionAttendance.find(
                    {"session_id": {"$in": [session.id for session in classes]}}
                ).to_list()
            }
            if classes
            else {}
        )

        def present(session: ClassSession, student: Student) -> bool:
            attended, _ = resolve(rows.get((session.id, student.id)), held=session.held_on <= today)
            return bool(attended)

        def batch_view(batch: Batch) -> TeacherBatch:
            roster = [student for student in students if student.batch_id == batch.id]
            sessions = [session for session in classes if session.batch_id == batch.id]
            held = [session for session in sessions if session.held_on <= today]

            def student_view(student: Student) -> TeacherStudent:
                attended = sum(present(session, student) for session in held)
                return TeacherStudent(
                    id=student.id,
                    name=student.full_name,
                    student_code=student.student_code,
                    email=student.email,
                    phone=student.phone,
                    status=student.status,
                    classes_attended=attended,
                    attendance_percent=round(attended * 100 / len(held), 1) if held else None,
                )

            def class_view(session: ClassSession) -> TeacherClass:
                is_held = session.held_on <= today
                return TeacherClass(
                    id=session.id,
                    sequence=session.sequence,
                    title=session.title,
                    held_on=session.held_on,
                    start_time=session.start_time,
                    end_time=session.end_time,
                    meet_url=_meet_url(session.meeting_code),
                    has_recording=bool(session.recording_url),
                    held=is_held,
                    attended=sum(present(session, student) for student in roster) if is_held else None,
                )

            return TeacherBatch(
                id=batch.id,
                name=batch.name,
                schedule=batch.schedule,
                start_date=batch.start_date,
                end_date=batch.end_date,
                status=batch.status,
                students=[student_view(student) for student in roster],
                classes=[class_view(session) for session in sessions],
                classes_held=len(held),
            )

        return TeacherPortalResponse(
            name=user.full_name,
            email=user.email,
            phone=user.phone,
            specialization=tutor.specialization if tutor else None,
            bio=tutor.bio if tutor else None,
            joining_date=tutor.joining_date if tutor else None,
            tutor_status=tutor.status if tutor else None,
            has_profile=tutor is not None,
            today=today,
            batches=[batch_view(batch) for batch in batches],
        )
