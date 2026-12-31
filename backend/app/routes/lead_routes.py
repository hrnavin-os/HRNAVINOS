"""HTTP routes for the Lead Management (CRM / Pre-Sales) module."""
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.core.dependencies import RequireAnyPermission, RequirePermissions, RequireRoles, get_actor_scope
from app.exceptions.base import BadRequestError
from app.models.enums import (
    InstallmentPaymentMode,
    LeadSource,
    PaymentEntryKind,
    PaymentMethod,
    PaymentPlanOption,
)
from app.models.user import User
from app.permissions.permission_codes import Permissions
from app.permissions.role_definitions import PAYMENT_DELETE_ROLES
from app.schemas.common import MessageResponse, PaginatedResponse, PaginationParams
from app.schemas.induction_entry_schema import InductionEntryResponse
from app.schemas.lead_schema import (
    DeletedLeadResponse,
    LeadAnalyticsResponse,
    LeadAssign,
    LeadBalanceUpdate,
    LeadCreate,
    LeadDelete,
    LeadPaymentDelete,
    LeadPaymentReject,
    LeadPlanAssign,
    LeadRejoin,
    LeadRemarkCreate,
    LeadRemarkUpdate,
    LeadResponse,
    LeadStatsResponse,
    LeadTimelineEntryResponse,
    LeadUpdate,
    LeadWhatsAppCountsResponse,
)
from app.schemas.auth_schema import TemporaryPasswordResponse
from app.schemas.student_portal_schema import LeadProgramChoices, PortalLoginStatus
from app.schemas.notification_schema import (
    NonPaymentReportRequest,
    PaymentReminderRequest,
    PaymentReminderResponse,
)
from app.services.induction_entry_service import InductionEntryService
from app.services.lead_service import LeadService
from app.services.program_choices import ProgramChoiceService
from app.services.student_login_service import StudentLoginService
from app.utils.foundation_groups import MAX_FOUNDATION_GROUP

router = APIRouter(prefix="/leads", tags=["Lead Management"])


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
async def create_lead(
    payload: LeadCreate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_CREATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(await service.create(payload, actor_id=actor.id, scope=scope))


@router.get("", response_model=PaginatedResponse[LeadResponse])
async def list_leads(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    sort_by: str = "created_at",
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    status_filter: str | None = Query(default=None, alias="status"),
    assigned_to: uuid.UUID | None = None,
    source: LeadSource | None = None,
    section: str | None = None,
    course_interest: str | None = None,
    payment_plan: PaymentPlanOption | None = None,
    payment_call_remarks: str | None = None,
    qr_code: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    induction_matched: bool | None = None,
    # Which foundation class group the lead is in - a stored field, and no
    # longer capped at two: the number of groups is whatever the Induction Call
    # Form's Group dropdown offers.
    foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
    # The Induction Call Form's Lead Source and Sales Person, read through the
    # induction entry each lead was matched to - the lead itself carries
    # neither.
    lead_source: str | None = None,
    sales_person: str | None = None,
    # The batch the Batch column shows - "Batch-30", or a typed value as written.
    batch: str | None = None,
    # True for the Finance page's Approved Students tab.
    finance_approved: bool | None = None,
    # True for its Awaiting Approval tab.
    awaiting_finance: bool = False,
    # Those two tabs' own date filter, on the date each one shows (see
    # LeadService._finance_tab_filters). Ignored everywhere else.
    finance_from: date | None = None,
    finance_to: date | None = None,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> PaginatedResponse[LeadResponse]:
    params = PaginationParams(page=page, page_size=page_size, search=search, sort_by=sort_by, sort_order=sort_order)
    service = LeadService()
    scope = await get_actor_scope(actor)
    result = await service.list(
        params,
        status=status_filter,
        assigned_to=assigned_to,
        source=source,
        section=section,
        section_scope=scope,
        course_interest=course_interest,
        payment_plan=payment_plan,
        payment_call_remarks=payment_call_remarks,
        qr_code=qr_code,
        date_from=date_from,
        date_to=date_to,
        induction_matched=induction_matched,
        foundation_group=foundation_group,
        lead_source=lead_source,
        sales_person=sales_person,
        batch=batch,
        finance_approved=finance_approved,
        awaiting_finance=awaiting_finance,
        finance_from=finance_from,
        finance_to=finance_to,
    )
    items = [await service.to_response(lead) for lead in result.items]
    return PaginatedResponse[LeadResponse].build(items, result.total, result.page, result.page_size)


@router.get("/stats", response_model=LeadStatsResponse)
async def lead_stats(
    section: str | None = None,
    # The Foundation board's filter row, the same parameters the list above
    # takes, so the stat cards count what the table shows.
    search: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    course_interest: str | None = None,
    payment_plan: PaymentPlanOption | None = None,
    payment_call_remarks: str | None = None,
    qr_code: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
    lead_source: str | None = None,
    sales_person: str | None = None,
    # The batch the Batch column shows - "Batch-30", or a typed value as written.
    batch: str | None = None,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> LeadStatsResponse:
    scope = await get_actor_scope(actor)
    return await LeadService().stats(
        section=scope or section,
        search=search,
        status=status_filter,
        course_interest=course_interest,
        payment_plan=payment_plan,
        payment_call_remarks=payment_call_remarks,
        qr_code=qr_code,
        date_from=date_from,
        date_to=date_to,
        foundation_group=foundation_group,
        lead_source=lead_source,
        sales_person=sales_person,
        batch=batch,
    )


@router.get("/whatsapp-counts", response_model=LeadWhatsAppCountsResponse)
async def whatsapp_counts(
    # The table's own parameters, stage included - the count sits in the
    # WhatsApp column's header, so it describes the rows under it.
    section: str | None = None,
    search: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    course_interest: str | None = None,
    payment_plan: PaymentPlanOption | None = None,
    payment_call_remarks: str | None = None,
    qr_code: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
    lead_source: str | None = None,
    sales_person: str | None = None,
    # The batch the Batch column shows - "Batch-30", or a typed value as written.
    batch: str | None = None,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> LeadWhatsAppCountsResponse:
    # Declared before /{lead_id}, or that route would try to parse
    # "whatsapp-counts" as a UUID. Scoped from the role, like the list.
    scope = await get_actor_scope(actor)
    return LeadWhatsAppCountsResponse(
        **await LeadService().whatsapp_counts(
            section=scope or section,
            search=search,
            status=status_filter,
            course_interest=course_interest,
            payment_plan=payment_plan,
            payment_call_remarks=payment_call_remarks,
            qr_code=qr_code,
            date_from=date_from,
            date_to=date_to,
            foundation_group=foundation_group,
            lead_source=lead_source,
            sales_person=sales_person,
            batch=batch,
        )
    )


@router.get("/analytics", response_model=LeadAnalyticsResponse)
async def analytics(
    dimension: Literal["course", "batch", "payment_plan", "payment_call_remarks"] = "course",
    # The Statistics board's filter rail, applied inside the aggregation so
    # every view on the canvas counts the same population.
    date_from: date | None = None,
    date_to: date | None = None,
    section: str | None = None,
    # Which foundation class group, the same equality match the board's own
    # Group filter makes.
    foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
    # The batch the boards show the lead in - "Batch-30".
    batch: str | None = None,
    # Who brought the lead in, as its induction call recorded.
    sales_person: str | None = None,
    # A clicked summary card: narrows every figure to the leads that reached
    # Batch Confirmation, the ones lost, or the ones with money collected.
    outcome: Literal["confirmed", "lost", "paid"] | None = None,
    # The Statistics board's own permission, matching the Induction half's
    # endpoint: one board, one grant, or a role given the page would get half
    # its tabs and a 403 on the rest.
    actor: User = Depends(RequirePermissions(Permissions.LEAD_ANALYTICS_VIEW)),
) -> LeadAnalyticsResponse:
    """Counts per distinct value of one Foundation field, for the Foundation
    half of the Statistics board.

    The Literal is the outer half of the guard on which fields are groupable -
    it turns an unknown dimension into a 422 at the edge rather than letting it
    reach the service. The service keeps its own closed map regardless, since it
    is callable from elsewhere.

    Declared before /{lead_id}, like the other fixed segments, or the dynamic
    route swallows "analytics" and tries to parse it as a UUID. Scoped from the
    actor's role for the same reason the list is.
    """
    scope = await get_actor_scope(actor)
    data = await LeadService().analytics(
        dimension,
        section=scope or section,
        date_from=date_from,
        date_to=date_to,
        foundation_group=foundation_group,
        batch=batch,
        sales_person=sales_person,
        outcome=outcome,
    )
    return LeadAnalyticsResponse(**data)


@router.get("/course-options", response_model=list[str])
async def list_course_options(
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> list[str]:
    """Distinct course_interest values currently in use, for the Leads page's
    Course filter dropdown - not a closed enum, so this reflects real data
    rather than a hardcoded list."""
    return await LeadService().course_options()


@router.get("/lead-source-options", response_model=list[str])
async def list_lead_source_options(
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> list[str]:
    """The Lead Sources the board's leads came from, for the Lead Source
    filter - read off the induction entries they were matched to. Declared
    before /{lead_id}, like the other fixed segments."""
    return await LeadService().lead_source_options()


@router.get("/sales-person-options", response_model=list[str])
async def list_sales_person_options(
    # Statistics filters by it too, and the roles given only that have no
    # leads.view.
    actor: User = Depends(RequireAnyPermission(Permissions.LEADS_VIEW, Permissions.LEAD_ANALYTICS_VIEW)),
) -> list[str]:
    """The Sales Persons who brought in the board's leads, for the Sales Person
    filter - read off the induction entries they were matched to. Declared
    before /{lead_id}, like the other fixed segments."""
    return await LeadService().sales_person_options()


@router.get("/batch-options", response_model=list[str])
async def list_batch_options(
    # Statistics and Invoice Approvals filter by batch too, and the roles given
    # only those have no leads.view.
    actor: User = Depends(
        RequireAnyPermission(
            Permissions.LEADS_VIEW,
            Permissions.LEAD_ANALYTICS_VIEW,
            Permissions.FINANCE_ANALYTICS_VIEW,
            Permissions.INVOICE_APPROVALS_VIEW,
        )
    ),
) -> list[str]:
    """The batches the board's leads are in, for the Batch filter - named as
    the Batch column names them. Declared before /{lead_id}, like the other
    fixed segments."""
    return await LeadService().batch_options()


@router.get("/field-options/{field}", response_model=list[str])
async def list_field_options(
    field: Literal["qr_code", "payment_call_remarks"],
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> list[str]:
    """Every value recorded on a lead for one of the board's open dropdowns.
    The board merges this into its built-in list, so a value somebody adds on
    one lead is offered on the rest."""
    return await LeadService().field_options(field)


@router.get("/finance", response_model=list[LeadResponse])
async def finance_leads(
    date_from: date | None = None,
    date_to: date | None = None,
    section: str | None = None,
    foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
    batch: str | None = None,
    actor: User = Depends(RequirePermissions(Permissions.FINANCE_ANALYTICS_VIEW)),
) -> list[LeadResponse]:
    """The Statistics Finance tab's rows: every lead at Financial Approval or
    Batch Confirmation, with their installments, for the tab to total.

    Its own endpoint rather than the lead list with a status filter, because
    that list is the Lead Dashboard's and is behind leads.view - which the
    people reading this tab are not given. Declared before /{lead_id}, like the
    other fixed segments.
    """
    service = LeadService()
    scope = await get_actor_scope(actor)
    leads = await service.finance_leads(
        section=scope or section,
        date_from=date_from,
        date_to=date_to,
        foundation_group=foundation_group,
        batch=batch,
    )
    return [await service.to_response(lead) for lead in leads]


@router.get("/course-catalog", response_model=list[str])
async def list_course_catalog(
    # Statistics reads it too, so its Courses tab can show a course nobody is
    # on yet at zero - and a role given only Statistics has no leads.view.
    actor: User = Depends(RequireAnyPermission(Permissions.LEADS_VIEW, Permissions.LEAD_ANALYTICS_VIEW)),
) -> list[str]:
    """Every course a lead can be moved onto, for the board's Course dropdown.

    Separate from /course-options, which is the distinct values in use: that is
    right for a filter, where an option matching nothing is a dead end, and
    wrong for setting one, where putting somebody on a course nobody is on yet
    is the whole point.

    Behind LEADS_VIEW rather than PROGRAMS_VIEW - anyone who can work the board
    can read the list of courses it offers, and gating it on the Programs
    module would leave the dropdown empty for the people who actually use it.
    """
    return await LeadService().course_catalog()


@router.get("/pending-review", response_model=list[LeadResponse])
async def list_pending_review_leads(
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> list[LeadResponse]:
    """Form Check queue: leads imported from an integration (e.g. Google Sheets)
    that haven't been checked yet, so they aren't visible in Leads (CRM)."""
    service = LeadService()
    return [await service.to_response(lead) for lead in await service.list_pending_review()]


@router.get("/deleted", response_model=PaginatedResponse[DeletedLeadResponse])
async def list_deleted_leads(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    # The same permission as the delete itself: whoever can take a lead off
    # the board can read back who else has, and why.
    actor: User = Depends(RequirePermissions(Permissions.LEADS_DELETE)),
) -> PaginatedResponse[DeletedLeadResponse]:
    """The Foundation board's Deleted History: every lead deleted from it, with
    who deleted it, when and the reason they gave."""
    params = PaginationParams(page=page, page_size=page_size, search=search)
    scope = await get_actor_scope(actor)
    return await LeadService().list_deleted(params, scope=scope)


@router.post("/{lead_id}/review", response_model=LeadResponse)
async def review_lead(
    lead_id: uuid.UUID,
    payload: LeadUpdate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    """Approve a Form Check submission (with any corrections), admitting it
    into the normal pipeline where it shows up in Leads (CRM) / New Lead."""
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(await service.review(lead_id, payload, actor_id=actor.id, scope=scope))


@router.get("/{lead_id}/timeline", response_model=list[LeadTimelineEntryResponse])
async def get_lead_timeline(
    lead_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> list[LeadTimelineEntryResponse]:
    scope = await get_actor_scope(actor)
    return await LeadService().timeline(lead_id, scope=scope)


@router.get("/{lead_id}/induction", response_model=InductionEntryResponse | None)
async def get_lead_induction(
    lead_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> InductionEntryResponse | None:
    """The Induction Call Form entry this lead was matched to, or null.

    A separate call rather than part of the lead response: only the detail view
    needs it, and folding it in would cost a second query per row on every page
    of the board to serve something the list never shows.

    Fetched through LeadService.get first so a Section Admin can't read another
    section's induction record by guessing a lead id.
    """
    lead = await LeadService().get(lead_id, scope=await get_actor_scope(actor))
    if lead.induction_entry_id is None:
        return None
    service = InductionEntryService()
    # get_by_id, not the board's list: the entry is converted by definition
    # here, and the board deliberately excludes those.
    entry = await service.entries.get_by_id(lead.induction_entry_id)
    return await service.to_response(entry) if entry else None


@router.get("/{lead_id}/portal-login", response_model=PortalLoginStatus)
async def get_lead_portal_login(
    lead_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> PortalLoginStatus:
    """The Student Portal login of the student enrolled from this lead, for
    the detail view's Credentials tab: whether it works yet, and whether the
    password is still the mobile number.

    Fetched through LeadService.get first so a Section Admin can't read
    another section's student by guessing a lead id. The login is made for an
    Onboarded lead here if it has none yet, as at Batch Confirmation.
    """
    lead = await LeadService().get(lead_id, scope=await get_actor_scope(actor))
    return await StudentLoginService().status_for_lead(lead)


@router.post("/{lead_id}/portal-login/temporary-password", response_model=TemporaryPasswordResponse)
async def give_lead_temporary_password(
    lead_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> TemporaryPasswordResponse:
    """A random password for the student's Student Portal login, shown once.
    The mobile number stops opening it, and the student chooses their own
    password at the next sign-in."""
    lead = await LeadService().get(lead_id, scope=await get_actor_scope(actor))
    return await StudentLoginService().temporary_password_for_lead(lead, actor_id=actor.id)


@router.get("/{lead_id}/program-choices", response_model=LeadProgramChoices)
async def get_lead_program_choices(
    lead_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> LeadProgramChoices:
    """The Certification Course or Value-Added Program the student on this
    lead picked in the Student portal, when their plan comes with a choice.
    Fetched through LeadService.get so the section scope applies."""
    lead = await LeadService().get(lead_id, scope=await get_actor_scope(actor))
    return await ProgramChoiceService().for_lead(lead)


@router.delete("/{lead_id}/program-choices", response_model=LeadProgramChoices)
async def reset_lead_program_choices(
    lead_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadProgramChoices:
    """Clears the student's pick, so the Student portal asks them again at
    their next visit."""
    service = ProgramChoiceService()
    lead = await LeadService().get(lead_id, scope=await get_actor_scope(actor))
    student = await service.student_of(lead)
    if student is not None:
        await service.reset(student, actor_id=actor.id)
    return await service.for_lead(lead)


@router.get("/{lead_id}", response_model=LeadResponse)
async def get_lead(
    lead_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(await service.get(lead_id, scope=scope))


@router.put("/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: uuid.UUID,
    payload: LeadUpdate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(await service.update(lead_id, payload, actor_id=actor.id, scope=scope))


# Dated remarks are their own endpoints rather than a field on PUT /{lead_id}:
# they are appended to a history, not overwritten, and two staffers adding a
# note to the same lead minutes apart must not clobber each other the way a
# whole-object update would. Permissioned as an ordinary lead edit.
@router.post("/{lead_id}/remarks", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
async def add_lead_remark(
    lead_id: uuid.UUID,
    payload: LeadRemarkCreate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(await service.add_remark(lead_id, payload, actor_id=actor.id, scope=scope))


@router.put("/{lead_id}/remarks/{remark_id}", response_model=LeadResponse)
async def update_lead_remark(
    lead_id: uuid.UUID,
    remark_id: uuid.UUID,
    payload: LeadRemarkUpdate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(
        await service.update_remark(lead_id, remark_id, payload, actor_id=actor.id, scope=scope)
    )


@router.delete("/{lead_id}/remarks/{remark_id}", response_model=LeadResponse)
async def delete_lead_remark(
    lead_id: uuid.UUID,
    remark_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(
        await service.delete_remark(lead_id, remark_id, actor_id=actor.id, scope=scope)
    )


@router.post("/{lead_id}/payment-image", response_model=LeadResponse)
async def upload_payment_image(
    lead_id: uuid.UUID,
    file: UploadFile | None = File(default=None),
    paid_amount: str | None = Form(default=None),
    payment_mode: PaymentMethod | None = Form(default=None),
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    parsed_amount: Decimal | None = None
    if paid_amount:
        try:
            parsed_amount = Decimal(paid_amount)
        except InvalidOperation as exc:
            raise BadRequestError("Paid amount must be a valid number.") from exc

    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.update_payment_info(
        lead_id, file=file, paid_amount=parsed_amount, payment_mode=payment_mode, actor_id=actor.id, scope=scope
    )
    return await service.to_response(lead)


@router.post("/{lead_id}/plan", response_model=LeadResponse)
async def assign_lead_plan(
    lead_id: uuid.UUID,
    payload: LeadPlanAssign,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.assign_plan(lead_id, payload, actor_id=actor.id, scope=scope)
    return await service.to_response(lead)


def _parse_received(received_amount: str | None) -> Decimal | None:
    if not received_amount:
        return None
    try:
        return Decimal(received_amount)
    except InvalidOperation as exc:
        raise BadRequestError("Amount received must be a valid number.") from exc


# A new payment or token, and a correction to one already recorded, share one
# form - the lead's payment collection, where the plan prices the fee and the
# money is recorded as it comes in. See LeadService.record_payment.
async def _record_payment(
    lead_id: uuid.UUID,
    index: int | None,
    *,
    kind: PaymentEntryKind,
    received_amount: str | None,
    mode: InstallmentPaymentMode | None,
    qr_code: str | None,
    transaction_id: str | None,
    upi_id: str | None,
    files: list[UploadFile] | None,
    remove_proof_urls: list[str] | None,
    remarks: str | None,
    clear_remarks: bool,
    balance_due_at: date | None,
    actor: User,
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.record_payment(
        lead_id,
        index=index,
        kind=kind,
        received_amount=_parse_received(received_amount),
        mode=mode,
        qr_code=qr_code,
        transaction_id=transaction_id,
        upi_id=upi_id,
        files=files,
        remove_proof_urls=remove_proof_urls,
        remarks=remarks,
        clear_remarks=clear_remarks,
        balance_due_at=balance_due_at,
        actor_id=actor.id,
        scope=scope,
    )
    return await service.to_response(lead)


@router.post("/{lead_id}/payments", response_model=LeadResponse)
async def add_lead_payment(
    lead_id: uuid.UUID,
    # A token (optional, up front) or a payment.
    kind: PaymentEntryKind = Form(default=PaymentEntryKind.PAYMENT),
    received_amount: str | None = Form(default=None),
    mode: InstallmentPaymentMode | None = Form(default=None),
    # The QR code / account the money went into.
    qr_code: str | None = Form(default=None, max_length=100),
    transaction_id: str | None = Form(default=None, max_length=100),
    upi_id: str | None = Form(default=None, max_length=100),
    # Several proof images at once.
    files: list[UploadFile] | None = File(default=None),
    remarks: str | None = Form(default=None, max_length=1000),
    # When the rest will be paid, if this leaves some due and no date is set yet.
    balance_due_at: date | None = Form(default=None),
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    return await _record_payment(
        lead_id,
        None,
        kind=kind,
        received_amount=received_amount,
        mode=mode,
        qr_code=qr_code,
        transaction_id=transaction_id,
        upi_id=upi_id,
        files=files,
        remove_proof_urls=None,
        remarks=remarks,
        clear_remarks=False,
        balance_due_at=balance_due_at,
        actor=actor,
    )


@router.post("/{lead_id}/payments/{index}", response_model=LeadResponse)
async def update_lead_payment(
    lead_id: uuid.UUID,
    index: int,
    received_amount: str | None = Form(default=None),
    mode: InstallmentPaymentMode | None = Form(default=None),
    qr_code: str | None = Form(default=None, max_length=100),
    transaction_id: str | None = Form(default=None, max_length=100),
    upi_id: str | None = Form(default=None, max_length=100),
    # Added to what is already on file.
    files: list[UploadFile] | None = File(default=None),
    remove_proof_urls: list[str] | None = Form(default=None),
    remarks: str | None = Form(default=None, max_length=1000),
    # An empty form field arrives as "not sent", so clearing is its own flag.
    clear_remarks: bool = Form(default=False),
    balance_due_at: date | None = Form(default=None),
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    return await _record_payment(
        lead_id,
        index,
        # Ignored for an existing entry, which keeps the kind it has.
        kind=PaymentEntryKind.PAYMENT,
        received_amount=received_amount,
        mode=mode,
        qr_code=qr_code,
        transaction_id=transaction_id,
        upi_id=upi_id,
        files=files,
        remove_proof_urls=remove_proof_urls,
        remarks=remarks,
        clear_remarks=clear_remarks,
        balance_due_at=balance_due_at,
        actor=actor,
    )


@router.delete("/{lead_id}/payments/{index}", response_model=LeadResponse)
async def delete_lead_payment(
    lead_id: uuid.UUID,
    index: int,
    # A body on DELETE, as for a lead: the reason is free text, not a URL part.
    payload: LeadPaymentDelete,
    # Role, not permission - see PAYMENT_DELETE_ROLES.
    actor: User = Depends(RequireRoles(*PAYMENT_DELETE_ROLES)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.delete_payment(lead_id, index, reason=payload.reason, actor_id=actor.id, scope=scope)
    return await service.to_response(lead)


@router.put("/{lead_id}/balance", response_model=LeadResponse)
async def update_lead_balance(
    lead_id: uuid.UUID,
    payload: LeadBalanceUpdate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.update_balance(lead_id, payload, actor_id=actor.id, scope=scope)
    return await service.to_response(lead)


@router.post("/{lead_id}/finance-approve", response_model=LeadResponse)
async def finance_approve_lead(
    lead_id: uuid.UUID,
    # The Finance page's own permission beside the one its Approve button is
    # gated on: leads.update alone is every Section Admin's, and they collect
    # the payments this verifies.
    actor: User = Depends(RequirePermissions(Permissions.PAYMENTS_VIEW, Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.approve_payment(lead_id, actor_id=actor.id, scope=scope)
    return await service.to_response(lead)


@router.post("/{lead_id}/finance-reject", response_model=LeadResponse)
async def finance_reject_payment(
    lead_id: uuid.UUID,
    payload: LeadPaymentReject,
    actor: User = Depends(RequirePermissions(Permissions.PAYMENTS_VIEW, Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    """Turns down a payment of a student already in Batch Confirmation, without
    moving them."""
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.reject_payment(lead_id, reason=payload.reason, actor_id=actor.id, scope=scope)
    return await service.to_response(lead)


@router.post("/{lead_id}/mark-lost", response_model=LeadResponse)
async def mark_lead_lost(
    lead_id: uuid.UUID,
    # Also the Statistics Finance tab's, where two missed EMIs are chased -
    # and whoever reads that tab has no leads.update.
    actor: User = Depends(RequireAnyPermission(Permissions.LEADS_UPDATE, Permissions.FINANCE_ANALYTICS_VIEW)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.mark_lost_nonpayment(lead_id, actor_id=actor.id, scope=scope)
    return await service.to_response(lead)


@router.post("/{lead_id}/rejoin", response_model=LeadResponse)
async def rejoin_lead(
    lead_id: uuid.UUID,
    payload: LeadRejoin,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> LeadResponse:
    """Puts a lost student back in the pipeline, on the course they are
    returning to, at New Lead."""
    service = LeadService()
    scope = await get_actor_scope(actor)
    lead = await service.rejoin(lead_id, payload, actor_id=actor.id, scope=scope)
    return await service.to_response(lead)


@router.post("/{lead_id}/payment-reminder", response_model=PaymentReminderResponse)
async def send_payment_reminder(
    lead_id: uuid.UUID,
    payload: PaymentReminderRequest,
    # Sent from the Statistics Finance tab. It used to be a Finance action
    # taken from the Cashbook; the Finance board now only approves.
    actor: User = Depends(RequirePermissions(Permissions.FINANCE_ANALYTICS_VIEW)),
) -> PaymentReminderResponse:
    notified, already_pending = await LeadService().send_payment_reminder(
        lead_id, payload.kind, note=payload.note, actor_id=actor.id
    )
    if notified == 0 and already_pending:
        # Said plainly rather than reported as a successful send. Claiming to
        # have sent something that was deliberately suppressed is how you end
        # up pressing the button a third time.
        return PaymentReminderResponse(
            message=(
                f"{already_pending} section admin{'' if already_pending == 1 else 's'} already "
                "have this reminder unopened, so no duplicate was sent."
            ),
            notified=0,
            already_pending=already_pending,
        )
    if notified == 0:
        return PaymentReminderResponse(
            message="No section admin is set up for this lead's section yet, so nobody was notified.",
            notified=0,
        )
    suffix = f" {already_pending} already had it unopened." if already_pending else ""
    return PaymentReminderResponse(
        message=f"Reminder sent to {notified} section admin{'' if notified == 1 else 's'}.{suffix}",
        notified=notified,
        already_pending=already_pending,
    )


@router.post("/{lead_id}/non-payment", response_model=PaymentReminderResponse)
async def report_non_payment(
    lead_id: uuid.UUID,
    payload: NonPaymentReportRequest,
    # Same gate as the payment reminder, and taken from the same tab.
    actor: User = Depends(RequirePermissions(Permissions.FINANCE_ANALYTICS_VIEW)),
) -> PaymentReminderResponse:
    """Finance declares a student a non-payer, for HR to act on.

    Goes to the HR Coordinators rather than the section admins - the action it
    asks for is theirs: take the student out of the batch group, which marks
    them lost.
    """
    notified = await LeadService().report_non_payment(
        lead_id, amount=payload.amount, note=payload.note, actor_id=actor.id
    )
    if notified == 0:
        return PaymentReminderResponse(
            message="Flagged, but no HR Coordinator is set up yet, so nobody was notified.",
            notified=0,
        )
    return PaymentReminderResponse(
        message=f"HR notified ({notified} coordinator{'' if notified == 1 else 's'}).",
        notified=notified,
    )


@router.post("/{lead_id}/assign", response_model=LeadResponse)
async def assign_lead(
    lead_id: uuid.UUID,
    payload: LeadAssign,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_ASSIGN)),
) -> LeadResponse:
    service = LeadService()
    scope = await get_actor_scope(actor)
    return await service.to_response(await service.assign(lead_id, payload, actor_id=actor.id, scope=scope))


@router.delete("/{lead_id}", response_model=MessageResponse)
async def delete_lead(
    lead_id: uuid.UUID,
    # A body on DELETE rather than a query string, as for users: the reason is
    # free text somebody types, and that does not belong in a URL.
    payload: LeadDelete,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_DELETE)),
) -> MessageResponse:
    scope = await get_actor_scope(actor)
    await LeadService().delete(lead_id, reason=payload.reason, actor_id=actor.id, scope=scope)
    return MessageResponse(message="Lead deleted successfully.")
