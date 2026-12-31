"""The Attendance Coordinator's Onboarded Students: every Foundation lead
whose payment remark is Onboarded and that isn't Lost, with a read-only popup
of the student's details, course, fees and course progress.

Listed by lead rather than by student record, because an Onboarded lead short
of Batch Confirmation may have no student record yet (one is only made when
they first sign in - see student_login_service). Whatever the student record
adds - the batch, the profile, the portal login - is read from it when there
is one.

Nothing here writes. The fees are the lead's payment ledger, summarised the
same way the student's own portal summarises it (StudentPaymentService), so
the coordinator reads the figures the student sees.
"""
import re
import uuid
from decimal import Decimal

from app.exceptions.base import NotFoundError
from app.models.batch import Batch
from app.models.class_session import ClassSession
from app.models.enums import LeadStatus, PaymentCallRemark
from app.models.lead import Lead
from app.models.program import Program
from app.models.student import Student
from app.models.tutor import Tutor
from app.models.user import User
from app.repositories.foundation_form_config_repository import FoundationFormConfigRepository
from app.schemas.common import PaginatedResponse
from app.schemas.onboarded_student_schema import (
    OnboardedBasicDetails,
    OnboardedCourseDetails,
    OnboardedNextClass,
    OnboardedProgress,
    OnboardedStudentDetail,
    OnboardedStudentRow,
    OnboardedStudentStats,
)
from app.services.payment_ledger import RECEIVED_KINDS, balance_of, fee_of, to_ledger
from app.services.student_payment_service import StudentPaymentService
from app.services.student_progress import midnight_today, progress_of

# The tabs of the list: everybody, those already in a batch (their lead is at
# Batch Confirmation, which is what enrols them) and those still waiting.
STAGES = ("all", "in_batch", "awaiting_batch")


def _onboarded_filter(section: str | None) -> dict:
    query: dict = {
        "is_deleted": False,
        "reviewed": {"$ne": False},
        "payment_call_remarks": PaymentCallRemark.ONBOARDED.value,
        "status": {"$ne": LeadStatus.LOST.value},
    }
    if section:
        query["section"] = section
    return query


def _fee_figures(lead: Lead) -> tuple[Decimal, Decimal, Decimal]:
    """(fee, received and approved by Finance, still owed) off the lead's
    payment ledger."""
    ledger = to_ledger(lead.installments)
    paid = sum(
        (
            entry.collected()
            for entry in ledger
            if entry.kind in RECEIVED_KINDS and entry.finance_approved_at is not None
        ),
        Decimal(0),
    )
    balance = balance_of(ledger)
    return fee_of(ledger), paid, Decimal(balance.amount or 0) if balance else Decimal(0)


async def _student_of(lead: Lead) -> Student | None:
    """The student record made from this lead: enrolled from it at Batch
    Confirmation, or made for it as an Onboarded lead."""
    return await Student.find_one(
        {"is_deleted": False, "$or": [{"lead_id": lead.id}, {"purchase_lead_id": lead.id}]}
    )


async def _live_batch(batch_id: uuid.UUID | None) -> Batch | None:
    if batch_id is None:
        return None
    batch = await Batch.get(batch_id)
    return batch if batch is not None and not batch.is_deleted else None


class OnboardedStudentService:
    async def stats(self, *, section: str | None = None) -> OnboardedStudentStats:
        base = _onboarded_filter(section)
        total = await Lead.find(base).count()
        in_batch = await Lead.find({**base, "status": LeadStatus.BATCH_CONFIRMATION.value}).count()
        return OnboardedStudentStats(total=total, in_batch=in_batch, awaiting_batch=total - in_batch)

    async def list_page(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        stage: str = "all",
        section: str | None = None,
    ) -> PaginatedResponse[OnboardedStudentRow]:
        query = _onboarded_filter(section)
        if stage == "in_batch":
            query["status"] = LeadStatus.BATCH_CONFIRMATION.value
        elif stage == "awaiting_batch":
            query["status"] = {"$nin": [LeadStatus.LOST.value, LeadStatus.BATCH_CONFIRMATION.value]}
        if search and search.strip():
            pattern = {"$regex": re.escape(search.strip()), "$options": "i"}
            query["$or"] = [
                {field: pattern}
                for field in ("name", "phone", "phone_normalized", "email", "student_code", "course_interest")
            ]

        total = await Lead.find(query).count()
        leads = (
            await Lead.find(query)
            .sort("-created_at")
            .skip((page - 1) * page_size)
            .limit(page_size)
            .to_list()
        )
        return PaginatedResponse[OnboardedStudentRow].build(await self._rows(leads), total, page, page_size)

    async def _rows(self, leads: list[Lead]) -> list[OnboardedStudentRow]:
        """One row per lead, with the student records and batches for the
        whole page read in one go rather than per row."""
        if not leads:
            return []
        lead_ids = [lead.id for lead in leads]
        students = await Student.find(
            {"is_deleted": False, "$or": [{"lead_id": {"$in": lead_ids}}, {"purchase_lead_id": {"$in": lead_ids}}]}
        ).to_list()
        student_for: dict[uuid.UUID, Student] = {}
        for student in students:
            # The record enrolled from the lead wins over one made for it.
            if student.purchase_lead_id in lead_ids:
                student_for.setdefault(student.purchase_lead_id, student)
            if student.lead_id in lead_ids:
                student_for[student.lead_id] = student

        batch_ids = list({student.batch_id for student in student_for.values() if student.batch_id})
        batches = {
            batch.id: batch
            for batch in await Batch.find({"_id": {"$in": batch_ids}, "is_deleted": False}).to_list()
        } if batch_ids else {}
        programs = {
            program.value: program.name
            for program in await Program.find(
                {"value": {"$in": list({lead.program_interest for lead in leads if lead.program_interest})}}
            ).to_list()
        }

        rows = []
        for lead in leads:
            student = student_for.get(lead.id)
            batch = batches.get(student.batch_id) if student and student.batch_id else None
            fee, paid, balance = _fee_figures(lead)
            rows.append(
                OnboardedStudentRow(
                    id=lead.id,
                    name=lead.name,
                    phone=lead.phone,
                    email=lead.email,
                    student_code=lead.student_code or (student.student_code if student else None),
                    section=lead.section,
                    foundation_group=lead.foundation_group,
                    course_name=programs.get(lead.program_interest) or lead.course_interest,
                    payment_plan=lead.payment_plan,
                    batch_name=batch.name if batch else lead.batch_number,
                    in_batch=lead.status == LeadStatus.BATCH_CONFIRMATION,
                    fee=fee,
                    paid=paid,
                    balance=balance,
                    created_at=lead.created_at,
                )
            )
        return rows

    async def detail(self, lead_id: uuid.UUID, *, section: str | None = None) -> OnboardedStudentDetail:
        lead = await Lead.find_one({**_onboarded_filter(section), "_id": lead_id})
        if lead is None:
            raise NotFoundError("This student isn't on the Onboarded list any more. Please refresh the page.")

        student = await _student_of(lead)
        batch = await _live_batch(student.batch_id if student else None)
        profile = student.profile if student else None

        basic = OnboardedBasicDetails(
            name=lead.name,
            phone=lead.phone,
            email=lead.email,
            student_code=lead.student_code or (student.student_code if student else None),
            section=lead.section,
            foundation_group=lead.foundation_group,
            source=lead.source,
            lead_status=lead.status,
            joined_on=lead.created_at,
            gender=profile.personal.gender if profile else None,
            date_of_birth=profile.personal.date_of_birth if profile else None,
            whatsapp_number=profile.personal.whatsapp_number if profile else None,
            city=profile.current_location.city if profile else None,
            highest_qualification=profile.education.highest_qualification if profile else None,
            has_portal_login=bool(student and student.user_id),
            terms_signed_at=student.terms.accepted_at if student and student.terms else None,
        )

        payments = StudentPaymentService()
        fees = await payments.summary(student, lead)
        return OnboardedStudentDetail(
            id=lead.id,
            basic=basic,
            course=await self._course(lead, student, batch, plan_label=fees.plan_label if fees else None),
            fees=fees,
            progress=await self._progress(lead, student, batch) if batch else None,
        )

    @staticmethod
    async def _course(
        lead: Lead, student: Student | None, batch: Batch | None, *, plan_label: str | None
    ) -> OnboardedCourseDetails:
        program = (
            await Program.find_one({"value": lead.program_interest, "is_deleted": False})
            if lead.program_interest
            else None
        )
        course_title = None
        if program is not None:
            config = await FoundationFormConfigRepository().get_or_create()
            category = next((c for c in config.categories if c.code == program.category), None)
            course_title = category.label if category else None

        tutor_name = None
        if batch is not None and batch.tutor_id is not None:
            tutor = await Tutor.get(batch.tutor_id)
            teacher = await User.get(tutor.user_id) if tutor else None
            tutor_name = teacher.full_name if teacher else None

        return OnboardedCourseDetails(
            course_title=course_title,
            program_name=program.name if program else lead.course_interest,
            payment_plan=lead.payment_plan,
            plan_label=plan_label,
            batch_name=batch.name if batch else lead.batch_number,
            tutor_name=tutor_name,
            admission_date=student.admission_date if student and student.batch_id else None,
        )

    @staticmethod
    async def _progress(lead: Lead, student: Student | None, batch: Batch) -> OnboardedProgress:
        """The figure the student's own portal shows, and what comes next."""
        program = (
            await Program.find_one({"value": lead.program_interest, "is_deleted": False})
            if lead.program_interest
            else None
        )
        progress = await progress_of(student, batch, program)
        upcoming = (
            await ClassSession.find(
                {"batch_id": batch.id, "is_deleted": False, "held_on": {"$gt": midnight_today()}}
            )
            .sort("+held_on", "+sequence")
            .limit(1)
            .to_list()
        )
        next_class = upcoming[0] if upcoming else None
        return OnboardedProgress(
            classes_held=progress.classes_held,
            classes_total=progress.classes_total,
            classes_attended=progress.classes_attended,
            attendance_percent=progress.attendance_percent,
            lessons_total=progress.lessons_total,
            lessons_completed=progress.lessons_completed,
            percent=progress.percent,
            next_class=OnboardedNextClass(
                title=next_class.title, held_on=next_class.held_on, start_time=next_class.start_time
            )
            if next_class
            else None,
        )
