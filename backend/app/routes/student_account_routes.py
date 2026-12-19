"""The logged-in Student and Teacher portals.

Gated by role name rather than by a permission code: these pages are the
whole of what a Student or Tutor login is for, they answer only for the
caller's own record, and adding codes would put new boxes in every other
role's editor (Super Admin included) for pages no staff member opens.
"""
import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response

from app.core.dependencies import RequireRoles
from app.models.enums import InstallmentPaymentMode
from app.models.user import User
from app.schemas.student_account_schema import (
    LessonProgressUpdate,
    ProgramChoiceRequest,
    PurchaseRequest,
    StudentAccountResponse,
    StudentProfileUpdate,
    TeacherPortalResponse,
)
from app.schemas.student_portal_schema import RecordingLinkResponse
from app.services.student_account_service import StudentAccountService
from app.services.teacher_portal_service import TeacherPortalService

STUDENT_ROLE = "Student"
TEACHER_ROLE = "Tutor"

router = APIRouter(prefix="/my", tags=["Student & Teacher Portals"])

student_only = RequireRoles(STUDENT_ROLE)
teacher_only = RequireRoles(TEACHER_ROLE)


@router.get("/student", response_model=StudentAccountResponse)
async def student_page(user: User = Depends(student_only)) -> StudentAccountResponse:
    return await StudentAccountService().view(user)


@router.post("/student/purchase", response_model=StudentAccountResponse)
async def buy_course(
    payload: PurchaseRequest, request: Request, user: User = Depends(student_only)
) -> StudentAccountResponse:
    """Buy a course, Full or EMI, agreeing to the Terms & Conditions first if
    the student hasn't yet. Opens the student's fee; the payment itself comes
    next."""
    return await StudentAccountService().purchase(
        user, payload, ip=request.client.host if request.client else None
    )


@router.post("/student/payments", response_model=StudentAccountResponse)
async def pay(
    mode: InstallmentPaymentMode = Form(),
    transaction_id: str | None = Form(default=None, max_length=100),
    file: UploadFile = File(),
    user: User = Depends(student_only),
) -> StudentAccountResponse:
    """The next payment with the screenshot of its confirmation, sent to
    Finance and the HR Coordinators to approve."""
    return await StudentAccountService().pay(user, mode=mode, transaction_id=transaction_id, file=file)


@router.get("/student/payments/{index}/invoice.pdf", response_class=Response)
async def download_invoice(index: int, user: User = Depends(student_only)) -> Response:
    """Available once Finance and an HR Coordinator have both approved the
    payment."""
    filename, content = await StudentAccountService().invoice(user, index)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/student/classes/{session_id}/recording", response_model=RecordingLinkResponse)
async def open_recording(session_id: uuid.UUID, user: User = Depends(student_only)) -> RecordingLinkResponse:
    """A class recording of the student's batch, counted as opened."""
    return RecordingLinkResponse(url=await StudentAccountService().open_recording(user, session_id))


@router.put("/student/lessons/{lesson_id}/progress", response_model=StudentAccountResponse)
async def lesson_progress(
    lesson_id: uuid.UUID, payload: LessonProgressUpdate, user: User = Depends(student_only)
) -> StudentAccountResponse:
    """Marks a recorded lesson of the student's course complete, or not."""
    return await StudentAccountService().set_lesson_completed(user, lesson_id, payload.completed)


@router.post("/student/program-choices", response_model=StudentAccountResponse)
async def choose_programs(payload: ProgramChoiceRequest, user: User = Depends(student_only)) -> StudentAccountResponse:
    """The Certification Course or the Value-Added Program, one of the two,
    that a student on Recruitment + Internship or Recruitment + Generalist
    picks on their first visit. Once only: staff clear it to let them pick
    again."""
    return await StudentAccountService().choose_programs(user, payload)


@router.put("/student/profile", response_model=StudentAccountResponse)
async def save_profile(payload: StudentProfileUpdate, user: User = Depends(student_only)) -> StudentAccountResponse:
    """My Profile: personal details, current and native location, education,
    work and profile links."""
    return await StudentAccountService().save_profile(user, payload)


@router.post("/student/profile/photo", response_model=StudentAccountResponse)
async def upload_photo(file: UploadFile = File(), user: User = Depends(student_only)) -> StudentAccountResponse:
    """The student's profile picture: a JPEG, PNG, WEBP or GIF image."""
    return await StudentAccountService().set_photo(user, file)


@router.delete("/student/profile/photo", response_model=StudentAccountResponse)
async def remove_photo(user: User = Depends(student_only)) -> StudentAccountResponse:
    return await StudentAccountService().remove_photo(user)


@router.post("/student/profile/documents", response_model=StudentAccountResponse)
async def upload_document(
    label: str = Form(max_length=100),
    file: UploadFile = File(),
    user: User = Depends(student_only),
) -> StudentAccountResponse:
    """A resume, certificate or ID copy: a PDF or an image."""
    return await StudentAccountService().add_document(user, label=label, file=file)


@router.delete("/student/profile/documents/{index}", response_model=StudentAccountResponse)
async def remove_document(index: int, user: User = Depends(student_only)) -> StudentAccountResponse:
    return await StudentAccountService().remove_document(user, index)


@router.get("/teacher", response_model=TeacherPortalResponse)
async def teacher_page(user: User = Depends(teacher_only)) -> TeacherPortalResponse:
    return await TeacherPortalService().view(user)
