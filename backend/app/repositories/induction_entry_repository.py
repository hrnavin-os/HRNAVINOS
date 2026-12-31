"""Data access for InductionEntry documents."""
import re
import uuid
from typing import Literal

from app.database.base import utcnow
from app.models.enums import InductionStatus
from app.models.induction_entry import InductionEntry
from app.repositories.base_repository import BaseRepository

# `$eq: None` rather than a plain None because it must also match entries
# created before the field existed, where the key is absent rather than null.
NOT_CONVERTED = {"foundation_lead_id": {"$eq": None}}
CONVERTED = {"foundation_lead_id": {"$ne": None}}

# A candidate has quit when their induction call remark says so.
#
# Matched on the word rather than against a list of the exact options, and that
# is deliberate: every quit disposition contains "quit" and no other one does
# ("Quit - Before Induction Call", "DAY-3 QUIT", "Quit-G2-After Demo Class"),
# so this classifies them all without the backend holding a second copy of a
# list that lives in the frontend - and a copy is what silently stops matching
# the day somebody adds an option to one side only. New quit wordings are
# covered automatically as long as they say quit, which they must to be
# readable anyway.
QUIT_REMARK = {"call_remark": {"$regex": "quit", "$options": "i"}}
NOT_QUIT = {"call_remark": {"$not": {"$regex": "quit", "$options": "i"}}}

# The induction call has happened: the Completed group of remarks ("Induction
# Call Completed - Gmeet", "... - Phone Call"). On the phrase rather than the
# two options for the same reason as QUIT_REMARK - a hand-typed "Induction call
# completed - WhatsApp" is a completed call too.
COMPLETED_REMARK = {"call_remark": {"$regex": "induction call completed", "$options": "i"}}


# Moved to Foundation, wherever it is counted: they became a lead and have not
# quit since. The board, the dashboard and Statistics all read this, so the
# three show one number. A candidate who moved and later quit is a quit.
MOVED = {**CONVERTED, **NOT_QUIT}
# The same rule inside a $group, where one pass counts moved and quit together.
IS_QUIT = {"$regexMatch": {"input": {"$ifNull": ["$call_remark", ""]}, "regex": "quit", "options": "i"}}
IS_MOVED = {"$and": [{"$ne": [{"$ifNull": ["$foundation_lead_id", None]}, None]}, {"$not": [IS_QUIT]}]}


def status_query(status: InductionStatus) -> dict:
    """The stored-field query behind a derived InductionStatus.

    Mirrors InductionEntry.status - that property answers for one entry, this
    lets the database answer for thousands without loading them. Both read the
    same fields, so they cannot classify the same entry differently.

    Quit is excluded from the other two rather than sitting alongside them, so
    the three buckets partition the board and the cards sum to its total.
    """
    if status == InductionStatus.QUIT:
        return QUIT_REMARK
    if status == InductionStatus.MOVED_TO_FOUNDATION:
        return MOVED
    return {**NOT_CONVERTED, **NOT_QUIT}


class InductionEntryRepository(BaseRepository[InductionEntry]):
    model = InductionEntry

    def __init__(self) -> None:
        super().__init__(InductionEntry)

    # The fields the board's search box looks in. Held here rather than passed
    # in, because the counts and the listing have to search the same places -
    # a card counting rows the table wouldn't show is the whole bug.
    SEARCH_FIELDS = ["name", "phone", "email", "sales_person", "lead_source", "category"]

    def board_query(
        self, status: InductionStatus, *, search: str | None = None, filters: dict | None = None
    ) -> dict:
        """Exactly the query the board's table runs, for one tab.

        One method because the table and the three cards above it have to be
        looking at the same population - the cards are a summary of the rows,
        and a summary built from a second, separately-written query is only a
        summary until the two drift.
        """
        return self._build_query(
            search=search,
            search_fields=self.SEARCH_FIELDS,
            include_deleted=False,
            filters={**(filters or {}), **status_query(status)},
        )

    async def count_by_section_all(
        self, status: InductionStatus, *, search: str | None = None, filters: dict | None = None
    ) -> dict[str, int]:
        """{section code: count} for the stat cards, within one tab.

        Scoped by status so the cards count the same population as the table
        beneath them - cards that keep counting the pending entries while the
        Moved tab is open are just wrong - and by the filter row for the same
        reason.

        Aggregated rather than counted per section in a loop, so adding a
        section doesn't add a round trip.
        """
        rows = await InductionEntry.aggregate(
            [
                {
                    "$match": {
                        **self.board_query(status, search=search, filters=filters),
                        "section": {"$ne": None},
                    }
                },
                {"$group": {"_id": "$section", "count": {"$sum": 1}}},
            ]
        ).to_list()
        return {row["_id"]: row["count"] for row in rows}

    async def ids_matching(
        self, *, lead_source: str | None = None, sales_person: str | None = None
    ) -> list[uuid.UUID]:
        """Every entry with this Lead Source and this Sales Person, whichever
        of the two are given, for the Foundation board's filters of those names
        - both are recorded on the induction call, not on the lead it later
        turned into. One query for the pair, so picking both means entries
        that have both.

        Deleted entries included: removing the call record doesn't change
        where the lead it brought in came from, or who brought it in. Through
        Motor's distinct because only the ids are wanted, not thousands of
        whole documents."""
        query: dict = {}
        for field, value in (("lead_source", lead_source), ("sales_person", sales_person)):
            if value is None:
                continue
            words = value.split()
            if not words:
                return []
            # Typed by hand, so the same source is stored as "Direct Instagram",
            # "Direct instagram" and "Direct  Instagram ". All of them are the
            # one option the filter offers (see distinct_spellings), so all of
            # them are what picking it matches: any case, any run of spaces.
            pattern = r"^\s*" + r"\s+".join(re.escape(word) for word in words) + r"\s*$"
            query[field] = {"$regex": pattern, "$options": "i"}
        return await InductionEntry.get_motor_collection().distinct("_id", query)

    async def batch_numbers(self, entry_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        """The batch entered on each of these entries, for the ones that have
        one - for the Foundation board's Batch filter, where an induction batch
        is the one a lead is shown in. Deleted entries included, as the board
        still shows the batch off one."""
        if not entry_ids:
            return {}
        rows = await InductionEntry.get_motor_collection().find(
            {"_id": {"$in": entry_ids}, "batch_number": {"$ne": None}}, {"batch_number": 1}
        ).to_list(None)
        return {row["_id"]: row["batch_number"] for row in rows}

    async def distinct_spellings(
        self, field: Literal["lead_source", "sales_person"], entry_ids: list[uuid.UUID]
    ) -> list[str]:
        """The Lead Sources or Sales Persons among these entries, for the
        Foundation board's filter options - one per source or person, however
        many ways it was typed.

        Values differing only in case or spacing are one. Each is shown the way
        most entries spell it, so a one-off "Direct instagram" doesn't get to
        name the option."""
        rows = await InductionEntry.get_motor_collection().aggregate(
            [
                {"$match": {"_id": {"$in": entry_ids}, field: {"$ne": None}}},
                {"$group": {"_id": f"${field}", "count": {"$sum": 1}}},
            ]
        ).to_list(None)
        best: dict[str, tuple[int, str]] = {}
        for row in rows:
            label = " ".join((row["_id"] or "").split())
            if not label:
                continue
            key = label.lower()
            # Most-used spelling wins; ties go to the alphabetically first, so
            # the label doesn't change from one load to the next.
            if key not in best or (row["count"], best[key][1]) > (best[key][0], label):
                best[key] = (row["count"], label)
        return sorted((label for _, label in best.values()), key=str.lower)

    async def list_all_for_options(
        self, *, status: InductionStatus, section: str | None = None
    ) -> list[InductionEntry]:
        """Every live entry in one tab, for building the filter dropdowns'
        option lists. Narrowed to one section for a Section Admin."""
        query: dict = {"is_deleted": False, **status_query(status)}
        if section:
            query["section"] = section
        return await InductionEntry.find(query).to_list()

    async def count_all(
        self, status: InductionStatus, *, search: str | None = None, filters: dict | None = None
    ) -> int:
        return await InductionEntry.find(self.board_query(status, search=search, filters=filters)).count()

    async def count_by_status(
        self, *, search: str | None = None, filters: dict | None = None
    ) -> dict[str, int]:
        """One count per tab, so each tab can show how much is behind it
        without opening it.

        Every tab is counted under the same filters, which is what makes the
        cards a breakdown of the filtered board rather than of the whole of it:
        filter to one assignee and each card says how many of *their* students
        are pending, moved and quit.
        """
        return {
            status.value: await self.count_all(status, search=search, filters=filters)
            for status in InductionStatus
        }

    async def count_whatsapp_added_by_status(
        self, *, search: str | None = None, filters: dict | None = None
    ) -> dict[str, int]:
        """How many of each tab are ticked as added to the WhatsApp group,
        under the same filters as count_by_status - so "added" and the tab's
        total count the same rows, and "not added" is their difference."""
        return await self.count_by_status(
            search=search, filters={**(filters or {}), "other_details.whatsapp_group_added": True}
        )

    async def find_unconverted_by_phone(self, phone_normalized: str) -> InductionEntry | None:
        """The induction entry a Foundation Form submission with this number
        should link to, if there is one.

        Already-converted entries are excluded so a second person reusing a
        number - or a resubmission - can't be linked to a record that has
        already moved to Foundation.

        Newest registration wins when the same number was keyed in more than
        once: that's the round of induction the student actually just came
        through, so it's the one whose details belong with the submission.
        """
        matches = await (
            InductionEntry.find({"is_deleted": False, "phone_normalized": phone_normalized, **NOT_CONVERTED})
            .sort("-registration_date", "-created_at")
            .limit(1)
            .to_list()
        )
        return matches[0] if matches else None

    async def release_from_lead(self, lead_id: uuid.UUID, *, actor_id: uuid.UUID | None) -> int:
        """Hands the entries that moved to this Foundation lead back to the
        Induction board, for when the lead is deleted. The same repair a
        Foundation reset makes - see SettingsService.reset_leads. Returns how
        many were handed back."""
        result = await InductionEntry.find({"is_deleted": False, "foundation_lead_id": lead_id}).update(
            {
                "$set": {
                    "foundation_lead_id": None,
                    "converted_at": None,
                    "updated_at": utcnow(),
                    "updated_by": actor_id,
                }
            }
        )
        return result.modified_count

    async def count_converted(self) -> int:
        return await InductionEntry.find(
            {"is_deleted": False, "foundation_lead_id": {"$ne": None}}
        ).count()
