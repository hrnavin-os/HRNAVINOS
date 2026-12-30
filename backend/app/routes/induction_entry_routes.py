"""HTTP routes for the Induction Call Form.

Gated on the LEADS_* permissions rather than new INDUCTION_* ones: this form
lives on the Form Collection page, which already sits behind LEADS_VIEW, and
the rows are lead-intake records. Reusing them means nobody has to re-grant
permissions to existing roles before the tab works.
"""
import uuid
from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import RequirePermissions, get_actor_scope
from app.models.enums import InductionStatus
from app.models.induction_entry import parse_batch
from app.models.user import User
from app.permissions.permission_codes import Permissions
from app.schemas.common import MessageResponse, PaginatedResponse, PaginationParams
from app.schemas.induction_entry_schema import (
    DeletedInductionEntryResponse,
    InductionAnalyticsResponse,
    InductionDetailsUpdate,
    InductionEntryCreate,
    InductionEntryDelete,
    InductionEntryResponse,
    InductionEntryStatsResponse,
    InductionEntryUpdate,
)
from app.services.induction_entry_service import InductionEntryService
from app.utils.foundation_groups import MAX_FOUNDATION_GROUP

router = APIRouter(prefix="/induction-entries", tags=["Induction Call Form"])

# What the Call Remarks filter sends for "no remark yet". A sentinel rather than
# an empty value, because empty is how every filter says "not filtering".
NO_REMARK = "__none__"

# The Details answers the Update form offers by name. Its third choice,
# "Others", stores the text typed under it instead, so an Others answer is any
# value that is set and isn't one of these - which also takes in the free text
# saved before Details was a choice. Mirrors DETAILS_VALUES in the frontend's
# constants/inductionDetails.js.
DETAILS_ANSWERS = ("Will attend", "Will not attend")
# What the Details filter sends for "Others".
OTHER_DETAILS = "__other__"


def _date_window(*ranges: tuple[date, date] | tuple[date | None, date | None] | None) -> dict:
    """The overlap of every given (start, end) pair, as a Mongo range.

    The tightest bound on each side wins. Either end of any range may be missing, and an
    empty result means nothing was asked for, so no clause is added at all.

    Bounds go out as midnight datetimes, which is how a stored date reads back.
    A bare date works for find(), where Beanie encodes the query, but the stat
    cards run the same filters through an aggregation that it doesn't encode,
    and pymongo refuses a date there.
    """
    bounds = [pair for pair in ranges if pair]
    lower = [start for start, _ in bounds if start]
    upper = [end for _, end in bounds if end]
    query: dict = {}
    if lower:
        query["$gte"] = datetime.combine(max(lower), time.min)
    if upper:
        query["$lte"] = datetime.combine(min(upper), time.min)
    return query


class BoardFilters:
    """The Induction board's filter row, as one object.

    A dependency rather than the same nine query parameters written out on both
    the list and the stats route, and the same dict built twice from them. The
    cards sit directly above the table and are meant to count exactly the rows
    underneath them; two copies of this would be two chances for them to stop
    agreeing, which is the bug it was written to fix.

    Holds what was asked for; `query` turns it into what Mongo is asked. The
    tab is not part of it - the table shows one status and the cards count all
    three, so it is applied by each caller rather than baked in here.
    """

    def __init__(
        self,
        search: str | None = None,
        section: str | None = None,
        sales_person: str | None = None,
        lead_source: str | None = None,
        payment_mode: str | None = None,
        category: str | None = None,
        assigned_to: uuid.UUID | None = None,
        batch: str | None = None,
        # One exact remark, or NO_REMARK for the entries nobody has set one on.
        call_remark: str | None = None,
        # Which foundation class group. A stored field now rather than a rule
        # read off the registration date, so this is a plain equality match.
        foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
        # Registration-date window behind the board's Date filter, either end
        # optional: "everything since March" is as real a question as a range.
        date_from: date | None = None,
        date_to: date | None = None,
        # The Details answer on the Update form's Remarks page - one of
        # DETAILS_ANSWERS, OTHER_DETAILS for every typed answer, or NO_REMARK
        # for the entries with none yet.
        details: str | None = None,
        # The induction call date behind the board's Call Schedule filter,
        # either end optional like the registration window. `scheduled=false`
        # is "no call booked yet" instead, which a window can't say.
        schedule_from: date | None = None,
        schedule_to: date | None = None,
        scheduled: bool | None = None,
    ) -> None:
        self.search = search
        self.section = section
        self.sales_person = sales_person
        self.lead_source = lead_source
        self.payment_mode = payment_mode
        self.category = category
        self.assigned_to = assigned_to
        self.batch = batch
        self.call_remark = call_remark
        self.foundation_group = foundation_group
        self.date_from = date_from
        self.date_to = date_to
        self.details = details
        self.schedule_from = schedule_from
        self.schedule_to = schedule_to
        self.scheduled = scheduled

    def query(self, *, scope: str | None) -> dict:
        """The stored-field filters, with a Section Admin's scope forced on.

        `scope` overrides whatever section the client sent, so dropping the
        query param can't widen what somebody pinned to a section can see -
        on the counts as much as on the rows.
        """
        filters = {
            key: value
            for key, value in {
                "section": scope or self.section,
                "sales_person": self.sales_person,
                "lead_source": self.lead_source,
                "payment_mode": self.payment_mode,
                "category": self.category,
                "assigned_to": self.assigned_to,
                "foundation_group": self.foundation_group,
            }.items()
            if value
        }
        # The filter offers "Batch-20"; what is stored is 20. An unparseable
        # value narrows nothing rather than erroring.
        number = parse_batch(self.batch)
        if number is not None:
            filters["batch_number"] = number
        if self.call_remark:
            # Under $and rather than as a plain key: the tab is itself a
            # condition on call_remark (quit or not), and the two merged into
            # one dict would leave only whichever was written last.
            remark = {"$in": [None, ""]} if self.call_remark == NO_REMARK else self.call_remark
            filters["$and"] = [{"call_remark": remark}]
        window = _date_window((self.date_from, self.date_to))
        if window:
            filters["registration_date"] = window
        if self.details == NO_REMARK:
            filters["remarks.details"] = {"$in": [None, ""]}
        elif self.details == OTHER_DETAILS:
            filters["remarks.details"] = {"$nin": [None, "", *DETAILS_ANSWERS]}
        elif self.details:
            filters["remarks.details"] = self.details
        # "Not scheduled" wins over a window sent with it: no entry can be both
        # unbooked and booked inside a range, so combining them would only ever
        # answer "nothing".
        if self.scheduled is False:
            filters["other_details.induction_call_date"] = {"$eq": None}
        else:
            schedule = _date_window((self.schedule_from, self.schedule_to))
            if schedule:
                filters["other_details.induction_call_date"] = schedule
            elif self.scheduled:
                filters["other_details.induction_call_date"] = {"$ne": None}
        return filters


@router.post("", response_model=InductionEntryResponse, status_code=status.HTTP_201_CREATED)
async def create_entry(
    payload: InductionEntryCreate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_CREATE)),
) -> InductionEntryResponse:
    service = InductionEntryService()
    return await service.to_response(await service.create(payload, actor_id=actor.id))


@router.get("", response_model=PaginatedResponse[InductionEntryResponse])
async def list_entries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    filters: BoardFilters = Depends(),
    # Which tab. Defaults to the pending one, so any caller that predates the
    # tabs still gets the active queue rather than everything.
    status: InductionStatus = InductionStatus.PENDING_INDUCTION,
    sort_by: str = "registration_date",
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> PaginatedResponse[InductionEntryResponse]:
    service = InductionEntryService()
    # A Section Admin's scope comes from their role and overrides whatever the
    # client sent, so dropping the query param can't widen what they see.
    scope = await get_actor_scope(actor)
    params = PaginationParams(
        page=page, page_size=page_size, search=filters.search, sort_by=sort_by, sort_order=sort_order
    )
    result = await service.list(params, filters=filters.query(scope=scope), status=status)
    # Resolved for the whole page in one query; empty on the pending tab, where
    # no row has a lead to read a stage from.
    foundation = await service.foundation_statuses(result.items)
    return PaginatedResponse[InductionEntryResponse].build(
        [await service.to_response(e, foundation_status=foundation.get(e.id)) for e in result.items],
        result.total,
        result.page,
        result.page_size,
    )


# Declared before /{entry_id}: FastAPI matches in order, so the dynamic route
# would otherwise swallow "stats" and try to parse it as a UUID.
@router.get("/stats", response_model=InductionEntryStatsResponse)
async def entry_stats(
    status: InductionStatus = InductionStatus.PENDING_INDUCTION,
    # The same filter row the table reads, so the cards count the rows
    # underneath them rather than the whole board. A card saying 30 above a
    # table showing 2 is not a summary, it's a contradiction.
    filters: BoardFilters = Depends(),
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> InductionEntryStatsResponse:
    # Scope comes from the actor's role, not a query param, so a Section Admin
    # can't widen it - same rule the lead stats endpoint follows.
    scope = await get_actor_scope(actor)
    return InductionEntryStatsResponse(
        **await InductionEntryService().stats(
            status=status, search=filters.search, filters=filters.query(scope=scope)
        )
    )


@router.get("/deleted", response_model=PaginatedResponse[DeletedInductionEntryResponse])
async def list_deleted_entries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_DELETE)),
) -> PaginatedResponse[DeletedInductionEntryResponse]:
    """The Induction board's Deleted History - see the /leads/deleted route."""
    params = PaginationParams(page=page, page_size=page_size, search=search)
    scope = await get_actor_scope(actor)
    return await InductionEntryService().list_deleted(params, scope=scope)


@router.get("/filter-options")
async def filter_options(
    status: InductionStatus = InductionStatus.PENDING_INDUCTION,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> dict:
    """Distinct values present in the data, so the filter row only ever offers
    options that actually match something. Scoped like the list is, or a
    Section Admin's filters would offer values only other sections have - and
    narrowed to the open tab, or the pending tab would offer values that only
    moved entries carry."""
    scope = await get_actor_scope(actor)
    return await InductionEntryService().filter_options(section=scope, status=status)


@router.get("/batch-options", response_model=list[str])
async def batch_options(
    actor: User = Depends(RequirePermissions(Permissions.LEAD_ANALYTICS_VIEW)),
) -> list[str]:
    """The batches in the data, for the Statistics board's Batch filter. Apart
    from /filter-options, which is the Lead Dashboard's: that one is behind
    leads.view and covers one of its tabs at a time."""
    return await InductionEntryService().batch_options()


@router.get("/analytics", response_model=InductionAnalyticsResponse)
async def analytics(
    dimension: Literal["category", "call_remark", "sales_person", "lead_source"] = "category",
    # The dashboard's filter rail, applied inside the aggregation so every
    # view on the canvas counts the same population.
    date_from: date | None = None,
    date_to: date | None = None,
    section: str | None = None,
    # Which foundation class group, the same equality match the board's own
    # Group filter makes.
    foundation_group: int | None = Query(default=None, ge=1, le=MAX_FOUNDATION_GROUP),
    batch: str | None = None,
    # A clicked summary card: narrows every figure to the candidates who moved
    # to Foundation, or the ones who quit.
    outcome: Literal["moved", "quit"] | None = None,
    # The Statistics board's own permission, not leads.view: it is a menu of
    # its own, so withholding it in the role editor has to actually withhold
    # the numbers rather than only hide the link to them.
    actor: User = Depends(RequirePermissions(Permissions.LEAD_ANALYTICS_VIEW)),
) -> InductionAnalyticsResponse:
    """Counts per distinct value of one induction-form field, for the analytics
    board.

    The Literal is the outer half of the guard on which fields are groupable -
    it turns an unknown dimension into a 422 at the edge rather than letting it
    reach the service. The service keeps its own closed map regardless, since it
    is callable from elsewhere.

    Declared before /{entry_id}, like the other fixed segments, or the dynamic
    route swallows "analytics" and tries to parse it as a UUID. Scoped from the
    actor's role for the same reason the list is - a Section Admin's numbers
    must cover their own section, not everyone's.
    """
    scope = await get_actor_scope(actor)
    data = await InductionEntryService().analytics(
        dimension,
        section=scope or section,
        date_from=date_from,
        date_to=date_to,
        foundation_group=foundation_group,
        batch=batch,
        outcome=outcome,
    )
    return InductionAnalyticsResponse(**data)


@router.get("/{entry_id}", response_model=InductionEntryResponse)
async def get_entry(
    entry_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_VIEW)),
) -> InductionEntryResponse:
    service = InductionEntryService()
    return await service.to_response(await service.get(entry_id))


@router.put("/{entry_id}", response_model=InductionEntryResponse)
async def update_entry(
    entry_id: uuid.UUID,
    payload: InductionEntryUpdate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> InductionEntryResponse:
    service = InductionEntryService()
    return await service.to_response(await service.update(entry_id, payload, actor_id=actor.id))


@router.put("/{entry_id}/details", response_model=InductionEntryResponse)
async def update_entry_details(
    entry_id: uuid.UUID,
    payload: InductionDetailsUpdate,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_UPDATE)),
) -> InductionEntryResponse:
    """The post-call update form. Separate from PUT /{entry_id}, which edits
    the entry's own fields - these are the four extra pages and they save
    independently of them."""
    service = InductionEntryService()
    return await service.to_response(await service.update_details(entry_id, payload, actor_id=actor.id))


@router.delete("/{entry_id}", response_model=MessageResponse)
async def delete_entry(
    entry_id: uuid.UUID,
    payload: InductionEntryDelete,
    actor: User = Depends(RequirePermissions(Permissions.LEADS_DELETE)),
) -> MessageResponse:
    await InductionEntryService().delete(entry_id, reason=payload.reason, actor_id=actor.id)
    return MessageResponse(message="Induction entry deleted successfully.")
