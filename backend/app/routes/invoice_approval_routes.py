"""HTTP routes for Invoice Approvals - the Operation Coordinator's page."""
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import RequirePermissions, get_actor_scope
from app.models.user import User
from app.permissions.permission_codes import Permissions
from app.schemas.common import MessageResponse, PaginationParams
from app.schemas.invoice_approval_schema import InvoiceApprovalList
from app.services.invoice_approval_service import InvoiceApprovalService
from app.utils.foundation_groups import MAX_FOUNDATION_GROUP

router = APIRouter(prefix="/invoice-approvals", tags=["Invoice Approvals"])


@router.get("", response_model=InvoiceApprovalList)
async def list_invoice_approvals(
    # The two tabs: waiting on the Operation Coordinator, or approved already.
    approved: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = None,
    section: str | None = None,
    batch: str | None = None,
    foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
    finance_status: Literal["approved", "awaiting"] | None = None,
    # The day the payment was made.
    date_from: date | None = None,
    date_to: date | None = None,
    actor: User = Depends(RequirePermissions(Permissions.INVOICE_APPROVALS_VIEW)),
) -> InvoiceApprovalList:
    scope = await get_actor_scope(actor)
    return await InvoiceApprovalService().list(
        PaginationParams(page=page, page_size=page_size, search=search),
        approved=approved,
        section=scope or section,
        batch=batch,
        foundation_group=foundation_group,
        finance_status=finance_status,
        date_from=date_from,
        date_to=date_to,
    )


@router.post("/{student_id}/{index}/approve", response_model=MessageResponse)
async def approve_invoice(
    student_id: uuid.UUID,
    index: int,
    actor: User = Depends(RequirePermissions(Permissions.INVOICE_APPROVALS_APPROVE)),
) -> MessageResponse:
    """The Operation Coordinator's approval of one payment. With Finance's, it
    lets the student download the invoice for it."""
    await InvoiceApprovalService().approve(
        student_id, index, scope=await get_actor_scope(actor), actor_id=actor.id, actor_name=actor.full_name
    )
    return MessageResponse(message="Payment approved.")
