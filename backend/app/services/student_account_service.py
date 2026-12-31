"""The Student portal behind a login: courses to buy, and paying for them.

There is no second payment module here. Buying a course opens a real lead
priced from the program's plan, exactly as the Create Lead form does
(LeadService.create). Each payment is then recorded on it by
StudentPaymentService.submit, the same call the student's private link uses.
From there everything is the existing flow:

    Finance approves it on Income Approvals   (LeadService.approve_payment)
    an Operation Coordinator approves it      (StudentPaymentService.coordinator_approve)
    the student downloads the invoice         (StudentPaymentService.invoice_pdf)

Finance's first approval moves the lead to Batch Confirmation, and the
enrolment sync links it to this student by email.
"""
import uuid
from datetime import timedelta
from decimal import Decimal

from fastapi import UploadFile

from app.exceptions.base import BadRequestError, ForbiddenError, NotFoundError, UnauthorizedError
from app.models.batch import Batch
from app.models.enums import InstallmentPaymentMode, LeadSource, LeadStatus, PaymentPlanOption
from app.models.foundation_form_config import FoundationFormCategory, FoundationFormPlan
from app.models.lead import Lead
from app.models.program import Program
from app.database.base import utcnow
from app.models.student import Student, StudentDocument, StudentLinks, StudentProfile
from app.models.tutor import Tutor
from app.models.user import User
from app.repositories.foundation_form_config_repository import FoundationFormConfigRepository
from app.repositories.lead_repository import LeadRepository
from app.repositories.program_repository import ProgramRepository
from app.repositories.student_repository import StudentRepository
from app.schemas.lead_schema import LeadCreate
from app.schemas.student_account_schema import (
    CourseOffer,
    CoursePlanOffer,
    CourseProgram,
    MyCourse,
    NextPayment,
    ProgramChoiceRequest,
    PurchaseRequest,
    StudentAccountResponse,
    StudentCourseContent,
    StudentCourseLesson,
    StudentCourseModule,
    StudentCourseResource,
    StudentProfileUpdate,
)
from app.services.storage_service import StorageService
from app.utils.contact_rules import check_mobile
from app.schemas.student_portal_schema import StudentPaymentSummary
from app.services.class_attendance_service import local_today
from app.services.lead_service import LeadService
from app.services.payment_ledger import GST_RATE, gst_on
from app.services.program_choices import ProgramChoiceService
from app.services.attendance_board_service import AttendanceBoardService
from app.services.student_payment_service import StudentPaymentService
from app.services.student_portal_service import StudentPortalService
from app.services.student_progress import percent, progress_of
from app.services.student_login_service import LOST_MESSAGE, is_lost

PLAN_FOR_OPTION = {
    "full": PaymentPlanOption.SINGLE_SHOT,
    "two_shot": PaymentPlanOption.TWO_SHOT,
    "emi": PaymentPlanOption.EMI_6_WEEKS,
}
OPTION_LABELS = {"full": "Full Payment", "two_shot": "2 Shot (Half & Half)", "emi": "EMI"}

# The account a portal payment's QR code pays into, while no lead names one:
# the institute's main collection account on Finance's QR Code column.
DEFAULT_PORTAL_QR_CODE = "HR Learners hub"

# How long a student has for their next installment when nobody has promised
# a date for it: the plan's own rhythm, a week on EMI and a month on 2 Shot.
NEXT_INSTALLMENT_AFTER = {
    PaymentPlanOption.TWO_SHOT: timedelta(days=30),
    PaymentPlanOption.EMI_6_WEEKS: timedelta(days=7),
}


def _plan_offer(category: FoundationFormCategory, plan_value: PaymentPlanOption) -> CoursePlanOffer | None:
    plan: FoundationFormPlan | None = next((p for p in category.plans if p.value == plan_value), None)
    if plan is None or not plan.amounts:
        return None
    amounts = [Decimal(amount) for amount in plan.amounts]
    return CoursePlanOffer(
        payment_plan=plan_value,
        label=plan.label,
        summary=plan.summary,
        after_placement=plan.after_placement,
        total=sum(amounts, Decimal(0)),
        installments=amounts,
    )


MAX_PROFILE_DOCUMENTS = 10


def _blank_to_none(value):
    """Trims every text field, and turns one left empty into None."""
    if isinstance(value, dict):
        return {key: _blank_to_none(item) for key, item in value.items()}
    if isinstance(value, str):
        return value.strip() or None
    return value


def _as_link(value: str | None) -> str | None:
    """A profile link as a web address. "linkedin.com/in/x" gains https://;
    anything that isn't http(s) does too, so a link can't run script."""
    if not value:
        return None
    if value.lower().startswith(("http://", "https://")):
        return value
    return f"https://{value.split('://', 1)[-1]}"


class StudentAccountService:
    def __init__(self) -> None:
        self.students = StudentRepository()
        self.programs = ProgramRepository()
        self.config = FoundationFormConfigRepository()
        self.payments = StudentPaymentService()
        self.leads = LeadService()

    async def portal_qr_code(self) -> str:
        """The account the portal's QR code pays into: the one most real
        payments went to, so a portal payment sits on Finance's Awaiting
        Approval with a QR code like every other row."""
        return await LeadRepository().most_used_qr_code() or DEFAULT_PORTAL_QR_CODE

    async def _next_payment(self, lead: Lead | None, summary: StudentPaymentSummary | None) -> NextPayment | None:
        due = self.next_payment(lead, summary) if lead else None
        if due is not None:
            due.qr_code = await self.portal_qr_code()
        return due

    async def student_for(self, user: User) -> Student:
        student = await Student.find_one({"user_id": user.id, "is_deleted": False})
        if student is None:
            raise NotFoundError("No student record is linked to this login. Please contact the institute.")
        # Marked Lost while signed in: the session ends on the next request,
        # not when its token runs out.
        if await is_lost(student):
            raise UnauthorizedError(LOST_MESSAGE)
        return student

    # ---------- Courses ----------

    async def courses(self) -> list[CourseOffer]:
        """Every pricing category that has an active program, as a course."""
        config = await self.config.get_or_create()
        by_category: dict[str, list[CourseProgram]] = {}
        for program in await self.programs.list_active():
            by_category.setdefault(program.category, []).append(CourseProgram(value=program.value, name=program.name))
        return [
            CourseOffer(
                code=category.code,
                title=category.label,
                training_fee=category.training_fee,
                after_placement_fee=category.after_placement_fee,
                programs=by_category[category.code],
                full=_plan_offer(category, PaymentPlanOption.SINGLE_SHOT),
                two_shot=_plan_offer(category, PaymentPlanOption.TWO_SHOT),
                emi=_plan_offer(category, PaymentPlanOption.EMI_6_WEEKS),
            )
            for category in config.categories
            if by_category.get(category.code)
        ]

    # ---------- The page ----------

    @staticmethod
    def _holds_course(lead: Lead | None) -> bool:
        """A lead marked Lost no longer holds the student's place, so they can
        buy again."""
        return lead is not None and lead.status != LeadStatus.LOST

    @staticmethod
    def next_payment(lead: Lead, summary: StudentPaymentSummary | None) -> NextPayment | None:
        """The whole balance on the Full plan; on 2 Shot or EMI the plan's
        next installment, or whatever is left if that is less."""
        if summary is None or not summary.can_submit:
            return None
        pending = Decimal(summary.pending_amount)
        if lead.payment_plan == PaymentPlanOption.SINGLE_SHOT:
            payment_type, amount, label = "full", pending, "Full Payment"
        else:
            # A rejected payment doesn't use up an installment.
            paid_so_far = sum(1 for entry in summary.entries if entry.status != "rejected")
            planned = summary.plan_installments
            amount = Decimal(planned[paid_so_far]) if paid_so_far < len(planned) else pending
            # "emi" is the ledger's word for one installment of a plan.
            payment_type, amount = "emi", min(amount, pending)
            kind = "Half payment" if lead.payment_plan == PaymentPlanOption.TWO_SHOT else "EMI installment"
            label = f"{kind} {paid_so_far + 1} of {len(planned)}" if paid_so_far < len(planned) else f"{kind} (balance)"
        gst = gst_on(amount, GST_RATE)
        return NextPayment(payment_type=payment_type, label=label, amount=amount, gst_amount=gst, total=amount + gst)

    @staticmethod
    def approval_status(summary: StudentPaymentSummary | None) -> str:
        """Approved once a payment has both approvals; waiting while one is
        still with Finance or the Operation Coordinator; otherwise payment due."""
        entries = summary.entries if summary else []
        if any(entry.invoice_available for entry in entries):
            return "approved"
        if any(entry.status != "rejected" for entry in entries):
            return "awaiting_approval"
        return "payment_due"

    async def _my_course(
        self,
        student: Student,
        lead: Lead,
        summary: StudentPaymentSummary | None,
        batch: Batch | None,
        courses: list[CourseOffer],
    ) -> MyCourse:
        """The bought course: what it is, who teaches the student's batch, how
        far the student has got and how much of the fee is verified."""
        program = await self.programs.get_by_value(lead.program_interest) if lead.program_interest else None
        course = next((c for c in courses if program and c.code == program.category), None)

        teacher_name = None
        if batch is not None and batch.tutor_id is not None:
            tutor = await Tutor.get(batch.tutor_id)
            teacher = await User.get(tutor.user_id) if tutor else None
            teacher_name = teacher.full_name if teacher else None

        progress = await progress_of(student, batch, program)
        fee = Decimal(summary.fee) if summary else Decimal(0)
        approved = Decimal(summary.approved_amount) if summary else Decimal(0)
        return MyCourse(
            course_code=course.code if course else None,
            title=course.title if course else (program.name if program else lead.course_interest or "Your course"),
            program_name=program.name if program else lead.course_interest,
            teacher_name=teacher_name,
            batch_name=batch.name if batch else None,
            progress=progress.percent,
            classes_held=progress.classes_held,
            classes_total=progress.classes_total,
            classes_attended=progress.classes_attended,
            attendance_percent=progress.attendance_percent,
            paid_percent=percent(approved, fee),
            confirmed=approved > 0,
            approval_status=self.approval_status(summary),
            payment_plan=lead.payment_plan,
        )

    @staticmethod
    def course_content(program: Program, student: Student) -> StudentCourseContent:
        """The program's course page and curriculum for this student: its
        published lessons only, each with whether the student has completed
        it. A module with nothing published is left out."""
        course = program.course
        done = set(student.completed_lessons)
        modules = []
        for module in course.modules:
            lessons = [
                StudentCourseLesson(
                    id=lesson.id,
                    title=lesson.title,
                    description=lesson.description,
                    video_url=lesson.video_url,
                    duration_seconds=lesson.duration_seconds,
                    resources=[StudentCourseResource(**resource.model_dump()) for resource in lesson.resources],
                    completed=lesson.id in done,
                )
                for lesson in module.lessons
                if lesson.is_published
            ]
            if lessons:
                modules.append(StudentCourseModule(id=module.id, title=module.title, lessons=lessons))
        lessons = [lesson for module in modules for lesson in module.lessons]
        return StudentCourseContent(
            subtitle=course.subtitle,
            thumbnail_url=course.thumbnail_url,
            intro_video_url=course.intro_video_url,
            level=course.level,
            language=course.language,
            learning_outcomes=course.learning_outcomes,
            requirements=course.requirements,
            modules=modules,
            lessons_total=len(lessons),
            lessons_completed=sum(1 for lesson in lessons if lesson.completed),
        )

    async def view(self, user: User) -> StudentAccountResponse:
        student = await self.student_for(user)
        lead = await self.payments.lead_of(student)
        summary = await self.payments.summary(student, lead) if lead else None
        batch = await Batch.get(student.batch_id) if student.batch_id else None
        if batch is not None and batch.is_deleted:
            batch = None
        courses = await self.courses()
        holds = self._holds_course(lead)
        terms = await AttendanceBoardService().get_document()
        my_courses = [await self._my_course(student, lead, summary, batch, courses)] if holds else []
        opened = any(course.approval_status == "approved" for course in my_courses)
        program = (
            await self.programs.get_by_value(lead.program_interest)
            if opened and lead and lead.program_interest
            else None
        )
        return StudentAccountResponse(
            id=student.id,
            name=student.full_name,
            email=student.email,
            phone=student.phone,
            student_code=student.student_code,
            batch_name=batch.name if batch else None,
            status=student.status,
            admission_date=student.admission_date,
            terms_signed_at=student.terms.accepted_at if student.terms else None,
            terms_title=terms.title,
            terms_body=terms.body,
            courses=courses,
            my_courses=my_courses,
            can_buy=not holds,
            payments=summary,
            next_payment=await self._next_payment(lead, summary),
            classes=await StudentPortalService().classes_for(student, batch)
            if opened and batch and student.terms
            else [],
            course_content=self.course_content(program, student) if program else None,
            profile=student.profile,
            photo_url=user.avatar_url,
            program_choice=await ProgramChoiceService().state(student, lead),
        )

    async def choose_programs(self, user: User, data: ProgramChoiceRequest) -> StudentAccountResponse:
        """The Certification Course or Value-Added Program a student on a
        plan that comes with one of each picks, before the portal opens."""
        student = await self.student_for(user)
        await ProgramChoiceService().choose(student, await self.payments.lead_of(student), data)
        return await self.view(user)

    async def open_recording(self, user: User, session_id: uuid.UUID) -> str:
        """A class recording, from the course page. Like the classes list it
        is there only once the course is approved: the gate is here, not in
        the page, which could be bypassed."""
        student = await self.student_for(user)
        lead = await self.payments.lead_of(student)
        summary = await self.payments.summary(student, lead) if self._holds_course(lead) else None
        if self.approval_status(summary) != "approved":
            raise ForbiddenError("Your course opens once Finance and the Operation Coordinator approve your payment.")
        return await StudentPortalService().open_recording_for(student, session_id)

    async def set_lesson_completed(self, user: User, lesson_id: uuid.UUID, completed: bool) -> StudentAccountResponse:
        """Ticks a recorded lesson of the student's course as done, or
        unticks it. Only once the course is approved, and only a published
        lesson of the student's own program."""
        student = await self.student_for(user)
        lead = await self.payments.lead_of(student)
        summary = await self.payments.summary(student, lead) if self._holds_course(lead) else None
        if self.approval_status(summary) != "approved":
            raise ForbiddenError("Your course opens once Finance and the Operation Coordinator approve your payment.")
        program = await self.programs.get_by_value(lead.program_interest) if lead.program_interest else None
        lesson = next(
            (entry for entry in (program.course.lessons() if program else []) if entry.id == lesson_id),
            None,
        )
        if lesson is None or not lesson.is_published:
            raise NotFoundError("Lesson not found.")
        operator = "$addToSet" if completed else "$pull"
        await Student.get_motor_collection().update_one({"_id": student.id}, {operator: {"completed_lessons": lesson_id}})
        return await self.view(user)

    # ---------- My Profile ----------

    async def save_profile(self, user: User, data: StudentProfileUpdate) -> StudentAccountResponse:
        """Saves what the student typed on My Profile. Their uploaded
        documents are kept as they are."""
        student = await self.student_for(user)
        cleaned = StudentProfileUpdate.model_validate(_blank_to_none(data.model_dump()))
        for field, label in (("alternate_phone", "alternate mobile"), ("whatsapp_number", "WhatsApp")):
            number = getattr(cleaned.personal, field)
            # Only a changed one: a number from before the check mustn't stop
            # the student saving the rest of the page.
            if number and number != getattr(student.profile.personal, field):
                try:
                    check_mobile(number)
                except ValueError as exc:
                    raise BadRequestError(f"Enter a valid {label} number of 10 digits.") from exc
        if cleaned.native_same_as_current:
            cleaned.native_location = cleaned.current_location.model_copy()
        cleaned.links = StudentLinks(
            **{name: _as_link(value) for name, value in cleaned.links.model_dump().items()}
        )
        profile = StudentProfile(
            **cleaned.model_dump(),
            documents=student.profile.documents,
            updated_at=utcnow(),
        )
        await student.set({"profile": profile})
        return await self.view(user)

    async def add_document(self, user: User, *, label: str, file: UploadFile) -> StudentAccountResponse:
        """Adds a resume, certificate or ID copy to the student's profile."""
        student = await self.student_for(user)
        label = label.strip()
        if not label:
            raise BadRequestError("Say what the document is, such as Resume.")
        if len(student.profile.documents) >= MAX_PROFILE_DOCUMENTS:
            raise BadRequestError(f"You can keep up to {MAX_PROFILE_DOCUMENTS} documents. Remove one first.")
        url = await StorageService().save_document(file, subdir="students")
        documents = [
            *student.profile.documents,
            StudentDocument(label=label, url=url, file_name=(file.filename or "")[:255] or None, uploaded_at=utcnow()),
        ]
        await student.set({"profile.documents": [document.model_dump() for document in documents]})
        return await self.view(user)

    async def set_photo(self, user: User, file: UploadFile) -> StudentAccountResponse:
        """The student's profile picture: an image, kept on their login so the
        portal's header shows it too. A new one replaces the old."""
        await self.student_for(user)
        url = await StorageService().save_image(file, subdir="students/photos")
        await user.set({"avatar_url": url})
        return await self.view(user)

    async def remove_photo(self, user: User) -> StudentAccountResponse:
        await self.student_for(user)
        await user.set({"avatar_url": None})
        return await self.view(user)

    async def remove_document(self, user: User, index: int) -> StudentAccountResponse:
        student = await self.student_for(user)
        documents = list(student.profile.documents)
        if not 0 <= index < len(documents):
            raise NotFoundError("That document isn't on your profile any more. Please refresh the page.")
        del documents[index]
        await student.set({"profile.documents": [document.model_dump() for document in documents]})
        return await self.view(user)

    # ---------- Buying and paying ----------

    async def purchase(self, user: User, data: PurchaseRequest, *, ip: str | None = None) -> StudentAccountResponse:
        """Opens the student's lead for the course on the plan they chose. No
        money moves here: the first payment follows on the payment screen.

        The Terms & Conditions come first: a student who hasn't agreed to them
        agrees here, before the course is opened."""
        student = await self.student_for(user)
        if self._holds_course(await self.payments.lead_of(student)):
            raise BadRequestError("You have already bought a course. Finish paying for it from My Payments.")
        if not student.phone:
            raise BadRequestError("Your mobile number isn't on record. Please contact the institute.")

        config = await self.config.get_or_create()
        category = next((c for c in config.categories if c.code == data.course_code), None)
        program = await self.programs.get_by_value(data.program_value)
        if category is None or program is None or not program.is_active or program.category != category.code:
            raise BadRequestError("That course isn't offered any more. Please refresh the page.")
        plan = PLAN_FOR_OPTION[data.option]
        if _plan_offer(category, plan) is None:
            raise BadRequestError(f"{OPTION_LABELS[data.option]} isn't offered for this course.")
        if student.terms is None:
            if not data.agree_terms:
                raise BadRequestError("Please read and agree to the Terms & Conditions to buy a course.")
            student = await StudentPortalService().accept_terms_in_portal(
                student, signed_name=data.signed_name or "", actor_id=user.id, ip=ip
            )

        # A student already placed in a batch keeps it: the enrolment sync
        # files a lead under the batch its batch number names.
        batch = await Batch.get(student.batch_id) if student.batch_id else None
        lead = await self.leads.create(
            LeadCreate(
                name=student.full_name,
                email=student.email,
                phone=student.phone,
                source=LeadSource.WEBSITE,
                program_interest=program.value,
                payment_plan=plan,
                batch_number=batch.lead_batch if batch and not batch.is_deleted else None,
                remarks=f"Bought {program.name} ({OPTION_LABELS[data.option]}) from the student portal.",
            ),
            actor_id=user.id,
        )
        await self.students.update(student, {"purchase_lead_id": lead.id})
        return await self.view(user)

    async def pay(
        self,
        user: User,
        *,
        mode: InstallmentPaymentMode,
        transaction_id: str | None,
        file: UploadFile | None,
    ) -> StudentAccountResponse:
        """The student's payment from the payment screen, with the screenshot
        of its confirmation, sent to Finance and the Operation Coordinators. The
        amount is the one the screen showed, worked out again here."""
        student = await self.student_for(user)
        lead = await self.payments.lead_of(student)
        if lead is None:
            raise BadRequestError("Buy a course first.")
        summary = await self.payments.summary(student, lead)
        due = await self._next_payment(lead, summary)
        if due is None:
            raise BadRequestError(summary.blocked_reason if summary else "There is nothing to pay right now.")
        # An installment leaves the rest owing, due a week (EMI) or a month
        # (2 Shot) on unless a date for it is already promised.
        balance_due_at = None
        if due.amount < Decimal(summary.pending_amount) and (
            summary.balance_due_at is None or summary.balance_due_at < local_today()
        ):
            balance_due_at = local_today() + NEXT_INSTALLMENT_AFTER.get(lead.payment_plan, timedelta(days=7))

        await self.payments.submit(
            student,
            payment_type=due.payment_type,
            amount=due.amount,
            mode=mode,
            transaction_id=transaction_id,
            qr_code=due.qr_code,
            balance_due_at=balance_due_at,
            file=file,
            submitted_from="the student portal",
        )
        return await self.view(user)

    async def invoice(self, user: User, index: int) -> tuple[str, bytes]:
        return await self.payments.invoice_pdf(await self.student_for(user), index)
