"""The Teacher portal behind a login: the batches a tutor teaches, with the
students in each and the classes scheduled for it. Read-only - classes and
attendance are still run by the coordinators from the staff Student Portal.

A batch is the tutor's when Batch.tutor_id names their Tutor profile, which
is set from Batches.
"""
from app.models.batch import Batch
from app.models.class_session import ClassSession
from app.models.student import Student
from app.models.tutor import Tutor
from app.models.user import User
from app.schemas.student_account_schema import (
    TeacherBatch,
    TeacherClass,
    TeacherPortalResponse,
    TeacherStudent,
)
from app.services.student_portal_service import _meet_url


class TeacherPortalService:
    async def view(self, user: User) -> TeacherPortalResponse:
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
        return TeacherPortalResponse(
            name=user.full_name,
            email=user.email,
            specialization=tutor.specialization if tutor else None,
            has_profile=tutor is not None,
            batches=[
                TeacherBatch(
                    id=batch.id,
                    name=batch.name,
                    schedule=batch.schedule,
                    start_date=batch.start_date,
                    end_date=batch.end_date,
                    status=batch.status,
                    students=[
                        TeacherStudent(
                            id=student.id,
                            name=student.full_name,
                            student_code=student.student_code,
                            email=student.email,
                            phone=student.phone,
                            status=student.status,
                        )
                        for student in students
                        if student.batch_id == batch.id
                    ],
                    classes=[
                        TeacherClass(
                            id=session.id,
                            sequence=session.sequence,
                            title=session.title,
                            held_on=session.held_on,
                            start_time=session.start_time,
                            end_time=session.end_time,
                            meet_url=_meet_url(session.meeting_code),
                            has_recording=bool(session.recording_url),
                        )
                        for session in classes
                        if session.batch_id == batch.id
                    ],
                )
                for batch in batches
            ],
        )
