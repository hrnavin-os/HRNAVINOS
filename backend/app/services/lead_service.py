"""Business logic for the Lead Management (CRM / Pre-Sales) module."""
import logging
import re
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import List

from fastapi import UploadFile

from app.config.settings import settings
from app.database.base import utcnow
from app.exceptions.base import BadRequestError, ForbiddenError, NotFoundError
from app.models.enums import (
    InstallmentPaymentMode,
    LeadSource,
    LeadStatus,
    NotificationCategory,
    NotificationType,
    PaymentCallRemark,
    PaymentEntryKind,
    PaymentMethod,
)
from app.models.induction_entry import InductionEntry, batch_label, lead_batch_label, parse_batch
from app.models.lead import FollowUpEntry, Lead, PaymentInstallment, RemarkEntry
from app.models.notification import Notification
from app.permissions.permission_codes import Permissions
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.foundation_form_config_repository import FoundationFormConfigRepository
from app.repositories.induction_entry_repository import InductionEntryRepository
from app.repositories.lead_repository import LeadRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.permission_repository import PermissionRepository
from app.repositories.program_repository import ProgramRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.lead_schema import (
    DeletedLeadResponse,
    FollowUpEntryResponse,
    LeadAssign,
    LeadBalanceUpdate,
    LeadCreate,
    LeadPlanAssign,
    LeadRejoin,
    LeadRemarkCreate,
    LeadRemarkResponse,
    LeadRemarkUpdate,
    LeadResponse,
    LeadStatsResponse,
    LeadTimelineEntryResponse,
    LeadUpdate,
    PaymentInstallmentResponse,
)
from app.services.audit_service import AuditService
from app.services.foundation_group_sync import mirror_group_move
from app.services.rejoin_sync import mirror_rejoin
from app.services.foundation_form_answers import derive_answers
from app.services.foundation_form_pricing import build_payment_expected_summary, plan_fee
from app.services.payment_ledger import (
    AWAITING_FINANCE,
    BATCH_PAYMENT_AWAITING,
    GST_RATE,
    RECEIVED_KINDS,
    STUDENT_PORTAL_PAYMENT,
    TOKEN_LABEL,
    awaiting_finance,
    balance_of,
    fee_of,
    gst_on,
    is_student_portal_payment,
    rebalance,
    received_of,
    to_ledger,
    token_of,
)
from app.services.reminder_service import ReminderService
from app.services.storage_service import StorageService
from app.models.foundation_group import pop_group_move
from app.schemas.foundation_group_schema import FoundationGroupMoveSchema
from app.schemas.rejoin_schema import resolve_rejoin_update
from app.utils.contact_rules import check_mobile, check_name
from app.utils.phone import normalize_phone


# More than this on one installment is a mistake, not evidence.
logger = logging.getLogger(__name__)

MAX_INSTALLMENT_PROOFS = 10

# Money received across a lead's installments, in the database - the aggregate
# form of PaymentInstallment.collected: a paid installment counts what was
# received (the fee, on ones saved before part-payments), an unpaid one only a
# part-payment recorded against it.
_INSTALLMENTS_COLLECTED = {
    "$reduce": {
        "input": {"$ifNull": ["$installments", []]},
        "initialValue": 0.0,
        "in": {
            "$add": [
                "$$value",
                {
                    "$toDouble": {
                        "$cond": [
                            "$$this.paid",
                            {"$ifNull": ["$$this.received_amount", {"$ifNull": ["$$this.amount", 0]}]},
                            {
                                "$cond": [
                                    {"$ne": [{"$ifNull": ["$$this.mode", None]}, None]},
                                    {"$ifNull": ["$$this.received_amount", 0]},
                                    0,
                                ]
                            },
                        ]
                    }
                },
            ]
        },
    }
}

# What the Foundation board's search box matches against - the table and the
# stat cards both, so they agree on who a search found.
LEAD_SEARCH_FIELDS = ["name", "phone", "email", "course_interest"]


class LeadService:
    def __init__(self) -> None:
        self.leads = LeadRepository()
        self.induction_entries = InductionEntryRepository()
        self.users = UserRepository()
        self.audit = AuditService()
        self.audit_logs = AuditLogRepository()
        self.storage = StorageService()
        self.foundation_form_config = FoundationFormConfigRepository()
        self.programs = ProgramRepository()
        self.roles = RoleRepository()
        self.notifications = NotificationRepository()
        self.permissions = PermissionRepository()

    async def to_response(self, lead: Lead) -> LeadResponse:
        assignee = await self.users.get_by_id(lead.assigned_to) if lead.assigned_to else None
        assigned_to_name = f"{assignee.first_name} {assignee.last_name}".strip() if assignee else None
        entry = await InductionEntry.get(lead.induction_entry_id) if lead.induction_entry_id else None
        return LeadResponse(
            id=lead.id,
            name=lead.name,
            email=lead.email,
            phone=lead.phone,
            induction_entry_id=lead.induction_entry_id,
            induction_matched=lead.induction_entry_id is not None,
            source=lead.source,
            status=lead.status,
            course_interest=lead.course_interest,
            batch_preference=lead.batch_preference,
            payment_expected=lead.payment_expected,
            notes=lead.notes,
            assigned_to=lead.assigned_to,
            assigned_to_name=assigned_to_name,
            follow_up_at=lead.follow_up_at,
            follow_up_history=[
                FollowUpEntryResponse(
                    scheduled_at=entry.scheduled_at, created_at=entry.created_at, remarks=entry.remarks
                )
                for entry in sorted(lead.follow_up_history, key=lambda e: e.created_at, reverse=True)
            ],
            payment_image_url=lead.payment_image_url,
            paid_amount=lead.paid_amount,
            payment_mode=lead.payment_mode,
            reviewed=lead.reviewed,
            raw_form_data=lead.raw_form_data,
            program_interest=lead.program_interest,
            payment_plan=lead.payment_plan,
            section=lead.section,
            remarks=lead.remarks,
            remark_entries=self._remark_responses(lead),
            payment_option=lead.payment_option,
            payment_call_remarks=lead.payment_call_remarks,
            paying_amount=lead.paying_amount,
            qr_code=lead.qr_code,
            batch_number=lead.batch_number,
            induction_batch=batch_label(entry.batch_number) if entry else None,
            batch=lead_batch_label(entry.batch_number if entry else None, lead.batch_number),
            rejoin_batch=lead.rejoin_batch,
            # Spaces tidied the way the filter's options are, so the column
            # and the dropdown name a source the same way.
            lead_source=(" ".join(entry.lead_source.split()) or None) if entry and entry.lead_source else None,
            foundation_group=lead.foundation_group,
            foundation_group_history=FoundationGroupMoveSchema.of(lead.foundation_group_history),
            group_assigned_at=lead.group_assigned_at,
            lost_reason=lead.lost_reason,
            lost_at=lead.lost_at,
            finance_approved_at=lead.finance_approved_at,
            finance_approved_by_name=lead.finance_approved_by_name,
            student_code=lead.student_code,
            installments=[
                PaymentInstallmentResponse(
                    kind=installment.kind,
                    label=installment.label,
                    amount=installment.amount,
                    received_amount=installment.received_amount,
                    gst_rate=installment.gst_rate,
                    gst_amount=installment.gst_amount,
                    mode=installment.mode,
                    qr_code=installment.qr_code,
                    transaction_id=installment.transaction_id,
                    upi_id=installment.upi_id,
                    proof_url=installment.proof_url,
                    proof_urls=installment.all_proofs(),
                    remarks=installment.remarks,
                    scheduled_at=installment.scheduled_at,
                    paid=installment.paid,
                    paid_at=installment.paid_at,
                    finance_approved_at=installment.finance_approved_at,
                    finance_approved_by_name=installment.finance_approved_by_name,
                    finance_rejected_at=installment.finance_rejected_at,
                    finance_rejected_by_name=installment.finance_rejected_by_name,
                    finance_rejected_reason=installment.finance_rejected_reason,
                    submitted_by_student=installment.submitted_by_student,
                    recorded_by=installment.recorded_by,
                    recorded_by_name=installment.recorded_by_name,
                    payment_type=installment.payment_type,
                )
                for installment in lead.installments
            ],
            created_at=lead.created_at,
            updated_at=lead.updated_at,
        )

    async def create(self, data: LeadCreate, *, actor_id: uuid.UUID | None, scope: str | None = None) -> Lead:
        if data.assigned_to and not await self.users.get_by_id(data.assigned_to):
            raise NotFoundError("Specified assignee does not exist.")

        # The Create Lead form asks the Foundation Form's questions, so a lead
        # keyed in by hand has to end up carrying what a submitted one does:
        # the course name behind the chosen program, the installment schedule
        # its plan generates, and the answer snapshot Form Check reads back.
        # Derived by the same code the public form uses, not a second copy of
        # it - see app/services/foundation_form_answers.py.
        config = await self.foundation_form_config.get_or_create()
        derived = await derive_answers(
            config=config,
            programs=self.programs,
            name=data.name,
            mobile_number=data.phone,
            email=data.email,
            program_interest=data.program_interest,
            payment_plan=data.payment_plan,
            payment_timeline=data.payment_timeline,
            queries=data.notes,
            custom_fields=data.custom_fields,
        )
        # The snapshot always contains the name and number it was keyed from,
        # so it is only worth storing once something else was actually asked -
        # otherwise every minimally-created lead carries a Form Check panel
        # that says nothing the row doesn't already show.
        answered_form = any(
            (data.email, data.program_interest, data.payment_timeline, data.notes, data.custom_fields)
        )

        lead = Lead(
            **data.model_dump(
                exclude={
                    "course_interest",
                    "payment_expected",
                    "payment_timeline",
                    "custom_fields",
                    "is_rejoin",
                    "rejoin_batch",
                }
            ),
            rejoin_batch=data.old_batch,
            # The program is the authority on the course whenever one was
            # picked; a bare course_interest is only used when it wasn't.
            course_interest=derived.course_interest or data.course_interest,
            payment_expected=derived.payment_expected or data.payment_expected,
            installments=derived.installments,
            raw_form_data=derived.raw_form_data if answered_form else None,
            # Set here too, not just on the public form, so a hand-keyed lead
            # still participates in mobile-number matching - otherwise a later
            # Foundation Form submission would create a duplicate beside it.
            phone_normalized=normalize_phone(data.phone),
            created_by=actor_id,
            updated_by=actor_id,
        )
        # A section-scoped actor can only ever create leads in their own
        # section, regardless of what (if anything) the client sent.
        if scope is not None:
            lead.section = scope
        await self.leads.create(lead)
        await self.audit.record(user_id=actor_id, action="CREATE", entity_type="Lead", entity_id=str(lead.id))
        return lead

    async def get(self, lead_id: uuid.UUID, *, scope: str | None = None) -> Lead:
        lead = await self.leads.get_by_id(lead_id)
        if not lead:
            raise NotFoundError("Lead not found.")
        # A student-portal purchase has no section; a section-scoped Finance
        # user approves it all the same (see STUDENT_PORTAL_PAYMENT).
        if scope is not None and lead.section != scope and not is_student_portal_payment(lead):
            raise ForbiddenError("This lead belongs to a different section.")
        return lead

    async def list(
        self,
        params: PaginationParams,
        *,
        status: str | None = None,
        assigned_to: uuid.UUID | None = None,
        source: LeadSource | None = None,
        section: str | None = None,
        section_scope: str | None = None,
        course_interest: str | None = None,
        payment_plan: str | None = None,
        payment_call_remarks: str | None = None,
        qr_code: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        induction_matched: bool | None = None,
        foundation_group: int | None = None,
        lead_source: str | None = None,
        sales_person: str | None = None,
        batch: str | None = None,
        finance_approved: bool | None = None,
        awaiting_finance: bool = False,
        finance_from: date | None = None,
        finance_to: date | None = None,
    ) -> PaginatedResponse:
        # See LeadRepository.count_total for why this isn't a plain "reviewed": True.
        filters = {"reviewed": {"$ne": False}}
        # The Finance page's Approved Students tab. `$eq: None` also matches
        # leads from before the field, where the key is absent.
        if finance_approved is not None:
            filters["finance_approved_at"] = {"$ne": None} if finance_approved else {"$eq": None}
        if status:
            filters["status"] = status
        if assigned_to:
            filters["assigned_to"] = assigned_to
        if source:
            filters["source"] = source
        # A section-scoped actor's results are always forced to their own
        # section, regardless of any section filter the client passed.
        # On the Finance page's two tabs that section also lets in the
        # student-portal purchases, which have none - added below, with the
        # tabs' own filters. Other boards stay kept to it.
        finance_tab = bool(awaiting_finance or finance_approved)
        if section_scope is not None:
            if not finance_tab:
                filters["section"] = section_scope
        elif section:
            filters["section"] = section
        filters.update(
            self._board_filters(
                course_interest=course_interest,
                payment_plan=payment_plan,
                payment_call_remarks=payment_call_remarks,
                qr_code=qr_code,
                date_from=date_from,
                date_to=date_to,
                foundation_group=foundation_group,
                induction_entry_ids=await self._induction_entry_ids(lead_source, sales_person),
                batch_condition=await self._batch_condition(batch),
            )
        )
        # Separates leads that came across from an induction call from those
        # whose number never appeared in Induction. `$eq: None` rather than a
        # bare None so it also matches leads created before the field existed,
        # where the key is absent rather than null. Merged into, not written
        # over, the Lead Source and Sales Person filters' `$in`, which sets the
        # same key.
        if induction_matched is not None:
            filters.setdefault("induction_entry_id", {})["$ne" if induction_matched else "$eq"] = None
        # The Finance page's two tabs. A student with a payment waiting is on
        # Awaiting Approval until it is dealt with, and not on Approved
        # Students as well - a lead is never on both. Under $and, beside the
        # Batch filter, because search adds an $or of its own.
        if section_scope is not None and finance_tab:
            filters.setdefault("$and", []).append({"$or": [{"section": section_scope}, STUDENT_PORTAL_PAYMENT]})
        if awaiting_finance:
            filters.setdefault("$and", []).append(AWAITING_FINANCE)
        if finance_approved:
            filters.setdefault("$and", []).append({"$nor": [BATCH_PAYMENT_AWAITING]})
        search = params.search
        if finance_tab:
            filters.setdefault("$and", []).extend(
                await self._finance_tab_filters(
                    awaiting=awaiting_finance,
                    date_from=finance_from,
                    date_to=finance_to,
                    qr_code=filters.pop("qr_code", None),
                    search=search,
                )
            )
            search = None
            if not filters["$and"]:
                del filters["$and"]
        # Second place the reminder sweep is driven from, besides the
        # notification poll. That poll only happens while the bell is on
        # screen, which is a Section Admin on the Foundation board - so a
        # follow-up set by an Admin could sit due indefinitely with nobody in
        # that particular seat to trigger it. Anyone opening the board runs it
        # now. Throttled per worker, so the extra call sites cost nothing.
        await ReminderService().sweep_if_due()

        items, total = await self.leads.list(
            page=params.page,
            page_size=params.page_size,
            search=search,
            search_fields=LEAD_SEARCH_FIELDS,
            sort_by=params.sort_by,
            sort_order=params.sort_order,
            filters=filters or None,
        )
        return PaginatedResponse.build(items, total, params.page, params.page_size)

    async def _finance_tab_filters(
        self,
        *,
        awaiting: bool,
        date_from: date | None,
        date_to: date | None,
        qr_code: str | None,
        search: str | None,
    ) -> List[dict]:
        """The Finance page's filters that read what its own columns show,
        rather than what the Foundation board's do - each a Mongo condition.

        The date is the one in the tab's date column: when Finance approved, on
        Approved Students; on Awaiting Approval the day the lead came in, or for
        a student already in class the day of the payment being checked. The QR
        code is any account on the lead's payments, since the column lists them
        all and the lead itself keeps only the latest. The search also finds a
        Student ID and a payment's transaction ID.
        """
        conditions: List[dict] = []
        if date_from or date_to:
            # Days in the institute's zone, as the column shows them; a
            # timestamp is stored in UTC.
            offset = timedelta(minutes=settings.MEET_UTC_OFFSET_MINUTES)
            instants: dict[str, datetime] = {}
            days: dict[str, datetime] = {}
            if date_from:
                instants["$gte"] = datetime.combine(date_from, time.min) - offset
                days["$gte"] = datetime.combine(date_from, time.min)
            if date_to:
                instants["$lt"] = datetime.combine(date_to + timedelta(days=1), time.min) - offset
                days["$lte"] = datetime.combine(date_to, time.min)
            if awaiting:
                unchecked = BATCH_PAYMENT_AWAITING["installments"]["$elemMatch"]
                conditions.append(
                    {
                        "$or": [
                            {"status": LeadStatus.FINANCIAL_APPROVAL.value, "created_at": instants},
                            {
                                "status": LeadStatus.BATCH_CONFIRMATION.value,
                                "installments": {"$elemMatch": {**unchecked, "paid_at": days}},
                            },
                        ]
                    }
                )
            else:
                conditions.append({"finance_approved_at": instants})
        if qr_code:
            conditions.append({"$or": [{"qr_code": qr_code}, {"installments.qr_code": qr_code}]})
        if search and search.strip():
            match = {"$regex": re.escape(search.strip()), "$options": "i"}
            fields = (*LEAD_SEARCH_FIELDS, "student_code", "installments.transaction_id")
            conditions.append({"$or": [{field: match} for field in fields]})
        return conditions

    async def list_pending_review(self) -> List[Lead]:
        return await self.leads.list_pending_review()

    async def review(
        self, lead_id: uuid.UUID, data: LeadUpdate, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        """Apply the Pre Sales staffer's corrections to a Form Check submission
        and admit it into the normal pipeline (visible in Leads / New Lead)."""
        lead = await self.get(lead_id, scope=scope)
        if data.status is not None:
            self._validate_stage_transition(lead, data.status)
        update_data = data.model_dump(exclude_unset=True)
        rejoin_answered = resolve_rejoin_update(update_data)
        update_data["reviewed"] = True
        update_data["updated_by"] = actor_id
        # Not a lead field - it goes on the follow-up's history entry.
        follow_up_remarks = (update_data.pop("follow_up_remarks", None) or "").strip() or None
        if update_data.get("follow_up_at"):
            lead.follow_up_history.insert(
                0,
                FollowUpEntry(
                    scheduled_at=update_data["follow_up_at"], created_by=actor_id, remarks=follow_up_remarks
                ),
            )
        # A move between foundation class groups is recorded rather than just
        # written, so the board can say a student was moved. The name lookup is
        # guarded because it costs a query and almost no edit touches the group.
        moved = (
            pop_group_move(
                lead, update_data, actor_id=actor_id, actor_name=await self._actor_name(actor_id)
            )
            if "foundation_group" in update_data or "foundation_group_direct" in update_data
            else None
        )
        await self.leads.update(lead, update_data)
        # The induction entry this lead came from carries the group as well,
        # and the attendance roll reads it off there.
        if moved:
            await mirror_group_move(lead, actor_id=actor_id, actor_name=await self._actor_name(actor_id))
        if rejoin_answered:
            await mirror_rejoin(lead, actor_id=actor_id)
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            # The move beside the plain field writes: what the log wants is
            # where the student went, not the whole history behind it.
            changes={**update_data, **({"foundation_group": moved} if moved else {})},
        )
        return lead

    async def finance_leads(
        self,
        *,
        section: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        foundation_group: int | None = None,
        batch: str | None = None,
    ) -> "list[Lead]":  # quoted: `list` is this class's own method here
        """Everyone whose money Finance has approved or is still approving - the
        population the Statistics Finance tab reads.

        Unpaginated: the tab totals the lot, and a page of it would total a
        page. It is the Foundation intake at two stages, which is hundreds, not
        tens of thousands.
        """
        filters = {
            "is_deleted": False,
            "reviewed": {"$ne": False},
            "status": {"$in": [LeadStatus.FINANCIAL_APPROVAL, LeadStatus.BATCH_CONFIRMATION]},
            **self._board_filters(
                date_from=date_from,
                date_to=date_to,
                foundation_group=foundation_group,
                batch_condition=await self._batch_condition(batch),
            ),
        }
        if section:
            filters["section"] = section
        return await Lead.find(filters).sort("-created_at").to_list()

    @staticmethod
    def _board_filters(
        *,
        status: str | None = None,
        course_interest: str | None = None,
        payment_plan: str | None = None,
        payment_call_remarks: str | None = None,
        qr_code: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        foundation_group: int | None = None,
        induction_entry_ids: "list[uuid.UUID] | None" = None,  # quoted: `list` is a method here
        batch_condition: dict | None = None,
        search: str | None = None,
    ) -> dict:
        """The Foundation board's filter row as a Mongo filter - one copy, read
        by both the table and the stat cards above it, so a filter can't narrow
        one and leave the other counting everybody."""
        filters: dict = {}
        if status:
            filters["status"] = status
        if course_interest:
            filters["course_interest"] = course_interest
        # The two manual payment columns on the board. Both are stored on the
        # lead as plain enum values, so filtering is an equality match - a lead
        # with neither set simply never matches, which is what "show me the
        # two-shot leads" means.
        if payment_plan:
            filters["payment_plan"] = payment_plan
        if payment_call_remarks:
            filters["payment_call_remarks"] = payment_call_remarks
        # Which QR account the lead paid into. The board's QR-Code menu is what
        # writes it, so the same exact match finds everyone on one account.
        if qr_code:
            filters["qr_code"] = qr_code
        if date_from or date_to:
            created_range: dict[str, datetime] = {}
            if date_from:
                created_range["$gte"] = datetime.combine(date_from, time.min)
            if date_to:
                created_range["$lte"] = datetime.combine(date_to, time.max)
            filters["created_at"] = created_range
        # Which foundation class group the lead is in. A stored field since the
        # group became something the office decides rather than something the
        # created_at date implies, so this is a plain equality match and no
        # longer has to be composed around the date range above.
        if foundation_group:
            filters["foundation_group"] = foundation_group
        # The Lead Source and Sales Person filters, already resolved to the
        # induction entries carrying them (see _induction_entry_ids). None is
        # "not filtering"; an empty list is a source or person nobody's entry
        # has, which matches no lead - as it should.
        if induction_entry_ids is not None:
            filters["induction_entry_id"] = {"$in": induction_entry_ids}
        # The Batch filter, already resolved by _batch_condition. Under $and
        # rather than merged in: it is an $or over induction_entry_id, the key
        # the filters above set, and search adds an $or of its own.
        if batch_condition is not None:
            filters["$and"] = [batch_condition]
        # The same match the table's search box makes (BaseRepository._build_query).
        if search:
            pattern = re.escape(search)
            filters["$or"] = [{field: {"$regex": pattern, "$options": "i"}} for field in LEAD_SEARCH_FIELDS]
        return filters

    async def stats(
        self,
        *,
        section: str | None = None,
        status: str | None = None,
        course_interest: str | None = None,
        payment_plan: str | None = None,
        payment_call_remarks: str | None = None,
        qr_code: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        foundation_group: int | None = None,
        lead_source: str | None = None,
        sales_person: str | None = None,
        batch: str | None = None,
        search: str | None = None,
    ) -> LeadStatsResponse:
        # Whatever the board's filter row is set to, so the cards move with the
        # table. Not the section: that is what the cards themselves pick, and
        # passing it would zero every section card but the selected one.
        narrow = self._board_filters(
            status=status,
            course_interest=course_interest,
            payment_plan=payment_plan,
            payment_call_remarks=payment_call_remarks,
            qr_code=qr_code,
            date_from=date_from,
            date_to=date_to,
            foundation_group=foundation_group,
            induction_entry_ids=await self._induction_entry_ids(lead_source, sales_person),
            batch_condition=await self._batch_condition(batch),
            search=search,
        )
        total = await self.leads.count_total(section=section, narrow=narrow)
        by_status = await self.leads.count_by_status(section=section, narrow=narrow)
        # The section breakdown only makes sense for the unscoped "All
        # Sections" view - once a caller is already looking at one section's
        # stage counts, there's nothing else to break down by section.
        by_section = await self.leads.count_by_section_all(narrow=narrow) if section is None else {}
        return LeadStatsResponse(
            total=total,
            by_status=by_status,
            by_section=by_section,
            by_induction_match=await self.leads.count_by_induction_match(),
        )

    async def whatsapp_counts(
        self,
        *,
        section: str | None = None,
        status: str | None = None,
        course_interest: str | None = None,
        payment_plan: str | None = None,
        payment_call_remarks: str | None = None,
        qr_code: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        foundation_group: int | None = None,
        lead_source: str | None = None,
        sales_person: str | None = None,
        batch: str | None = None,
        search: str | None = None,
    ) -> dict[str, int]:
        """Of the rows the Foundation table matches, how many have joined the
        WhatsApp group and how many haven't.

        Takes the table's own parameters, stage included, rather than the stat
        cards': the count sits in the column's header, so it has to describe
        the rows under that header.
        """
        narrow = self._board_filters(
            status=status,
            course_interest=course_interest,
            payment_plan=payment_plan,
            payment_call_remarks=payment_call_remarks,
            qr_code=qr_code,
            date_from=date_from,
            date_to=date_to,
            foundation_group=foundation_group,
            induction_entry_ids=await self._induction_entry_ids(lead_source, sales_person),
            batch_condition=await self._batch_condition(batch),
            search=search,
        )
        total = await self.leads.count_total(section=section, narrow=narrow)
        added = await self.leads.count_total(
            section=section, narrow={**narrow, "group_assigned_at": {"$ne": None}}
        )
        return {"added": added, "not_added": total - added}

    # The four dimensions the Foundation half of the Statistics board breaks
    # leads down by. A closed map rather than a field name taken from the query
    # string: the value is interpolated straight into a $group _id, so anything
    # reachable from the caller would be a way to read fields this endpoint
    # never meant to expose. Adding a dimension means adding it here on purpose.
    #
    # "batch" is absent because it is read through the lead's induction entry,
    # in _batch_analytics below.
    _ANALYTICS_FIELDS = {
        "course": "$course_interest",
        # The board's "Payment Method" column is payment_plan, so the dimension
        # is named for the field and labelled for the column.
        "payment_plan": "$payment_plan",
        "payment_call_remarks": "$payment_call_remarks",
    }

    def _analytics_match(
        self,
        section: str | None,
        date_from: date | None,
        date_to: date | None,
        outcome: str | None = None,
        *,
        foundation_group: int | None = None,
        extra_condition: dict | None = None,
    ) -> dict:
        """The one population every Foundation view on the canvas is drawn from.

        Unreviewed imports are held out, exactly as they are on the board: a row
        still waiting in Form Check isn't a lead yet, and counting it here would
        make the board disagree with the board.

        `outcome` is a clicked summary card - Batch confirmed, Quit, or
        Collected - and narrows the population to the leads that card counts.
        """
        match: dict = {"is_deleted": False, "reviewed": {"$ne": False}}
        if outcome is not None:
            outcome_match = self._OUTCOME_MATCH.get(outcome)
            if outcome_match is None:
                raise BadRequestError(f"Unknown outcome '{outcome}'.")
            match.update(outcome_match)
        if section:
            match["section"] = section
        if foundation_group:
            match["foundation_group"] = foundation_group
        # The Batch and Sales Person filters, already resolved by
        # _analytics_condition. Under $and as in _board_filters: the batch one
        # is an $or of its own.
        if extra_condition is not None:
            match["$and"] = [extra_condition]
        window: dict = {}
        if date_from:
            window["$gte"] = datetime.combine(date_from, time.min)
        if date_to:
            # Leads carry a full timestamp rather than a midnight date, so the
            # upper bound is the end of the day - at midnight the filter would
            # drop everything that arrived after 00:00 on its own last day.
            window["$lte"] = datetime.combine(date_to, time.max)
        if window:
            match["created_at"] = window
        return match

    async def _analytics_condition(self, batch: str | None, sales_person: str | None) -> dict | None:
        """The filters that take a lookup to resolve - which batch, and who
        brought the lead in - as one condition for _analytics_match."""
        conditions = []
        if (in_batch := await self._batch_condition(batch)) is not None:
            conditions.append(in_batch)
        # The leads matched to a call that person took, as on the Lead Dashboard.
        if (entry_ids := await self._induction_entry_ids(None, sales_person)) is not None:
            conditions.append({"induction_entry_id": {"$in": entry_ids}})
        return {"$and": conditions} if conditions else None

    # Counted per row beside the total, because a bare count of leads answers
    # nothing on its own. Batch Confirmation is the end of the pipeline and Lost
    # is the exit from it; `collected` is what was actually typed against those
    # leads as paid. Written once here rather than inline at each use, so the
    # breakdown and the headline figures cannot drift apart.
    _ANALYTICS_MEASURES = {
        "count": {"$sum": 1},
        "confirmed": {"$sum": {"$cond": [{"$eq": ["$status", LeadStatus.BATCH_CONFIRMATION.value]}, 1, 0]}},
        "lost": {"$sum": {"$cond": [{"$eq": ["$status", LeadStatus.LOST.value]}, 1, 0]}},
        # Decimal128 out of Mongo doesn't add to an int, and this figure feeds a
        # chart rather than an invoice, so it is summed as a double. What the
        # lead's payment collection recorded, where it recorded anything; the
        # board's old Paying Amount field otherwise, which is all the leads
        # from before it went carry. A lead with neither contributes nothing.
        "collected": {
            "$sum": {
                "$let": {
                    "vars": {"recorded": _INSTALLMENTS_COLLECTED},
                    "in": {
                        "$cond": [
                            {"$gt": ["$$recorded", 0]},
                            "$$recorded",
                            {"$toDouble": {"$ifNull": ["$paying_amount", 0]}},
                        ]
                    },
                }
            }
        },
    }

    # The outcomes a Statistics summary card narrows the board to, as $match
    # filters counting exactly what the measures above count - so clicking a
    # card shows the same leads its figure was made of.
    _OUTCOME_MATCH = {
        "confirmed": {"status": LeadStatus.BATCH_CONFIRMATION.value},
        "lost": {"status": LeadStatus.LOST.value},
        # Any money in at all, by the same reading the Collected figure sums.
        "paid": {"$expr": {"$gt": [_ANALYTICS_MEASURES["collected"]["$sum"], 0]}},
    }

    async def analytics(
        self,
        dimension: str,
        *,
        section: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        foundation_group: int | None = None,
        batch: str | None = None,
        sales_person: str | None = None,
        outcome: str | None = None,
    ) -> dict:
        """Counts per distinct value of one Foundation field, with how many of
        each reached Batch Confirmation, how many were lost, and how much has
        been collected against them.

        The Foundation half of what InductionEntryService.analytics does for the
        Induction half, and deliberately the same shape: the Statistics board
        draws both halves with one set of panels, so a row here has to answer
        the same questions a row there does.

        Aggregated in the database rather than by loading every lead - the
        counts are the whole payload, and the board has to keep working at a few
        thousand rows.
        """
        scope = {
            "section": section,
            "date_from": date_from,
            "date_to": date_to,
            "outcome": outcome,
            "foundation_group": foundation_group,
            # Resolved once, for the breakdown and the period arrows both.
            "extra_condition": await self._analytics_condition(batch, sales_person),
        }
        if dimension == "batch":
            return await self._batch_analytics(**scope)

        field = self._ANALYTICS_FIELDS.get(dimension)
        if field is None:
            raise BadRequestError(f"Unknown analytics dimension '{dimension}'.")

        rows = await Lead.aggregate(
            [
                {"$match": self._analytics_match(**scope)},
                {"$group": {"_id": field, **self._ANALYTICS_MEASURES}},
                {"$sort": {"count": -1}},
            ]
        ).to_list()

        return await self._analytics_response(
            dimension,
            [
                {
                    # Leads nobody has set a value on are a named row rather
                    # than a dropped one: how much of the data is missing is the
                    # first thing an analytics view should be honest about.
                    "value": row["_id"] or "Not set",
                    **{key: row[key] for key in self._ANALYTICS_MEASURES},
                }
                for row in rows
            ],
            **scope,
        )

    async def _batch_analytics(
        self,
        *,
        section: str | None,
        date_from: date | None,
        date_to: date | None,
        outcome: str | None = None,
        foundation_group: int | None = None,
        extra_condition: dict | None = None,
    ) -> dict:
        """Leads per batch - the batch number entered on the Induction form.

        Read through the lead's induction entry, falling back to the batch
        typed on the lead when it has none (see lead_batch_label), so this
        chart counts the same batch every board shows.

        Batch numbers nobody is in between the first and the last are filled
        in at zero rather than left out: a gap in the intake is a finding, and
        a chart that skips it draws a straight line across it.
        """
        scope = {
            "section": section,
            "date_from": date_from,
            "date_to": date_to,
            "outcome": outcome,
            "foundation_group": foundation_group,
            "extra_condition": extra_condition,
        }
        rows = await Lead.aggregate(
            [
                {"$match": self._analytics_match(**scope)},
                {
                    "$lookup": {
                        "from": InductionEntry.Settings.name,
                        "localField": "induction_entry_id",
                        "foreignField": "_id",
                        "as": "_induction",
                    }
                },
                {
                    "$group": {
                        "_id": {
                            "induction": {"$arrayElemAt": ["$_induction.batch_number", 0]},
                            "typed": "$batch_number",
                        },
                        **self._ANALYTICS_MEASURES,
                    }
                },
            ]
        ).to_list()

        # Several (induction, typed) pairs name the same batch - "20" typed and
        # 20 from Induction are both Batch-20 - so they are merged here.
        by_label: dict[str, dict] = {}
        for row in rows:
            label = lead_batch_label(row["_id"].get("induction"), row["_id"].get("typed")) or "Not set"
            merged = by_label.setdefault(label, {key: 0 for key in self._ANALYTICS_MEASURES})
            for key in self._ANALYTICS_MEASURES:
                merged[key] += row[key]

        numbers = [n for n in (parse_batch(label) for label in by_label) if n is not None]
        if numbers:
            for number in range(min(numbers), max(numbers) + 1):
                by_label.setdefault(batch_label(number), {key: 0 for key in self._ANALYTICS_MEASURES})

        items = [
            {"value": label, "order": parse_batch(label), **measures}
            for label, measures in by_label.items()
        ]
        # Sorted biggest-first like every other dimension, so the board's
        # "largest" tile and its ranking read the same way whichever tab is
        # open. The chronological views sort on `order` themselves.
        items.sort(key=lambda item: item["count"], reverse=True)
        return await self._analytics_response("batch", items, **scope)

    async def _analytics_response(
        self,
        dimension: str,
        # typing.List, not list: the class already has a `list` method, which
        # shadows the builtin while the class body is being evaluated.
        items: List[dict],
        *,
        section: str | None,
        date_from: date | None,
        date_to: date | None,
        outcome: str | None = None,
        foundation_group: int | None = None,
        extra_condition: dict | None = None,
    ) -> dict:
        current, comparison = await self._period_comparison(
            section,
            date_from,
            date_to,
            outcome,
            foundation_group=foundation_group,
            extra_condition=extra_condition,
        )
        return {
            "dimension": dimension,
            "total": sum(item["count"] for item in items),
            "current": current,
            "comparison": comparison,
            "items": items,
        }

    async def _period_comparison(
        self,
        section: str | None,
        date_from: date | None,
        date_to: date | None,
        outcome: str | None = None,
        *,
        foundation_group: int | None = None,
        extra_condition: dict | None = None,
    ) -> tuple[dict, dict] | tuple[None, None]:
        """This period's headline figures and the previous period's.

        "Previous" means the window of the same length ending the day before
        this one starts, so a fortnight is compared against the fortnight before
        it rather than against a fixed month.

        With no window set the board totals everything, and there is no period
        before all time - so the trend is measured over the last thirty days
        against the thirty before, and the label says so rather than letting a
        reader take the arrow for a movement in the headline number.
        """
        today = date.today()
        if date_from and date_to:
            span = (date_to - date_from).days + 1
            current = (date_from, date_to)
            label = f"vs previous {span} days"
        elif date_from or date_to:
            # One open end has no length, so there is nothing to step back by.
            return None, None
        else:
            span = 30
            current = (today - timedelta(days=29), today)
            label = "last 30 days vs the 30 before"
        earlier = (current[0] - timedelta(days=span), current[0] - timedelta(days=1))

        scope = {"outcome": outcome, "foundation_group": foundation_group, "extra_condition": extra_condition}
        return (
            {"label": label, **await self._headline(section, *current, **scope)},
            {"label": label, **await self._headline(section, *earlier, **scope)},
        )

    async def _headline(
        self,
        section: str | None,
        start: date,
        end: date,
        *,
        outcome: str | None = None,
        foundation_group: int | None = None,
        extra_condition: dict | None = None,
    ) -> dict:
        """Total, confirmed and lost over one window - the figures the period
        arrows compare, counted the same way the breakdown counts them."""
        rows = await Lead.aggregate(
            [
                {
                    "$match": self._analytics_match(
                        section,
                        start,
                        end,
                        outcome,
                        foundation_group=foundation_group,
                        extra_condition=extra_condition,
                    )
                },
                {
                    "$group": {
                        "_id": None,
                        "total": {"$sum": 1},
                        "confirmed": self._ANALYTICS_MEASURES["confirmed"],
                        "lost": self._ANALYTICS_MEASURES["lost"],
                    }
                },
            ]
        ).to_list()
        row = rows[0] if rows else {}
        return {key: row.get(key, 0) for key in ("total", "confirmed", "lost")}

    async def course_options(self) -> List[str]:
        return await self.leads.distinct_course_interests()

    async def _induction_entry_ids(
        self, lead_source: str | None, sales_person: str | None
    ) -> "list[uuid.UUID] | None":
        """The induction entries with this Lead Source and Sales Person, for
        _board_filters. None when neither is being filtered on.

        Neither is stored on the lead: both are what the Induction Call Form
        recorded for the call the lead was matched to on mobile number, so the
        filter is "leads whose induction entry is one of these". A lead nobody
        matched to an induction call has neither, and never shows under one.
        """
        if not lead_source and not sales_person:
            return None
        return await self.induction_entries.ids_matching(
            lead_source=lead_source or None, sales_person=sales_person or None
        )

    async def lead_source_options(self) -> List[str]:
        """The Lead Sources the board's leads actually came from, for its
        filter - read off the matched induction entries rather than the
        Induction form's configured list, so the filter never offers a source
        that would match nobody on this board."""
        entry_ids = await self.leads.linked_induction_entry_ids()
        return await self.induction_entries.distinct_spellings("lead_source", entry_ids) if entry_ids else []

    async def sales_person_options(self) -> List[str]:
        """The Sales Persons who brought in the board's leads, for its filter -
        read off the matched induction entries, like the Lead Source options."""
        entry_ids = await self.leads.linked_induction_entry_ids()
        return await self.induction_entries.distinct_spellings("sales_person", entry_ids) if entry_ids else []

    async def _batch_condition(self, batch: str | None) -> dict | None:
        """The Batch filter as a Mongo condition, for _board_filters.

        Matches the batch the board's Batch column shows (lead_batch_label):
        the Induction form's batch for a lead that came through Induction, or
        else the one typed on the lead. So a lead is found under its induction
        batch even if a different number was typed on it, and never under the
        typed one. "Batch-30", "30" and a typed "batch 30" are all Batch-30; a
        typed value that isn't a number ("Batch 29B") matches as written.
        """
        if not batch or not batch.strip():
            return None
        number = parse_batch(batch)
        batched = await self.induction_entries.batch_numbers(await self.leads.linked_induction_entry_ids())
        if number is not None:
            typed = rf"^\s*(?:batch\s*-?\s*)?0*{number}\s*$"
            from_induction = [entry_id for entry_id, value in batched.items() if value == number]
        else:
            typed = r"^\s*" + re.escape(batch.strip()) + r"\s*$"
            from_induction = []
        return {
            "$or": [
                {"induction_entry_id": {"$in": from_induction}},
                {
                    # $nin matches a lead with no induction entry too.
                    "induction_entry_id": {"$nin": list(batched)},
                    "batch_number": {"$regex": typed, "$options": "i"},
                },
            ]
        }

    async def batch_options(self) -> List[str]:
        """The batches the board's leads are in, for its Batch filter - each
        named as the Batch column names it, newest batch first, then any typed
        batch that isn't a number. Only batches somebody is in, like the Lead
        Source options, so no option is a dead end."""
        rows = await Lead.aggregate(
            [
                {"$match": {"is_deleted": False, "reviewed": {"$ne": False}}},
                {
                    "$lookup": {
                        "from": InductionEntry.Settings.name,
                        "localField": "induction_entry_id",
                        "foreignField": "_id",
                        "as": "_induction",
                    }
                },
                {
                    "$group": {
                        "_id": {
                            "induction": {"$arrayElemAt": ["$_induction.batch_number", 0]},
                            "typed": "$batch_number",
                        }
                    }
                },
            ]
        ).to_list()
        labels = {
            label
            for row in rows
            if (label := lead_batch_label(row["_id"].get("induction"), row["_id"].get("typed")))
        }
        numbered = sorted((label for label in labels if parse_batch(label) is not None), key=parse_batch, reverse=True)
        others = sorted((label for label in labels if parse_batch(label) is None), key=str.lower)
        return numbered + others

    async def field_options(self, field: str) -> List[str]:
        return await self.leads.distinct_values(field)

    async def course_catalog(self) -> List[str]:
        """The courses a lead can be put on: the active programs, and nothing
        else.

        Not the same list as course_options, which is the distinct values in
        use and is right for a filter - a filter offering a course nobody is on
        would return nothing. Setting one is the opposite case: the whole point
        is to be able to put somebody on a course nobody is on yet.

        Deliberately not padded with values already in the data. Programs
        Management is where the courses are decided, and a dropdown that also
        offered whatever happens to be recorded would quietly re-admit the junk
        from imports and test rows - the list would grow by being wrong rather
        than by anybody adding a course. A lead already carrying a retired
        value still shows it in the cell; it just isn't a thing you can pick.
        """
        return [program.name for program in await self.programs.list_active()]

    # The stages that mean money has come in, so a lead can't enter one until
    # a payment is on record.
    _PAID_STAGES = {
        LeadStatus.TOKEN_AMOUNT: "Token Amount",
        LeadStatus.FINANCIAL_APPROVAL: "Financial Approval",
        LeadStatus.BATCH_CONFIRMATION: "Batch Confirmation",
    }

    # Where a lead is when its token comes in, if recording the token is to
    # move it to Token Amount. Not from the stages after it - a token
    # recorded late doesn't undo Finance's progress - nor from Quit.
    _BEFORE_TOKEN = (LeadStatus.NEW_LEAD, LeadStatus.RNR, LeadStatus.PRE_SCREENING)

    # Where a lead is when recording a payment sends it to Financial Approval.
    # Past it the payment reaches Finance with the lead left where it is (see
    # approve_payment), and a lead at Quit stays quit.
    _BEFORE_FINANCE = (*_BEFORE_TOKEN, LeadStatus.TOKEN_AMOUNT)

    def _validate_stage_transition(self, lead: Lead, new: LeadStatus) -> None:
        """A lead can move to any stage from any other, in either direction -
        a move back still has to say why (see `update`). The one gate left is
        money: Token Amount can't be entered until the token is on record, nor
        Financial Approval and Batch Confirmation until the first payment is.

        There used to be an order as well (Financial Approval only from Follow
        up call, Batch Confirmation only from Financial Approval, and no way
        back out of Batch Confirmation). Section Admins found it got in the way
        of putting a lead where it actually was, and the payment is the part
        that protects anything."""
        if lead.status == new:
            return
        if new == LeadStatus.TOKEN_AMOUNT:
            if token_of(lead.installments) is None:
                raise BadRequestError("Record the token amount before moving this lead to Token Amount.")
        elif new in self._PAID_STAGES:
            self._require_first_payment(lead, self._PAID_STAGES[new])

    def _require_first_payment(self, lead: Lead, stage: str) -> None:
        """Financial Approval means "Finance has seen money" - so at least the
        first payment must be on record before the stage can be entered.

        Deliberately only the *first* payment, not the full fee: EMI and
        two-shot leads are meant to progress mid-plan. Clearing the whole
        balance is a separate, later gate - BatchConfirmationService's
        `fees_cleared` readiness check, which blocks confirming a batch until
        every allocated lead has paid in full.

        Mirrors the two payment representations that `_is_fully_paid` in that
        service also has to handle: a structured installment plan, or the
        older single `paid_amount` field on manually-created leads.
        """
        if lead.installments:
            # A part-payment counts: money has landed, the balance is still due.
            if not lead.installments[0].collected():
                raise BadRequestError(
                    "The first installment must be recorded as paid (amount, mode, reference and proof) "
                    f"before this lead can move to {stage}."
                )
            return
        if lead.paid_amount is None or lead.paid_amount <= 0:
            raise BadRequestError(
                f"Record a payment before moving this lead to {stage} - either assign a payment "
                "plan and collect its first installment, or set the amount received."
            )

    async def update(
        self, lead_id: uuid.UUID, data: LeadUpdate, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        lead = await self.get(lead_id, scope=scope)
        if data.status is not None:
            self._validate_stage_transition(lead, data.status)
        update_data = data.model_dump(exclude_unset=True)
        # Checked only where the value changes: a lead from before the rules can
        # still be worked without its old number being fixed first.
        for field, check in (("name", check_name), ("phone", check_mobile)):
            if update_data.get(field) and update_data[field] != getattr(lead, field):
                try:
                    update_data[field] = check(update_data[field])
                except ValueError as exc:
                    raise BadRequestError(str(exc)) from exc
        # Correcting the number moves the match key with it, so the lead keeps
        # matching on the number it actually has.
        if update_data.get("phone"):
            update_data["phone_normalized"] = normalize_phone(update_data["phone"])
        rejoin_answered = resolve_rejoin_update(update_data)
        # The board's WhatsApp tick writes the same join the HR WhatsApp board
        # records, so the two can't disagree about who is in the group. Ticking
        # a student already in keeps the time they joined.
        if "whatsapp_group_added" in update_data:
            added = bool(update_data.pop("whatsapp_group_added"))
            if added != (lead.group_assigned_at is not None):
                update_data["group_assigned_at"] = utcnow() if added else None
                update_data["whatsapp_handled_by"] = actor_id
        update_data["updated_by"] = actor_id
        # Losing a lead has to say why - otherwise the Lost list records that
        # it happened with no way to tell churn reasons apart afterwards.
        if data.status == LeadStatus.LOST and lead.status != LeadStatus.LOST:
            reason = (data.lost_reason or "").strip()
            if not reason:
                raise BadRequestError("Give a reason when marking a lead as Quit.")
            update_data["lost_reason"] = reason
            update_data["lost_at"] = utcnow()
        # Back for approval: what Finance approved before is not what it is
        # being asked about now, so the lead leaves Approved Students until it
        # is approved again - and is never on both of Finance's tabs at once.
        # Not how a later payment gets approved: that reaches Finance by
        # itself, with the student left in Batch Confirmation (approve_payment).
        if data.status == LeadStatus.FINANCIAL_APPROVAL and lead.status != LeadStatus.FINANCIAL_APPROVAL:
            update_data["finance_approved_at"] = None
            update_data["finance_approved_by"] = None
            update_data["finance_approved_by_name"] = None
        # Not a lead field - it goes to the timeline, not the document.
        back_reason = (update_data.pop("stage_change_reason", None) or "").strip()
        previous_status = lead.status
        stage_changes: dict = {}
        if data.status is not None and data.status != previous_status:
            stage_changes["previous_status"] = previous_status
            # Moving a lead back undoes progress somebody recorded, so it has to
            # say why - and the why is what the timeline shows beside the move.
            if self._is_stage_reversal(previous_status, data.status):
                if not back_reason:
                    raise BadRequestError("Give a reason for moving this lead back to an earlier stage.")
                stage_changes["reason"] = back_reason
        # The fees follow the course: see _follow_course_to_program.
        repriced = (
            await self._follow_course_to_program(lead, update_data["course_interest"])
            if "course_interest" in update_data
            else {}
        )
        # Not a lead field - it goes on the follow-up's history entry.
        follow_up_remarks = (update_data.pop("follow_up_remarks", None) or "").strip() or None
        if update_data.get("follow_up_at"):
            lead.follow_up_history.insert(
                0,
                FollowUpEntry(
                    scheduled_at=update_data["follow_up_at"], created_by=actor_id, remarks=follow_up_remarks
                ),
            )
        # A move between foundation class groups is recorded rather than just
        # written, so the board can say a student was moved. The name lookup is
        # guarded because it costs a query and almost no edit touches the group.
        moved = (
            pop_group_move(
                lead, update_data, actor_id=actor_id, actor_name=await self._actor_name(actor_id)
            )
            if "foundation_group" in update_data or "foundation_group_direct" in update_data
            else None
        )
        await self.leads.update(lead, update_data)
        # The induction entry this lead came from carries the group as well,
        # and the attendance roll reads it off there.
        if moved:
            await mirror_group_move(lead, actor_id=actor_id, actor_name=await self._actor_name(actor_id))
        if rejoin_answered:
            await mirror_rejoin(lead, actor_id=actor_id)
        await self.audit.record(
            user_id=actor_id,
            # Its own action so the timeline can set a move back apart from
            # ordinary edits - it's the entry somebody reading the history is
            # looking for.
            action="STAGE_BACK" if "reason" in stage_changes else "UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            # The move beside the plain field writes: what the log wants is
            # where the student went, not the whole history behind it.
            changes={
                **update_data,
                **repriced,
                **stage_changes,
                **({"foundation_group": moved} if moved else {}),
            },
        )
        return lead

    # The pipeline in order. Quit is the exit rather than a step, so moving to
    # it isn't "back" (it asks for its own reason), and leaving it is Rejoin.
    _STAGE_ORDER = [
        LeadStatus.NEW_LEAD,
        LeadStatus.RNR,
        LeadStatus.PRE_SCREENING,
        LeadStatus.TOKEN_AMOUNT,
        LeadStatus.FINANCIAL_APPROVAL,
        LeadStatus.BATCH_CONFIRMATION,
    ]

    @classmethod
    def _is_stage_reversal(cls, current: LeadStatus, new: LeadStatus) -> bool:
        if current not in cls._STAGE_ORDER or new not in cls._STAGE_ORDER:
            return False
        return cls._STAGE_ORDER.index(new) < cls._STAGE_ORDER.index(current)

    async def _follow_course_to_program(self, lead: Lead, course: str | None) -> dict:
        """Move the lead onto the program a new course names, and reprice its
        payment plan from that program's price list.

        The Course column is the program's name, but the fees are keyed off
        program_interest - so changing the course from the board (a student who
        filled the form for Generalist and settles on HR Recruitment) used to
        leave them on the old course's fees.

        The plan itself stays; only its fee follows the course. Payments
        already recorded keep their amounts, since that is money actually
        received - what moves is the balance still due. A course that isn't a
        live program (a legacy value, or cleared) leaves the pricing alone -
        there's nothing to price it from.

        Mutates the lead in place and returns what changed, for the audit log.
        """
        name = (course or "").strip().casefold()
        if not name:
            return {}
        program = next(
            (p for p in await self.programs.list_active() if p.name.strip().casefold() == name), None
        )
        if program is None or program.value == lead.program_interest:
            return {}
        lead.program_interest = program.value
        changes: dict = {"program_interest": program.value}
        if not lead.payment_plan:
            return changes

        config = await self.foundation_form_config.get_or_create()
        category = next((c for c in config.categories if c.code == program.category), None)
        if category is None or not any(plan.value == lead.payment_plan for plan in category.plans):
            # The new course doesn't offer this plan. With nothing collected yet
            # the plan is dropped so it can be picked again from the new price
            # list; with money on it, dropping it would throw that record away.
            if any(installment.collected() for installment in lead.installments):
                raise BadRequestError(
                    f"{program.name} doesn't offer this lead's payment method, and payments are already "
                    "recorded against it. Change the course and plan together from the lead's detail view."
                )
            lead.payment_plan = None
            lead.installments = []
            lead.payment_expected = None
            return {**changes, "payment_plan": None}

        # Money received stays exactly as recorded; only the balance it is
        # measured against moves - which can settle it outright.
        lead.installments = rebalance(
            to_ledger(lead.installments), plan_fee(config, program.category, lead.payment_plan)
        )
        lead.payment_expected = build_payment_expected_summary(config, program.category, lead.payment_plan)
        return {**changes, "payment_expected": lead.payment_expected}

    # ------------------------------------------------------------------
    # Dated remarks
    #
    # Three mutations over one embedded list, all of which go through
    # _save_remarks so the ordering, the `remarks` mirror and the audit entry
    # can never be done by two of them and forgotten by the third.
    # ------------------------------------------------------------------

    @staticmethod
    def _sort_remarks(entries: List[RemarkEntry]) -> List[RemarkEntry]:
        """Newest day first, and within a day the most recently written first.

        created_at breaks the tie rather than insertion order because a
        back-dated note is inserted long after the notes it sits beside, and
        the list is what both the API and the UI read top-down.
        """
        return sorted(entries, key=lambda e: (e.remark_date, e.created_at), reverse=True)

    @staticmethod
    def _remark_responses(lead: Lead) -> List[LeadRemarkResponse]:
        """The lead's dated remarks, newest first.

        A lead whose only note predates dated remarks gets one synthetic,
        id-less entry so that history is still visible rather than silently
        dropped from the board. It is dated to the lead's last update - the
        closest thing to a date the old field ever carried - and is turned into
        a real, editable entry by _migrate_legacy_remark the moment anyone adds
        their next remark.
        """
        if lead.remark_entries:
            return [
                LeadRemarkResponse(
                    id=entry.id,
                    remark_date=entry.remark_date,
                    text=entry.text,
                    created_at=entry.created_at,
                    created_by=entry.created_by,
                    created_by_name=entry.created_by_name,
                    updated_at=entry.updated_at,
                )
                for entry in LeadService._sort_remarks(lead.remark_entries)
            ]
        if lead.remarks:
            stamp = lead.updated_at or lead.created_at
            return [
                LeadRemarkResponse(
                    id=None, remark_date=stamp.date(), text=lead.remarks, created_at=stamp
                )
            ]
        return []

    async def _actor_name(self, actor_id: uuid.UUID | None) -> str | None:
        if not actor_id:
            return None
        user = await self.users.get_by_id(actor_id)
        return f"{user.first_name} {user.last_name}".strip() if user else None

    def _migrate_legacy_remark(self, lead: Lead) -> List[RemarkEntry]:
        """The lead's entries, with any pre-dated-remarks note folded in first.

        Runs on the first mutation after the feature shipped, so nobody's
        existing note is stranded behind the new list. Dated to the lead's last
        update for the same reason _remark_responses shows it there, and
        attributed to whoever last touched the lead, which is the only author
        the old field ever recorded.
        """
        if lead.remark_entries or not lead.remarks:
            return list(lead.remark_entries)
        stamp = lead.updated_at or lead.created_at
        return [
            RemarkEntry(
                remark_date=stamp.date(),
                text=lead.remarks,
                created_at=stamp,
                created_by=lead.updated_by,
            )
        ]

    async def _save_remarks(
        self, lead: Lead, entries: List[RemarkEntry], *, actor_id: uuid.UUID | None, action: str
    ) -> Lead:
        ordered = self._sort_remarks(entries)
        await self.leads.update(
            lead,
            {
                "remark_entries": ordered,
                # The mirror described on Lead.remarks. Cleared along with the
                # last entry rather than left behind: any legacy note has been
                # migrated into the list by the time a delete runs, so a
                # surviving mirror would be a copy of a remark somebody just
                # deleted - and _remark_responses would show it straight back.
                "remarks": ordered[0].text if ordered else None,
                "updated_by": actor_id,
            },
        )
        await self.audit.record(
            user_id=actor_id,
            action=action,
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"remark_entries": len(ordered)},
        )
        return lead

    async def add_remark(
        self, lead_id: uuid.UUID, data: LeadRemarkCreate, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        lead = await self.get(lead_id, scope=scope)
        text = data.text.strip()
        if not text:
            raise BadRequestError("Write something before saving the remark.")
        entry = RemarkEntry(
            # Today in the server's clock when the client doesn't say - the
            # overwhelmingly common case is a note about the call just made.
            remark_date=data.remark_date or utcnow().date(),
            text=text,
            created_by=actor_id,
            created_by_name=await self._actor_name(actor_id),
        )
        return await self._save_remarks(
            lead, [*self._migrate_legacy_remark(lead), entry], actor_id=actor_id, action="ADD_REMARK"
        )

    @staticmethod
    def _find_remark(entries: List[RemarkEntry], remark_id: uuid.UUID) -> RemarkEntry:
        for entry in entries:
            if entry.id == remark_id:
                return entry
        raise NotFoundError("That remark no longer exists.")

    async def update_remark(
        self,
        lead_id: uuid.UUID,
        remark_id: uuid.UUID,
        data: LeadRemarkUpdate,
        *,
        actor_id: uuid.UUID | None,
        scope: str | None = None,
    ) -> Lead:
        lead = await self.get(lead_id, scope=scope)
        entries = self._migrate_legacy_remark(lead)
        entry = self._find_remark(entries, remark_id)
        if data.text is not None:
            text = data.text.strip()
            if not text:
                raise BadRequestError("A remark can't be emptied - delete it instead.")
            entry.text = text
        if data.remark_date is not None:
            entry.remark_date = data.remark_date
        entry.updated_at = utcnow()
        return await self._save_remarks(lead, entries, actor_id=actor_id, action="UPDATE_REMARK")

    async def delete_remark(
        self, lead_id: uuid.UUID, remark_id: uuid.UUID, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        lead = await self.get(lead_id, scope=scope)
        entries = self._migrate_legacy_remark(lead)
        self._find_remark(entries, remark_id)
        remaining = [entry for entry in entries if entry.id != remark_id]
        return await self._save_remarks(lead, remaining, actor_id=actor_id, action="DELETE_REMARK")

    async def update_payment_info(
        self,
        lead_id: uuid.UUID,
        *,
        file: UploadFile | None,
        paid_amount: Decimal | None,
        payment_mode: PaymentMethod | None = None,
        actor_id: uuid.UUID | None,
        scope: str | None = None,
    ) -> Lead:
        lead = await self.get(lead_id, scope=scope)
        changes: dict = {}
        if file is not None:
            lead.payment_image_url = await self.storage.save_image(file, subdir=f"leads/{lead_id}")
            changes["payment_image_url"] = lead.payment_image_url
        if paid_amount is not None:
            lead.paid_amount = paid_amount
            changes["paid_amount"] = str(paid_amount)
        if payment_mode is not None:
            lead.payment_mode = payment_mode
            changes["payment_mode"] = payment_mode
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        if changes:
            await self.audit.record(user_id=actor_id, action="UPDATE", entity_type="Lead", entity_id=str(lead.id), changes=changes)
        return lead

    async def assign_plan(
        self,
        lead_id: uuid.UUID,
        data: LeadPlanAssign,
        *,
        actor_id: uuid.UUID | None,
        scope: str | None = None,
    ) -> Lead:
        """Attach a Foundation Form-style payment plan to a lead that didn't
        arrive with one (e.g. created manually in the CRM), or switch the one
        it has, pricing the fee from the same table the public form uses.

        A switch keeps every payment already recorded - the plan only prices
        the fee, so what changes is how much is still due."""
        lead = await self.get(lead_id, scope=scope)
        config = await self.foundation_form_config.get_or_create()
        program = await self.programs.get_by_value(data.program_interest)
        if program is None or not program.is_active:
            raise BadRequestError("Selected program is not valid.")
        installments = rebalance(
            to_ledger(lead.installments), plan_fee(config, program.category, data.payment_plan)
        )
        lead.program_interest = data.program_interest
        lead.payment_plan = data.payment_plan
        lead.installments = installments
        lead.course_interest = program.name
        lead.payment_expected = build_payment_expected_summary(config, program.category, data.payment_plan)
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"program_interest": data.program_interest, "payment_plan": data.payment_plan},
        )
        return lead

    async def record_payment(
        self,
        lead_id: uuid.UUID,
        *,
        index: int | None,
        kind: PaymentEntryKind,
        received_amount: Decimal | None,
        mode: InstallmentPaymentMode | None,
        qr_code: str | None = None,
        transaction_id: str | None = None,
        upi_id: str | None = None,
        remarks: str | None = None,
        clear_remarks: bool = False,
        files: List[UploadFile] | None = None,
        remove_proof_urls: List[str] | None = None,
        balance_due_at: date | None = None,
        submitted_by_student: bool = False,
        payment_type: str | None = None,
        actor_id: uuid.UUID | None,
        scope: str | None = None,
    ) -> Lead:
        """Records money received against the lead's fee - a new payment or
        token when `index` is None, or a correction to the one at `index`.

        Each payment is what actually came in; the balance is worked out from
        them, so there is no fixed slot to fill and no fee per payment. A
        payment needs its amount, mode and proof. The token is optional money
        up front and so asks less: its proof can follow, or never come.

        Recording a payment sends it to Finance, whatever part of the fee it
        is. A token alone doesn't: it waits in Token Amount for a payment.

        `received_amount` is what goes towards the fee. GST is charged on top
        of it and worked out here, never sent in - see payment_ledger.
        """
        lead = await self.get(lead_id, scope=scope)
        if not lead.payment_plan:
            raise BadRequestError("Pick this lead's payment plan before recording a payment.")
        ledger = to_ledger(lead.installments)
        fee = fee_of(ledger)

        if index is None:
            if kind == PaymentEntryKind.BALANCE:
                raise BadRequestError("Record a token or a payment.")
            if kind == PaymentEntryKind.TOKEN and any(entry.kind == PaymentEntryKind.TOKEN for entry in ledger):
                raise BadRequestError("A token amount is already recorded for this lead - edit that one instead.")
            entry = PaymentInstallment(
                kind=kind,
                label=TOKEN_LABEL if kind == PaymentEntryKind.TOKEN else "Payment",
                gst_rate=GST_RATE,
                # Only ever set on a new entry: who submitted a payment doesn't
                # change when staff later correct it.
                submitted_by_student=submitted_by_student,
                payment_type=payment_type,
            )
            ledger.append(entry)
        else:
            if index < 0 or index >= len(ledger) or ledger[index].kind not in RECEIVED_KINDS:
                raise BadRequestError("That payment isn't on this lead any more. Reopen the lead and try again.")
            entry = ledger[index]

        # What Finance checks a payment by. Correcting any of it makes the
        # payment a different one from what Finance approved.
        checked = (entry.received_amount, entry.mode, entry.qr_code, entry.transaction_id, entry.upi_id)

        if received_amount is not None:
            entry.received_amount = received_amount
        if mode is not None:
            entry.mode = mode
        if qr_code is not None and qr_code.strip():
            entry.qr_code = qr_code.strip()[:100]
        if transaction_id is not None:
            entry.transaction_id = transaction_id.strip() or None
        if upi_id is not None:
            entry.upi_id = upi_id.strip() or None
        if clear_remarks:
            entry.remarks = None
        elif remarks is not None:
            entry.remarks = remarks.strip()[:1000] or None

        # Proofs accumulate: several screenshots of one payment are normal (a
        # bank app splits the receipt across screens), so a new upload is added
        # beside what is there rather than replacing it. Removal is explicit.
        proofs = [url for url in entry.all_proofs() if url not in set(remove_proof_urls or [])]
        uploads = [upload for upload in files or [] if upload is not None]
        if len(proofs) + len(uploads) > MAX_INSTALLMENT_PROOFS:
            raise BadRequestError(f"A payment can hold at most {MAX_INSTALLMENT_PROOFS} proof images.")

        if entry.received_amount is None or entry.received_amount <= 0:
            raise BadRequestError("The amount received must be more than zero.")
        if not entry.mode:
            raise BadRequestError("Pick how the money was paid.")
        if entry.kind == PaymentEntryKind.PAYMENT and not (proofs or uploads):
            raise BadRequestError("Add at least one payment proof.")
        # Measured before this entry counts, so a correction can go up to what
        # it already was plus whatever else is owed.
        others = sum(
            (other.collected() for other in ledger if other.kind in RECEIVED_KINDS and other is not entry),
            Decimal(0),
        )
        if others + entry.received_amount > fee:
            raise BadRequestError(
                f"₹{entry.received_amount:,.0f} is more than the ₹{fee - others:,.0f} still due on this lead."
            )

        # Only now, once nothing can be refused: a refused save shouldn't
        # leave its images behind on disk.
        for upload in uploads:
            proofs.append(await self.storage.save_image(upload, subdir=f"leads/{lead_id}/installments"))
        entry.proof_urls = proofs
        entry.proof_url = proofs[0] if proofs else None
        entry.amount = entry.received_amount
        # At the entry's own rate, so a correction follows the amount. One
        # recorded before GST was collected has no rate, and correcting it must
        # not claim tax the student was never charged.
        if entry.gst_rate is not None:
            entry.gst_amount = gst_on(entry.received_amount, entry.gst_rate)
        if not entry.paid:
            entry.paid = True
            entry.paid_at = utcnow().date()
        # The person whose figures these now are, for approve_payment.
        if index is None or checked != (
            entry.received_amount,
            entry.mode,
            entry.qr_code,
            entry.transaction_id,
            entry.upi_id,
        ):
            entry.recorded_by = actor_id
            entry.recorded_by_name = await self._actor_name(actor_id)
        # Back to Finance when what it approved has changed, or when a payment
        # it rejected has been corrected - any save of that one answers the
        # rejection, even if only a clearer proof was added.
        if entry.finance_rejected_at is not None or checked != (
            entry.received_amount,
            entry.mode,
            entry.qr_code,
            entry.transaction_id,
            entry.upi_id,
        ):
            entry.clear_finance_check()
            # What the coordinator signed off has changed too.
            entry.clear_coordinator_check()

        lead.installments = rebalance(ledger, fee)
        balance = balance_of(lead.installments)
        if balance is not None:
            if balance_due_at is not None:
                balance.scheduled_at = balance_due_at
            # A balance nobody has promised a date for is one nobody will
            # chase - the due reminders run off this date.
            if balance.scheduled_at is None:
                raise BadRequestError(f"Pick the date the remaining ₹{balance.amount:,.0f} will be paid.")
        # The lead's own QR field is what the board filters and the sheet
        # export read, so it follows the latest payment's account.
        if entry.qr_code:
            lead.qr_code = entry.qr_code
        # The token is what Token Amount is for, so recording one puts the lead
        # there - see _BEFORE_TOKEN for where it doesn't.
        previous_status = lead.status
        if index is None and kind == PaymentEntryKind.TOKEN and lead.status in self._BEFORE_TOKEN:
            lead.status = LeadStatus.TOKEN_AMOUNT
        # A new payment is sent to Finance. A correction isn't: a lead put back
        # to an earlier stage is there for a reason, and fixing a remark on it
        # shouldn't undo that. It is sent again from the payment's own button.
        if index is None and kind == PaymentEntryKind.PAYMENT and lead.status in self._BEFORE_FINANCE:
            lead.status = LeadStatus.FINANCIAL_APPROVAL
            # As on any move there (see `update`): it is waiting again.
            lead.finance_approved_at = None
            lead.finance_approved_by = None
            lead.finance_approved_by_name = None

        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={
                "payment": entry.label,
                "received_amount": str(entry.received_amount),
                "gst_amount": str(entry.gst_amount) if entry.gst_amount is not None else None,
                "mode": entry.mode,
                "balance": str(balance.amount) if balance else "0",
                "balance_due_at": balance.scheduled_at.isoformat() if balance and balance.scheduled_at else None,
            },
        )
        # Its own entry, so the timeline shows the move beside the payment.
        if lead.status != previous_status:
            await self.audit.record(
                user_id=actor_id,
                action="UPDATE",
                entity_type="Lead",
                entity_id=str(lead.id),
                changes={"status": lead.status, "previous_status": previous_status},
            )
        return lead

    async def delete_payment(
        self,
        lead_id: uuid.UUID,
        index: int,
        *,
        reason: str,
        actor_id: uuid.UUID | None,
        scope: str | None = None,
    ) -> Lead:
        """Takes a token or payment recorded by mistake off the lead. What it
        held goes back onto the balance, and the payments after it move up a
        number.

        The entry - amount, mode, account, proofs - goes into the audit log
        with the reason, so what was removed can still be read and put back.
        The proof images stay on disk for the same reason."""
        lead = await self.get(lead_id, scope=scope)
        ledger = to_ledger(lead.installments)
        if index < 0 or index >= len(ledger) or ledger[index].kind not in RECEIVED_KINDS:
            raise BadRequestError("That payment isn't on this lead any more. Reopen the lead and try again.")
        # Before the entry goes: the fee is every entry's amount, its own included.
        fee = fee_of(ledger)
        removed = ledger.pop(index)
        # The paid stages are entered on the strength of a payment
        # (_validate_stage_transition), so the last one can't go out from
        # under a lead still sitting in one - nor the token from under a lead
        # in Token Amount.
        if lead.status == LeadStatus.TOKEN_AMOUNT and removed.kind == PaymentEntryKind.TOKEN:
            raise BadRequestError(
                "This lead is in Token Amount on the strength of this token. "
                "Move the lead to an earlier stage before deleting it."
            )
        # Financial Approval is the exception: recording the payment is what put
        # the lead there, so deleting it - with a reason already given - takes
        # the lead back out, to where Finance's own Reject sends one.
        previous_status = lead.status
        nothing_left = received_of(ledger) <= 0
        if nothing_left and lead.status == LeadStatus.FINANCIAL_APPROVAL:
            lead.status = LeadStatus.PRE_SCREENING
        elif nothing_left and lead.status in self._PAID_STAGES:
            raise BadRequestError(
                f"This is the only payment on this lead, which is in {self._PAID_STAGES[lead.status]}. "
                "Move the lead back to an earlier stage before deleting it."
            )

        lead.installments = rebalance(ledger, fee)
        # The lead's own QR field follows the latest payment's account, so it
        # falls back to whichever is now the latest.
        if removed.qr_code and lead.qr_code == removed.qr_code:
            lead.qr_code = next(
                (entry.qr_code for entry in reversed(lead.installments) if entry.qr_code), lead.qr_code
            )

        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        balance = balance_of(lead.installments)
        await self.audit.record(
            user_id=actor_id,
            action="DELETE_PAYMENT",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={
                "payment": removed.label,
                "received_amount": str(removed.collected()),
                "gst_amount": str(removed.gst_amount) if removed.gst_amount is not None else None,
                "mode": removed.mode,
                "qr_code": removed.qr_code,
                "transaction_id": removed.transaction_id,
                "upi_id": removed.upi_id,
                "paid_at": removed.paid_at.isoformat() if removed.paid_at else None,
                "proof_urls": removed.all_proofs(),
                "remarks": removed.remarks,
                "reason": reason.strip(),
                "balance": str(balance.amount) if balance else "0",
            },
        )
        if lead.status != previous_status:
            await self.audit.record(
                user_id=actor_id,
                action="STAGE_BACK",
                entity_type="Lead",
                entity_id=str(lead.id),
                changes={"status": lead.status, "previous_status": previous_status, "reason": reason.strip()},
            )
        return lead

    async def update_balance(
        self,
        lead_id: uuid.UUID,
        data: LeadBalanceUpdate,
        *,
        actor_id: uuid.UUID | None,
        scope: str | None = None,
    ) -> Lead:
        """When the rest of the fee will be paid, and the remark that goes with
        it - set from the Balance Due box under the payments."""
        lead = await self.get(lead_id, scope=scope)
        ledger = to_ledger(lead.installments)
        balance = balance_of(ledger)
        if balance is None:
            raise BadRequestError("Nothing is due on this lead.")
        balance.scheduled_at = data.due_at
        balance.remarks = (data.remarks or "").strip()[:1000] or None
        lead.installments = ledger
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={
                "balance_due_at": balance.scheduled_at.isoformat() if balance.scheduled_at else None,
                "balance_remarks": balance.remarks,
            },
        )
        return lead

    async def approve_payment(
        self, lead_id: uuid.UUID, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        """Finance's Approve on Income Approvals: the payment has been checked,
        so the lead moves on to Batch Confirmation and onto the Approved
        Students tab.

        A student already in Batch Confirmation who has paid again is approved
        where they are. Any first payment is enough to attend class, so what
        comes in after it is checked without touching their stage - taking them
        out of Batch Confirmation would drop them from the Student Portal.

        Its own action rather than a status write, because the stage can be
        reached without Finance now - what the tab lists is what Finance
        actually approved, and only this records that.
        """
        lead = await self.get(lead_id, scope=scope)
        ledger = to_ledger(lead.installments)
        previous_status = lead.status
        if lead.status == LeadStatus.FINANCIAL_APPROVAL:
            self._validate_stage_transition(lead, LeadStatus.BATCH_CONFIRMATION)
            # The whole lead is what is being approved here, so a payment
            # rejected earlier is approved with the rest.
            payments = [
                entry
                for entry in ledger
                if entry.kind in RECEIVED_KINDS and entry.paid and entry.finance_approved_at is None
            ]
            lead.status = LeadStatus.BATCH_CONFIRMATION
        elif lead.status == LeadStatus.BATCH_CONFIRMATION:
            payments = self._require_awaiting(ledger)
        else:
            raise BadRequestError("Only a lead awaiting financial approval can be approved.")

        await self._refuse_own_payment(payments, actor_id)
        now = utcnow()
        name = await self._actor_name(actor_id)
        for entry in payments:
            entry.approve(at=now, by=actor_id, by_name=name)
        lead.installments = ledger
        lead.finance_approved_at = now
        lead.finance_approved_by = actor_id
        lead.finance_approved_by_name = name
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        if lead.status != previous_status:
            await self.audit.record(
                user_id=actor_id,
                action="UPDATE",
                entity_type="Lead",
                entity_id=str(lead.id),
                changes={
                    "status": lead.status,
                    "previous_status": previous_status,
                    "finance_approved": True,
                },
            )
        await self._audit_finance_check(lead, payments, action="APPROVE_PAYMENT", actor_id=actor_id)
        await self._enrol_after_approval(lead)
        return lead

    @staticmethod
    async def _refuse_own_payment(payments: List[PaymentInstallment], actor_id: uuid.UUID | None) -> None:
        """Two people to every payment: whoever recorded it can't be the one
        who verifies it, or nobody has checked it at all. The Super Admin is
        let through, so an institute with one person in Finance isn't stuck;
        the approval still carries their name."""
        if actor_id is None or not any(entry.recorded_by == actor_id for entry in payments):
            return
        user = await UserRepository().get_by_id(actor_id)
        role = await RoleRepository().get_by_id(user.role_id) if user and user.role_id else None
        if role is not None and role.name == "Super Admin":
            return
        raise ForbiddenError("You recorded this payment, so somebody else has to approve it.")

    @staticmethod
    async def _enrol_after_approval(lead: Lead) -> None:
        """Enrols the student and issues their Student ID now, rather than the
        next time somebody opens the Student Portal. The approval itself is
        already saved, so a failure here is logged rather than reported as a
        failed approval: the portal's own sync enrols them on its next load.

        Imported here: the enrolment service is built on the portal's modules,
        which have no business being loaded with every lead request."""
        if lead.status != LeadStatus.BATCH_CONFIRMATION:
            return
        from app.services.student_enrollment_service import StudentEnrollmentService

        try:
            await StudentEnrollmentService().sync()
        except Exception:
            logger.exception("Enrolment after Finance approved lead %s failed; the portal sync will retry.", lead.id)

    async def reject_payment(
        self, lead_id: uuid.UUID, *, reason: str, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        """Finance turns down a payment of a student in Batch Confirmation.

        The student stays where they are - a problem with a later payment
        doesn't take back the seat an earlier one earned. The payment is marked
        with the reason and leaves Finance's list until whoever recorded it
        corrects it (which sends it back) or an admin deletes it. Rejecting a
        lead still in Financial Approval is a stage move, made through `update`
        as before.
        """
        lead = await self.get(lead_id, scope=scope)
        if lead.status != LeadStatus.BATCH_CONFIRMATION:
            raise BadRequestError("Only a payment of a student in Batch Confirmation can be rejected here.")
        note = reason.strip()
        if len(note) < 3:
            raise BadRequestError("Give a reason for rejecting this payment.")
        ledger = to_ledger(lead.installments)
        payments = self._require_awaiting(ledger)
        now = utcnow()
        name = await self._actor_name(actor_id)
        for entry in payments:
            entry.reject(at=now, by=actor_id, by_name=name, reason=note)
        lead.installments = ledger
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        await self._audit_finance_check(lead, payments, action="REJECT_PAYMENT", actor_id=actor_id, reason=note)
        return lead

    @staticmethod
    def _require_awaiting(ledger: "list[PaymentInstallment]") -> "list[PaymentInstallment]":
        payments = awaiting_finance(ledger)
        if not payments:
            raise BadRequestError("This student has no payment awaiting approval.")
        return payments

    async def _audit_finance_check(
        self,
        lead: Lead,
        payments: "list[PaymentInstallment]",
        *,
        action: str,
        actor_id: uuid.UUID | None,
        reason: str | None = None,
    ) -> None:
        """One timeline entry per payment, so each reads against its amount."""
        for entry in payments:
            await self.audit.record(
                user_id=actor_id,
                action=action,
                entity_type="Lead",
                entity_id=str(lead.id),
                changes={
                    "payment": entry.label,
                    "received_amount": str(entry.collected()),
                    "gst_amount": str(entry.gst_amount) if entry.gst_amount is not None else None,
                    "mode": entry.mode,
                    "qr_code": entry.qr_code,
                    **({"reason": reason} if reason else {}),
                },
            )

    async def mark_lost_nonpayment(
        self, lead_id: uuid.UUID, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        """Finance/Admin declares a lead Lost after 2 consecutive missed EMI/
        two-shot installments - notifies every HR Coordinator so they can
        drop the candidate from their active batch-confirmation queue."""
        lead = await self.get(lead_id, scope=scope)
        lead.status = LeadStatus.LOST
        # This path has its own fixed reason rather than prompting, since the
        # button that reaches it only appears for exactly this situation.
        lead.lost_reason = "Non-payment - 2 consecutive missed EMI payments"
        lead.lost_at = utcnow()
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()

        for hr_user in await self._hr_coordinators():
            await self.notifications.create(
                Notification(
                    user_id=hr_user.id,
                    title="Lead marked Quit - non-payment",
                    message=f"{lead.name} was marked Quit after 2 consecutive missed EMI payments. Warning sign.",
                    type=NotificationType.WARNING,
                )
            )

        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"status": LeadStatus.LOST, "reason": "non_payment"},
        )
        return lead

    async def _hr_coordinators(self) -> list:
        """Everyone who can act on a batch group.

        Found by permission rather than by a role called "HR Coordinator":
        role names are editable and a site may run several roles that do the
        job, so matching the name would quietly stop notifying somebody the day
        it was renamed. What these notifications need is whoever is allowed to
        act on them, which is what holding the permission means.

        De-duplicated, since one person can hold two roles that both qualify.
        """
        return await self.users_with_permission(Permissions.BATCH_CONFIRMATION_ALLOCATE)

    async def users_with_permission(self, code: str) -> list:
        """Every user whose role holds `code`, once each - see _hr_coordinators
        for why recipients are found by permission rather than by role name."""
        permission = await self.permissions.get_by_code(code)
        if not permission:
            return []
        recipients = []
        for role in await self.roles.list_with_permission(permission.id):
            users, _ = await self.users.list(page=1, page_size=1000, filters={"role_id": role.id})
            recipients.extend(users)
        return list({user.id: user for user in recipients}.values())

    # Wording per reminder kind. The amount is filled in by the caller below,
    # since only Finance's own view knows what is actually outstanding.
    _REMINDER_COPY = {
        "due": ("Payment due", "still has an outstanding balance"),
        "emi": ("EMI payment due", "has an EMI instalment outstanding"),
        "after_placement": ("After-placement fee due", "has an after-placement fee outstanding"),
    }

    async def send_payment_reminder(
        self, lead_id: uuid.UUID, kind: str, *, note: str | None, actor_id: uuid.UUID | None
    ) -> tuple[int, int]:
        """Finance asks this lead's section admins to chase a payment.

        Targets every user whose role is scoped to the lead's own section, so
        it reaches whoever actually owns that pipeline rather than everyone.

        Returns (notified, already_pending). Both zeros are real outcomes worth
        surfacing rather than errors: a section with no admin yet, or a button
        pressed twice.

        Anyone still holding an unopened reminder of this kind about this lead
        is skipped. Pressing the button again used to stack a second identical
        copy in their panel, which is noise, not urgency - and the disabled
        state on the button only ever covered the in-flight request, so a
        second press a moment after the first landed went straight through.
        Suppression lifts once they've read it: if the money still hasn't
        arrived, chasing again is exactly what Finance should be able to do.
        """
        lead = await self.get(lead_id)
        if not lead.section:
            raise BadRequestError(
                "This lead isn't filed under a Form Collection section, so it has no section admin to notify."
            )

        title, phrase = self._REMINDER_COPY.get(kind, self._REMINDER_COPY["due"])
        roles = await self.roles.list_by_scoped_section(lead.section)
        recipients = []
        for role in roles:
            users, _ = await self.users.list(page=1, page_size=1000, filters={"role_id": role.id})
            recipients.extend(users)

        message = f"{lead.name} {phrase}. Open to follow up."
        if note:
            message = f"{message} Note from Finance: {note}"

        notified = 0
        already_pending = 0
        # De-duplicated: one person holding two scoped roles should still get
        # a single notification.
        for user in {user.id: user for user in recipients}.values():
            if await self.notifications.has_unread_reminder(user_id=user.id, lead_id=lead.id, title=title):
                already_pending += 1
                continue
            await self.notifications.create(
                Notification(
                    user_id=user.id,
                    title=title,
                    message=message,
                    type=NotificationType.WARNING,
                    lead_id=lead.id,
                    # Stated rather than left to the None fallback, which only
                    # exists to keep reminders raised before categories did
                    # behaving as they always have.
                    category=NotificationCategory.PAYMENT_REMINDER,
                )
            )
            notified += 1

        # Only recorded when something was actually sent - an audit line per
        # suppressed double-click would bury the real ones.
        if notified:
            await self.audit.record(
                user_id=actor_id,
                action="UPDATE",
                entity_type="Lead",
                entity_id=str(lead.id),
                changes={"payment_reminder": kind, "notified": notified},
            )
        return notified, already_pending

    async def report_non_payment(
        self, lead_id: uuid.UUID, *, amount: Decimal | None, note: str | None, actor_id: uuid.UUID | None
    ) -> int:
        """Finance declares this student a non-payer, for the HR Coordinators
        to act on.

        Addressed to whoever holds batch_confirmation.allocate rather than to a
        role called "HR Coordinator": role names are editable and a site may
        run several roles that do the job, so matching on the name would
        quietly stop notifying somebody the day it was renamed. Permission is
        what the notification actually needs - the recipient has to be able to
        remove the student from the group.

        The flag is written onto the lead as well as sent. A notification is
        read once by one person; the board has to keep showing which students
        Finance has flagged after that.
        """
        lead = await self.get(lead_id)
        recipients = await self._hr_coordinators()

        await self.leads.update(
            lead,
            {
                "non_payment_reported_at": utcnow(),
                "non_payment_amount": amount,
                "updated_by": actor_id,
            },
        )

        owed = f" ₹{amount:,.0f}" if amount is not None else ""
        message = (
            f"{lead.name} has not paid{owed}. Remove them from the batch WhatsApp group "
            "and mark them lost."
        )
        if note:
            message = f"{message} Note from Finance: {note}"

        for user in {user.id: user for user in recipients}.values():
            await self.notifications.create(
                Notification(
                    user_id=user.id,
                    title="Payment not received",
                    message=message,
                    type=NotificationType.ERROR,
                    lead_id=lead.id,
                    category=NotificationCategory.NON_PAYMENT,
                )
            )

        await self.audit.record(
            user_id=actor_id,
            action="NON_PAYMENT_REPORTED",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"amount": str(amount) if amount is not None else None, "notified": len(recipients)},
        )
        return len({user.id for user in recipients})

    async def rejoin(
        self, lead_id: uuid.UUID, data: LeadRejoin, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        """Brings a lost student back into the pipeline on a chosen course.

        Its own operation rather than a plain stage change back to New Lead,
        because rejoining is three facts at once - the stage, the course they
        are returning to, and the fact that the loss no longer stands - and
        leaving any of them to be remembered separately is how a lead ends up
        active while still carrying the reason it was written off.

        What it deliberately does not touch is money: installments and amounts
        already collected stay exactly as they are, so a student who part-paid
        before leaving comes back with that on record.
        """
        lead = await self.get(lead_id, scope=scope)
        if lead.status != LeadStatus.LOST:
            raise BadRequestError("Only a lead at the Quit stage can rejoin.")
        update_data: dict = {
            "status": LeadStatus.NEW_LEAD,
            "course_interest": data.course_interest.strip(),
            # The loss is over, so the reason for it goes with it - it stays
            # readable in the timeline, which is where a past decision belongs.
            "lost_reason": None,
            "lost_at": None,
            "updated_by": actor_id,
        }
        # The call disposition outlives the stage it was set beside, and "Quit"
        # against an active lead reads as a contradiction on the board.
        if lead.payment_call_remarks == PaymentCallRemark.QUIT:
            update_data["payment_call_remarks"] = None
        previous_reason = lead.lost_reason
        await self.leads.update(lead, update_data)
        await self.audit.record(
            user_id=actor_id,
            action="REJOIN",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"course_interest": lead.course_interest, "was_lost_because": previous_reason},
        )
        return lead

    async def move_to_follow_up(self, lead_id: uuid.UUID, *, actor_id: uuid.UUID | None) -> Lead:
        """Reached when a section admin opens a payment reminder. PRE_SCREENING
        is the stage the UI labels "Follow up call" (constants/leadStages.js).

        This intentionally moves a lead *backwards* - the leads Finance chases
        sit at Batch Confirmation, and the whole point of the reminder is that
        someone has to call them again. Guarding against a backwards move
        would mean the feature silently did nothing for exactly the leads it
        exists for.

        Three cases are left alone: a lead already at this stage (nothing to
        do), a Lost one, so acknowledging a stale reminder can't quietly pull a
        written-off lead back into the pipeline, and a Token Amount one - that
        stage already means "call them for the rest", and moving it would take
        the student off the list of token payers it exists to keep.
        """
        lead = await self.get(lead_id)
        if lead.status in (LeadStatus.PRE_SCREENING, LeadStatus.TOKEN_AMOUNT, LeadStatus.LOST):
            return lead

        previous = lead.status
        lead.status = LeadStatus.PRE_SCREENING
        lead.updated_by = actor_id
        lead.touch(actor_id)
        await lead.save()
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={
                "status": LeadStatus.PRE_SCREENING,
                "from": previous,
                "reason": "payment_reminder_acknowledged",
            },
        )
        return lead

    async def timeline(self, lead_id: uuid.UUID, *, scope: str | None = None) -> List[LeadTimelineEntryResponse]:
        await self.get(lead_id, scope=scope)  # 404s / 403s if the lead doesn't exist or isn't in scope
        entries, _ = await self.audit_logs.list(
            page=1,
            page_size=100,
            sort_by="created_at",
            sort_order="desc",
            filters={"entity_type": "Lead", "entity_id": str(lead_id)},
        )
        results = []
        for entry in entries:
            user = await self.users.get_by_id(entry.user_id) if entry.user_id else None
            user_name = f"{user.first_name} {user.last_name}".strip() if user else None
            results.append(
                LeadTimelineEntryResponse(
                    id=entry.id, action=entry.action, user_name=user_name, changes=entry.changes, created_at=entry.created_at
                )
            )
        return results

    async def assign(
        self, lead_id: uuid.UUID, data: LeadAssign, *, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> Lead:
        lead = await self.get(lead_id, scope=scope)
        if not await self.users.get_by_id(data.assigned_to):
            raise NotFoundError("Specified assignee does not exist.")
        lead.assigned_to = data.assigned_to
        lead.updated_by = actor_id
        await lead.save()
        await self.audit.record(
            user_id=actor_id,
            action="ASSIGN",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"assigned_to": str(data.assigned_to)},
        )
        return lead

    async def delete(
        self, lead_id: uuid.UUID, *, reason: str, actor_id: uuid.UUID | None, scope: str | None = None
    ) -> None:
        """Soft-deletes a lead, on the record.

        The reason is required, as it is for users and roles: the Deleted
        History lists every lead taken off the board with who did it and why,
        and an optional reason would be blank on exactly the rows anybody
        eventually asks about.

        The induction entry the lead moved from goes back to the Induction
        board, as on a Foundation reset. Left pointing at a deleted lead it
        reads as moved while sitting on neither board, and a Foundation Form
        sent again from the same number could never link to it.
        """
        lead = await self.get(lead_id, scope=scope)
        note = reason.strip()
        if len(note) < 3:
            raise BadRequestError("Give a reason for deleting this lead.")
        await self.leads.delete(lead, actor_id=actor_id, reason=note)
        returned = await self.induction_entries.release_from_lead(lead.id, actor_id=actor_id)
        await self.audit.record(
            user_id=actor_id,
            action="DELETE",
            entity_type="Lead",
            entity_id=str(lead.id),
            changes={"reason": note, "induction_entries_returned": returned},
        )

    async def list_deleted(self, params: PaginationParams, *, scope: str | None = None) -> PaginatedResponse:
        """The Foundation board's Deleted History, most recent first.

        Only leads deleted with a reason: a board reset takes every lead off at
        once without one, and listing those here would bury the deletions
        somebody actually chose under hundreds that nobody did.
        """
        items, total = await self.leads.list(
            page=params.page,
            page_size=params.page_size,
            search=params.search,
            search_fields=["name", "phone"],
            sort_by="deleted_at",
            sort_order="desc",
            include_deleted=True,
            filters={"is_deleted": True, "deleted_reason": {"$ne": None}, "section": scope},
        )
        names = await self.users.names_by_id(lead.deleted_by for lead in items)
        rows = [
            DeletedLeadResponse.model_validate(lead).model_copy(
                update={"deleted_by_name": names.get(lead.deleted_by)}
            )
            for lead in items
        ]
        return PaginatedResponse.build(rows, total, params.page, params.page_size)
