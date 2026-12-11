"""Public (unauthenticated) routes behind a student's private link.

Students don't have logins. The token in their link (/s/<token>) is the only
thing that identifies them, so every route here is keyed on it and answers
for that one student alone. Rate-limited like the public forms: it is
reachable by anyone who has the link, or is guessing at one.
"""
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import Response

from app.config.settings import settings
from app.middleware.rate_limiter import limiter
from app.models.enums import InstallmentPaymentMode
from app.schemas.student_portal_schema import PublicPortalResponse, RecordingLinkResponse, StudentPaymentType
from app.services.student_portal_service import StudentPortalService

router = APIRouter(prefix="/public/student-portal", tags=["Student Portal (Public)"])


@router.get("/{token}", response_model=PublicPortalResponse)
@limiter.limit(settings.RATE_LIMIT_PUBLIC_FORM)
async def get_student_page(request: Request, token: str) -> PublicPortalResponse:
    return await StudentPortalService().public_view(token)


@router.post("/{token}/terms", response_model=PublicPortalResponse)
@limiter.limit(settings.RATE_LIMIT_PUBLIC_FORM)
async def accept_terms(
    request: Request,
    token: str,
    signed_name: str = Form(min_length=1, max_length=150),
    agreed: bool = Form(default=False),
    file: UploadFile | None = File(default=None),
) -> PublicPortalResponse:
    service = StudentPortalService()
    await service.accept_terms(
        token,
        signed_name=signed_name,
        agreed=agreed,
        file=file,
        ip=request.client.host if request.client else None,
    )
    return await service.public_view(token)


@router.post("/{token}/classes/{session_id}/recording", response_model=RecordingLinkResponse)
@limiter.limit(settings.RATE_LIMIT_PUBLIC_FORM)
async def open_recording(request: Request, token: str, session_id: uuid.UUID) -> RecordingLinkResponse:
    return RecordingLinkResponse(url=await StudentPortalService().open_recording(token, session_id))


@router.post("/{token}/payments", response_model=PublicPortalResponse)
@limiter.limit(settings.RATE_LIMIT_PUBLIC_FORM)
async def submit_payment(
    request: Request,
    token: str,
    payment_type: StudentPaymentType = Form(),
    mode: InstallmentPaymentMode = Form(),
    # Ignored for a full payment, which is always the whole balance.
    amount: Decimal | None = Form(default=None, gt=0, max_digits=12, decimal_places=2),
    transaction_id: str | None = Form(default=None, max_length=100),
    # When the rest will be paid, if this payment leaves some owing.
    balance_due_at: date | None = Form(default=None),
    file: UploadFile = File(),
) -> PublicPortalResponse:
    """The student's Verify Payment: the payment they made and its screenshot,
    sent to Finance to verify."""
    service = StudentPortalService()
    await service.submit_payment(
        token,
        payment_type=payment_type,
        amount=amount,
        mode=mode,
        transaction_id=transaction_id,
        balance_due_at=balance_due_at,
        file=file,
    )
    return await service.public_view(token)


@router.get("/{token}/payments/{index}/invoice.pdf", response_class=Response)
@limiter.limit(settings.RATE_LIMIT_PUBLIC_FORM)
async def download_invoice(request: Request, token: str, index: int) -> Response:
    """The invoice for one payment - available once both Finance and an HR
    Coordinator have approved it."""
    filename, content = await StudentPortalService().public_invoice(token, index)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
