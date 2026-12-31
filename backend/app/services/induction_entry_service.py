"""Business logic for the Induction Call Form."""
import re
import uuid
from datetime import date, datetime, time, timedelta

from app.database.base import utcnow
from app.exceptions.base import BadRequestError, NotFoundError
from app.models.enums import InductionStatus
from app.models.lead import Lead
from app.models.foundation_group import pop_group_move
from app.models.induction_entry import (
    BatchChange,
    InductionEntry,
    InductionOtherDetails,
    InductionPlacement,
    InductionQualification,
    InductionRemarks,
    batch_label,
    parse_batch,
    is_quit_remark,
)
from app.models.user import User
from app.repositories.foundation_form_config_repository import FoundationFormConfigRepository
from app.repositories.induction_entry_repository import (
    IS_MOVED,
    IS_QUIT,
    MOVED,
    QUIT_REMARK,
    InductionEntryRepository,
    status_query,
)
from app.repositories.induction_form_config_repository import InductionFormConfigRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.induction_entry_schema import (
    DeletedInductionEntryResponse,
    InductionDetailsUpdate,
    InductionEntryCreate,
    InductionEntryResponse,
    InductionEntryUpdate,
)
from app.schemas.rejoin_schema import resolve_rejoin_update
from app.services.audit_service import AuditService
from app.services.foundation_group_sync import mirror_group_move
from app.services.rejoin_sync import mirror_rejoin
from app.utils.categories import corrected, match_category
from app.utils.contact_rules import check_email, check_mobile, check_name, check_past_date
from app.utils.foundation_groups import parse_foundation_group
from app.utils.phone import normalize_phone

def _resolve_quit_reason(entry: InductionEntry, update_data: dict) -> None:
    """Keeps a quit remark and its reason true to each other, in place.

    Marking somebody as quit is the one disposition that has to say why, so a
    remark that says quit is refused unless a reason comes with it or one is
    already stored. The converse matters just as much: a remark moved back off
    quit takes the reason with it, or the Quit tab would be the only place the
    stale sentence was no longer visible.

    Both fields are optional on the payload and either can arrive alone, so the
    question is asked of the entry as it will be after the update - not of what
    this particular request happens to carry.
    """
    if "call_remark" not in update_data and "quit_reason" not in update_data:
        return
    remark = update_data.get("call_remark", entry.call_remark)
    reason = (update_data.get("quit_reason", entry.quit_reason) or "").strip()
    if not is_quit_remark(remark):
        update_data["quit_reason"] = None
        return
    if not reason:
        raise BadRequestError("A quit remark needs a reason. Say why this candidate quit.")
    update_data["quit_reason"] = reason


def _pending_batch_change(entry: InductionEntry, update_data: dict) -> dict | None:
    """The batch change this update makes, with its reason - `{"from": 30,
    "to": 31, "reason": "..."}` - or None if it doesn't make one.

    A batch that replaces one the entry already had has to say why, so the
    change is refused without a reason. Putting a batch on an entry that had
    none is filling in a blank, not a change, and needs nothing.

    The reason is taken out of `update_data` whatever happens: it describes
    the change rather than being a field of its own, and the edit form sends
    it only when the batch moved, but a stray one must not reach the audit log
    as if it had been written somewhere.
    """
    reason = (update_data.pop("batch_change_reason", None) or "").strip()
    if "batch_number" not in update_data:
        return None
    was, now = entry.batch_number, update_data["batch_number"]
    if was is None or now == was:
        return None
    if not reason:
        raise BadRequestError(f"Changing the batch needs a reason. Say why this student is leaving {batch_label(was)}.")
    return {"from": was, "to": now, "reason": reason}


def stamp_terms_signature(
    details: InductionOtherDetails, *, signed: bool | None, actor_id: uuid.UUID | None, actor_name: str | None
) -> None:
    """Records who set `terms_form_signed` to its current value, and when.

    Shared by the two surfaces that can flip it - the induction update form's
    fourth page and the Terms & Conditions register - so a signature recorded
    from either place carries the same attribution. Without it the register
    would print "signed" beside half its rows with nobody's name against it,
    depending on where the tick happened to be made.

    Unsigning clears the stamp rather than keeping the last marker: the fields
    say who vouched for a signature that stands, and a withdrawn one has no
    voucher.
    """
    if signed:
        details.terms_signed_at = utcnow()
        details.terms_signed_by = actor_id
        details.terms_signed_by_name = actor_name
    else:
        details.terms_signed_at = None
        details.terms_signed_by = None
        details.terms_signed_by_name = None


# Checked on an edit only where the value changes: an entry from before the
# rules must still take a new call remark without its old number being fixed
# first.
_CONTACT_CHECKS = {
    "name": check_name,
    "phone": check_mobile,
    "email": check_email,
    "registration_date": check_past_date,
    "paid_date": check_past_date,
}


def _check_changed_details(entry: InductionEntry, update_data: dict) -> None:
    for field, check in _CONTACT_CHECKS.items():
        value = update_data.get(field)
        if not value or value == getattr(entry, field):
            continue
        try:
            update_data[field] = check(value)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc


class InductionEntryService:
    def __init__(self) -> None:
        self.entries = InductionEntryRepository()
        self.roles = RoleRepository()
        self.users = UserRepository()
        self.audit = AuditService()

    async def actor_name(self, actor_id: uuid.UUID | None) -> str | None:
        """"First Last" for whoever is acting, or None for an unattributed
        write. Used where a name is snapshotted onto a record rather than
        looked up per read."""
        if not actor_id:
            return None
        user = await self.users.get_by_id(actor_id)
        return f"{user.first_name} {user.last_name}".strip() if user else None

    async def _section_admin_rota(self) -> list[tuple[User, str]]:
        """Every active Section Admin paired with their section, in a stable
        order.

        The section is carried alongside because it lives on the Role, not the
        User - there is no user.scoped_section to read back later.

        Ordered by their role's creation then their own, so the rota is the
        same list on every request; a round-robin over an unordered query
        isn't a round-robin, it's a shuffle.
        """
        rota: list[tuple[User, str]] = []
        for role in await self.roles.list_scoped():
            users, _ = await self.users.list(
                page=1, page_size=1000, filters={"role_id": role.id, "is_active": True}
            )
            for user in sorted(users, key=lambda u: (u.created_at, str(u.id))):
                rota.append((user, role.scoped_section))
        return rota

    async def _next_assignee(self, section: str | None = None) -> tuple[User | None, str | None]:
        """Picks the next Section Admin in the rotation.

        With a section chosen, the rotation is only that section's admins and
        the entry is filed under that section even if it has no admin yet - it
        still shows on that section's card, waiting for one.

        The cursor is the number of induction entries ever created in the same
        pool, including soft-deleted ones. Counting only live rows would make
        the index go backwards when one is deleted and hand the same person
        two in a row; soft deletes never leave the collection, so this only
        ever climbs.
        """
        rota = await self._section_admin_rota()
        if section is not None:
            rota = [pair for pair in rota if pair[1] == section]
            if not rota:
                return None, section
            created_so_far = await InductionEntry.find({"section": section}).count()
            return rota[created_so_far % len(rota)]
        if not rota:
            return None, None
        created_so_far = await InductionEntry.find({}).count()
        return rota[created_so_far % len(rota)]

    async def resolve_section(self, value: str | None) -> str | None:
        """Turns what the form sent into a section code.

        Accepts the code itself ("a") or a label naming it ("A Section",
        "a-section", "Section A"), matched against the Form Collection
        sections and the sections Section Admin roles are pinned to. Anything
        else is refused: filing an entry under a section nobody works would
        hide it from every Section Admin.
        """
        if value is None or not value.strip():
            return None
        config = await FoundationFormConfigRepository().get_or_create()
        labels = {section.code: section.label for section in config.sections}
        for role in await self.roles.list_scoped():
            labels.setdefault(role.scoped_section, role.scoped_section)

        def squash(text: str) -> str:
            text = re.sub(r"[^a-z0-9]", "", text.lower())
            return text.removeprefix("section").removesuffix("section") or text

        wanted = squash(value)
        for code, label in labels.items():
            if wanted in {squash(code), squash(label)}:
                return code
        known = ", ".join(labels.values())
        raise BadRequestError(f'Unknown section "{value.strip()}". Choose one of: {known}.')

    async def to_response(
        self, entry: InductionEntry, *, foundation_status: str | None = None
    ) -> InductionEntryResponse:
        # model_dump() also carries the BaseDocument fields (is_deleted,
        # created_by, revision_id...); the response schema ignores what it
        # doesn't declare, so they're harmless here.
        assignee = await self.users.get_by_id(entry.assigned_to) if entry.assigned_to else None
        return InductionEntryResponse(
            **entry.model_dump(),
            batch=batch_label(entry.batch_number),
            status=entry.status,
            foundation_status=foundation_status,
            assigned_to_name=f"{assignee.first_name} {assignee.last_name}".strip() if assignee else None,
        )

    async def foundation_statuses(self, entries: list[InductionEntry]) -> dict:
        """{entry id: the linked lead's pipeline stage}, for the Moved tab.

        One query for the page rather than one per row - the ids are collected
        first and fetched together. Entries with no link aren't in the result,
        which is every row of the other tab.
        """
        lead_ids = [entry.foundation_lead_id for entry in entries if entry.foundation_lead_id]
        if not lead_ids:
            return {}
        leads = await Lead.find({"_id": {"$in": lead_ids}}).to_list()
        stage_by_lead = {lead.id: lead.status.value for lead in leads}
        return {
            entry.id: stage_by_lead[entry.foundation_lead_id]
            for entry in entries
            if entry.foundation_lead_id in stage_by_lead
        }

    async def _listed_category(self, value: str | None) -> str | None:
        """The category as the form's own list spells it. One that isn't on
        the list is refused: a new category is added in Form Collection, where
        it reaches every dropdown, not typed into one row."""
        if value is None or not value.strip():
            return None
        config = await InductionFormConfigRepository().get_or_create()
        options = next((field.options for field in config.fields if field.key == "category"), [])
        if not options:
            return corrected(value)
        match = match_category(value, options)
        if match is None:
            raise BadRequestError(f'"{value.strip()}" is not a category. Choose one of: {", ".join(options)}.')
        return match

    async def create(self, data: InductionEntryCreate, *, actor_id: uuid.UUID | None) -> InductionEntry:
        # Assignment happens here rather than being a field on the form: the
        # team keying these in from WhatsApp shouldn't have to remember whose
        # turn it is, and shouldn't be able to skew the rota by choosing.
        # The section, when the form asks for one, narrows the rota to that
        # section's admins; whose turn it is inside it is still not a choice.
        chosen = await self.resolve_section(data.section)
        assignee, section = await self._next_assignee(chosen)
        entry = InductionEntry(
            **data.model_dump(exclude={"section", "group", "batch", "is_rejoin", "rejoin_batch", "category"}),
            category=await self._listed_category(data.category),
            rejoin_batch=data.old_batch,
            # Typed as the bare number; "Batch-20" is only ever how it's shown.
            batch_number=data.batch,
            # The form sends the label its dropdown offered ("Group 2"); the
            # number behind it is what every board filters and sorts on. No
            # move is recorded for this one - arriving in a group is not being
            # moved into it, and a history that said otherwise would put a
            # "moved from" note on every row ever created.
            foundation_group=parse_foundation_group(data.group),
            # The key the Foundation Form will match this person on later,
            # computed on write so the match is an indexed lookup.
            phone_normalized=normalize_phone(data.phone),
            assigned_to=assignee.id if assignee else None,
            section=section,
            created_by=actor_id,
            updated_by=actor_id,
        )
        await self.entries.create(entry)
        await self.audit.record(
            user_id=actor_id,
            action="CREATE",
            entity_type="InductionEntry",
            entity_id=str(entry.id),
            changes={
                "assigned_to": str(assignee.id) if assignee else None,
                "section": section,
                "foundation_group": entry.foundation_group,
            },
        )
        return entry

    async def get(self, entry_id: uuid.UUID) -> InductionEntry:
        entry = await self.entries.get_by_id(entry_id)
        if not entry:
            raise NotFoundError("Induction entry not found.")
        return entry

    async def list(
        self,
        params: PaginationParams,
        *,
        filters: dict | None = None,
        status: InductionStatus = InductionStatus.PENDING_INDUCTION,
    ) -> PaginatedResponse:
        """One tab of the Induction board.

        The status is applied here rather than by the caller, so every route
        onto this board inherits the rule that an entry belongs to exactly one
        tab - it can't be listed as both still in Induction and already moved.
        A moved entry stays on the Moved tab; it has left the queue and is
        reachable through the lead it became.
        """
        items, total = await self.entries.list(
            page=params.page,
            page_size=params.page_size,
            search=params.search,
            search_fields=["name", "phone", "email", "sales_person", "lead_source", "category"],
            sort_by=params.sort_by,
            sort_order=params.sort_order,
            filters={**(filters or {}), **status_query(status)},
        )
        return PaginatedResponse.build(items, total, params.page, params.page_size)

    async def filter_options(
        self, *, section: str | None = None, status: InductionStatus = InductionStatus.PENDING_INDUCTION
    ) -> dict:
        """Distinct values actually present in the data, for the filter row.

        Deliberately read from the entries rather than the form config: the
        dropdowns accept typed values that aren't on the configured list, and
        a filter offering an option that matches nothing (or omitting one that
        matches rows) would be worse than useless. Batches are returned
        newest-first.
        """
        entries = await self.entries.list_all_for_options(section=section, status=status)
        distinct = {
            field: set() for field in ("sales_person", "lead_source", "payment_mode", "category", "call_remark")
        }
        batches: set[int] = set()
        assignees: dict[str, str] = {}

        for entry in entries:
            for field in distinct:
                value = getattr(entry, field)
                if value:
                    distinct[field].add(value)
            if entry.batch_number is not None:
                batches.add(entry.batch_number)
            if entry.assigned_to:
                assignees[str(entry.assigned_to)] = ""

        for user_id in assignees:
            user = await self.users.get_by_id(uuid.UUID(user_id))
            assignees[user_id] = f"{user.first_name} {user.last_name}".strip() if user else "Unknown"

        return {
            **{field: sorted(values) for field, values in distinct.items()},
            # Sorted as numbers, so "Batch-9" comes after "Batch-10".
            "batch": [batch_label(number) for number in sorted(batches, reverse=True)],
            "assigned_to": [{"value": key, "label": label} for key, label in sorted(assignees.items(), key=lambda kv: kv[1])],
        }

    async def stats(
        self,
        *,
        status: InductionStatus = InductionStatus.PENDING_INDUCTION,
        search: str | None = None,
        filters: dict | None = None,
    ) -> dict:
        """The numbers on the board's three cards, for the board as filtered.

        Every count here runs the table's own query (see
        InductionEntryRepository.board_query), so the cards are a summary of
        the rows underneath them and not of some larger population. That is not
        a refinement - a card reading 30 above a table showing 2 is telling the
        person looking at it something untrue, and the filter row is exactly
        where somebody goes to ask "how many of these are mine".

        The section a Section Admin is pinned to arrives inside `filters`,
        already forced on by the route, so it narrows these counts the same way
        it narrows the list. `total` is the open tab; `by_status` is all three,
        which is what the cards read.
        """
        return {
            "total": await self.entries.count_all(status, search=search, filters=filters),
            "by_section": await self.entries.count_by_section_all(status, search=search, filters=filters),
            "by_status": await self.entries.count_by_status(search=search, filters=filters),
            # Read beside by_status: the WhatsApp column's header says how many
            # of the open tab are in the group, and the rest of it are not.
            "whatsapp_added_by_status": await self.entries.count_whatsapp_added_by_status(
                search=search, filters=filters
            ),
        }

    # The two dimensions the analytics dashboard breaks entries down by. A
    # closed map rather than interpolating the query param into the pipeline,
    # so no caller can group by an arbitrary field.
    # A closed map, not a field name taken from the caller: the dimension is
    # interpolated straight into a $group _id, so anything reachable from the
    # query string would be a way to read fields this endpoint never intended to
    # expose. Adding a dimension means adding it here on purpose.
    _ANALYTICS_FIELDS = {
        "category": "$category",
        "call_remark": "$call_remark",
        "sales_person": "$sales_person",
        "lead_source": "$lead_source",
    }

    # The outcomes a Statistics summary card narrows the board to. The same two
    # rules the per-row `moved` and `quit` figures count by, as $match filters.
    _OUTCOME_MATCH = {"moved": MOVED, "quit": QUIT_REMARK}

    def _outcome_match(self, outcome: str | None) -> dict:
        if outcome is None:
            return {}
        match = self._OUTCOME_MATCH.get(outcome)
        if match is None:
            raise BadRequestError(f"Unknown outcome '{outcome}'.")
        return match

    @staticmethod
    def _batch_match(batch: str | None) -> dict:
        """The Batch filter as a $match. The filter stays set across the
        Statistics tabs, and a Foundation lead's batch can be typed words
        ("Batch 29B") that no induction entry has - so one that isn't a number
        matches nobody here, rather than being dropped and matching everybody."""
        if not batch or not batch.strip():
            return {}
        number = parse_batch(batch)
        return {"batch_number": number if number is not None else {"$in": []}}

    async def batch_options(self) -> "list[str]":  # quoted: `list` is a method here
        """Every batch an induction entry is in, newest first, for the
        Statistics board's Batch filter."""
        rows = await InductionEntry.aggregate(
            [
                {"$match": {"is_deleted": False, "batch_number": {"$ne": None}}},
                {"$group": {"_id": "$batch_number"}},
                {"$sort": {"_id": -1}},
            ]
        ).to_list()
        return [batch_label(row["_id"]) for row in rows]

    async def analytics(
        self,
        dimension: str,
        *,
        section: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        foundation_group: int | None = None,
        batch: str | None = None,
        outcome: str | None = None,
    ) -> dict:
        """Counts per distinct value of one field, with how many of each went on
        to Foundation and how many quit.

        Aggregated in the database rather than by loading every entry: the
        board is meant to keep working at a few thousand rows, and the counts
        are the whole payload.

        Each row carries moved and quit as well as the total, because the
        interesting question isn't how many Freshers there were - it's how many
        of them converted and how many walked. A bare count answers neither.

        The window, the section and the group are the dashboard's filter rail.
        Applied here, inside the one $match every view on the canvas is built
        on, so two panels on the same screen cannot end up counting different
        people.

        `outcome` is a clicked summary card - Moved to Foundation, or Quit -
        and narrows every figure to the candidates it counts, in that same
        $match.
        """
        field = self._ANALYTICS_FIELDS.get(dimension)
        if field is None:
            raise BadRequestError(f"Unknown analytics dimension '{dimension}'.")

        match: dict = {"is_deleted": False, **self._outcome_match(outcome)}
        if section:
            match["section"] = section
        if foundation_group:
            match["foundation_group"] = foundation_group
        match.update(self._batch_match(batch))
        # Registration dates are stored as midnight datetimes, and a pipeline
        # stage isn't passed through the ODM's encoder the way a find() query
        # is - so the bounds are converted here rather than left as dates.
        # Midnight on date_to still takes in that whole day, because every
        # stored value is midnight.
        window: dict = {}
        if date_from:
            window["$gte"] = datetime.combine(date_from, time.min)
        if date_to:
            window["$lte"] = datetime.combine(date_to, time.min)
        if window:
            match["registration_date"] = window

        rows = await InductionEntry.aggregate(
            [
                {"$match": match},
                {
                    "$group": {
                        "_id": field,
                        "count": {"$sum": 1},
                        "moved": {"$sum": {"$cond": [IS_MOVED, 1, 0]}},
                        "quit": {"$sum": {"$cond": [IS_QUIT, 1, 0]}},
                    }
                },
                {"$sort": {"count": -1}},
            ]
        ).to_list()

        current, comparison = await self._period_comparison(
            section, date_from, date_to, outcome, foundation_group=foundation_group, batch=batch
        )

        return {
            "dimension": dimension,
            "total": sum(row["count"] for row in rows),
            "current": current,
            "comparison": comparison,
            "items": [
                {
                    # Entries that were never given a value are a real finding -
                    # "how much of the data is missing" is the first thing an
                    # analytics view should be honest about - so they're a named
                    # row rather than dropped.
                    "value": row["_id"] or "Not set",
                    "count": row["count"],
                    "moved": row["moved"],
                    "quit": row["quit"],
                }
                for row in rows
            ],
        }

    async def _period_comparison(
        self,
        section: str | None,
        date_from: date | None,
        date_to: date | None,
        outcome: str | None = None,
        *,
        foundation_group: int | None = None,
        batch: str | None = None,
    ) -> tuple[dict, dict] | tuple[None, None]:
        """This period's three headline figures and the previous period's.

        "Previous" means the window of the same length ending the day before
        this one starts, so a fortnight is compared against the fortnight
        before it rather than against a fixed month.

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

        scope = {"outcome": outcome, "foundation_group": foundation_group, "batch": batch}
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
        batch: str | None = None,
    ) -> dict:
        """How many registered in a window, how many of them moved, how many
        quit. The same three numbers the stat tiles lead with."""
        match: dict = {
            "is_deleted": False,
            **self._outcome_match(outcome),
            "registration_date": {
                "$gte": datetime.combine(start, time.min),
                "$lte": datetime.combine(end, time.min),
            },
        }
        if section:
            match["section"] = section
        if foundation_group:
            match["foundation_group"] = foundation_group
        match.update(self._batch_match(batch))
        rows = await InductionEntry.aggregate(
            [
                {"$match": match},
                {
                    "$group": {
                        "_id": None,
                        "total": {"$sum": 1},
                        "moved": {"$sum": {"$cond": [IS_MOVED, 1, 0]}},
                        "quit": {"$sum": {"$cond": [IS_QUIT, 1, 0]}},
                    }
                },
            ]
        ).to_list()
        row = rows[0] if rows else {}
        return {key: row.get(key, 0) for key in ("total", "moved", "quit")}

    async def update(
        self, entry_id: uuid.UUID, data: InductionEntryUpdate, *, actor_id: uuid.UUID | None
    ) -> InductionEntry:
        entry = await self.get(entry_id)
        update_data = data.model_dump(exclude_unset=True)
        _check_changed_details(entry, update_data)
        if update_data.get("category") and update_data["category"] != entry.category:
            update_data["category"] = await self._listed_category(update_data["category"])
        # Correcting a mistyped number has to move the match key with it, or
        # the entry would keep matching on the number it no longer has.
        if update_data.get("phone"):
            update_data["phone_normalized"] = normalize_phone(update_data["phone"])
        _resolve_quit_reason(entry, update_data)
        rejoin_answered = resolve_rejoin_update(update_data)
        # Spaces alone are no reason; stored as None so the cell asks again.
        if "foundation_pending_reason" in update_data:
            update_data["foundation_pending_reason"] = (
                update_data["foundation_pending_reason"] or ""
            ).strip() or None
        # Checked before anything is written onto the entry, so a change
        # refused for want of a reason leaves nothing half-applied.
        batch_change = _pending_batch_change(entry, update_data)
        if batch_change:
            # Appended to the document the repository is about to save whole,
            # the same way a group move is.
            entry.batch_history.append(
                BatchChange(
                    from_batch=batch_change["from"],
                    to_batch=batch_change["to"],
                    reason=batch_change["reason"],
                    by=actor_id,
                    by_name=await self.actor_name(actor_id),
                )
            )
        # Moving a student between groups is the one edit this board has to be
        # able to show afterwards, so it is recorded rather than just written.
        # The name lookup is guarded because it costs a query and almost no
        # edit through here touches the group.
        moved = (
            pop_group_move(
                entry, update_data, actor_id=actor_id, actor_name=await self.actor_name(actor_id)
            )
            if "foundation_group" in update_data or "foundation_group_direct" in update_data
            else None
        )
        update_data["updated_by"] = actor_id
        await self.entries.update(entry, update_data)
        # A converted student is on the Foundation board too, reading the
        # group off their lead. Moved after the entry is saved, so a failure
        # here leaves the two out of step rather than losing the move entirely.
        if moved:
            await mirror_group_move(entry, actor_id=actor_id, actor_name=await self.actor_name(actor_id))
        if rejoin_answered:
            await mirror_rejoin(entry, actor_id=actor_id)
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="InductionEntry",
            entity_id=str(entry.id),
            # The move goes in beside the plain field writes rather than into
            # them: what the log wants is where the student went, not the whole
            # history it was appended to.
            changes={
                **update_data,
                **({"foundation_group": moved} if moved else {}),
                **({"batch_number": batch_change} if batch_change else {}),
            },
        )
        return entry

    async def update_details(
        self, entry_id: uuid.UUID, data: InductionDetailsUpdate, *, actor_id: uuid.UUID | None
    ) -> InductionEntry:
        """Saves the post-call form. Pages arrive one at a time as the user
        moves through it, so an absent page leaves what's already stored alone
        rather than blanking it - `exclude_unset` on each group means clearing
        a single answer still works, but skipping a page doesn't wipe it."""
        entry = await self.get(entry_id)
        was_signed = entry.other_details.terms_form_signed
        groups = {
            "qualification": InductionQualification,
            "placement": InductionPlacement,
            "remarks": InductionRemarks,
            "other_details": InductionOtherDetails,
        }
        changed = []
        for name, model in groups.items():
            page = getattr(data, name)
            if page is None:
                continue
            merged = getattr(entry, name).model_dump()
            merged.update(page.model_dump(exclude_unset=True))
            setattr(entry, name, model(**merged))
            changed.append(name)

        # The terms tick on page four is the same fact the register keeps, so
        # it earns the same attribution - stamped here rather than only in the
        # register, or half the signatures would have no name against them.
        if entry.other_details.terms_form_signed != was_signed:
            stamp_terms_signature(
                entry.other_details,
                signed=entry.other_details.terms_form_signed,
                actor_id=actor_id,
                actor_name=await self.actor_name(actor_id),
            )

        entry.updated_by = actor_id
        entry.touch(actor_id)
        await entry.save()
        await self.audit.record(
            user_id=actor_id,
            action="UPDATE",
            entity_type="InductionEntry",
            entity_id=str(entry.id),
            changes={"details": changed},
        )
        return entry

    async def delete(self, entry_id: uuid.UUID, *, reason: str, actor_id: uuid.UUID | None) -> None:
        """Soft-deletes an induction entry, with the reason the Deleted History
        lists against it - see LeadService.delete.

        Allowed on every tab. On the Moved tab it removes only the induction
        record: the Foundation lead it became is a lead of its own, deleted
        from the Foundation board if it is to go too.
        """
        entry = await self.get(entry_id)
        note = reason.strip()
        if len(note) < 3:
            raise BadRequestError("Give a reason for deleting this entry.")
        await self.entries.delete(entry, actor_id=actor_id, reason=note)
        await self.audit.record(
            user_id=actor_id,
            action="DELETE",
            entity_type="InductionEntry",
            entity_id=str(entry.id),
            changes={"reason": note},
        )

    async def list_deleted(self, params: PaginationParams, *, scope: str | None = None) -> PaginatedResponse:
        """The Induction board's Deleted History, most recent first. Only
        entries deleted with a reason, for the reason LeadService.list_deleted
        gives."""
        items, total = await self.entries.list(
            page=params.page,
            page_size=params.page_size,
            search=params.search,
            search_fields=["name", "phone"],
            sort_by="deleted_at",
            sort_order="desc",
            include_deleted=True,
            filters={"is_deleted": True, "deleted_reason": {"$ne": None}, "section": scope},
        )
        names = await self.users.names_by_id(entry.deleted_by for entry in items)
        rows = [
            DeletedInductionEntryResponse.model_validate(entry).model_copy(
                update={"deleted_by_name": names.get(entry.deleted_by)}
            )
            for entry in items
        ]
        return PaginatedResponse.build(rows, total, params.page, params.page_size)
