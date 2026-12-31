"""Live queries backing the Reports module.

They read what the institute works in - the leads with their payments, and the
Student Portal's classes. The payments, admissions and attendance collections
they used to read are never filled in here, so three of the four reports were
always empty.
"""
import uuid
from collections import defaultdict
from decimal import Decimal

from app.models.batch import Batch
from app.models.class_session import ClassSession, SessionAttendance, resolve
from app.models.enums import LeadStatus, StudentStatus
from app.models.lead import Lead
from app.models.student import Student
from app.services.class_attendance_service import local_today
from app.services.payment_ledger import RECEIVED_KINDS

# The boards' own population: a row still waiting in Form Check isn't a lead.
_LEADS = {"is_deleted": False, "reviewed": {"$ne": False}}

NO_DATE = "Date not recorded"
NO_COURSE = "No course"

# The stages in board order, Quit last.
_STAGES = [
    LeadStatus.NEW_LEAD, LeadStatus.RNR, LeadStatus.PRE_SCREENING, LeadStatus.TOKEN_AMOUNT,
    LeadStatus.FINANCIAL_APPROVAL, LeadStatus.BATCH_CONFIRMATION, LeadStatus.LOST,
]


def _payments(lead: Lead) -> list[tuple[str, Decimal]]:
    """(month, amount) of everything collected on a lead, by the dashboard's
    rule: its payment collection where that recorded anything, the old Paying
    Amount field otherwise. GST is left out, as it is everywhere."""
    received = [
        (entry.paid_at.strftime("%Y-%m") if entry.paid_at else NO_DATE, entry.collected())
        for entry in lead.installments
        # No kind: a plan slot from before the collection was free-form.
        if (entry.kind is None or entry.kind in RECEIVED_KINDS) and entry.collected() > 0
    ]
    if received:
        return received
    return [(NO_DATE, Decimal(lead.paying_amount))] if lead.paying_amount else []


class ReportAggregationRepository:
    async def _leads(self, section: str | None, **extra) -> list[Lead]:
        query = {**_LEADS, **extra}
        if section:
            query["section"] = section
        return await Lead.find(query).to_list()

    async def revenue_by_month(self, section: str | None = None, limit_months: int = 12) -> list[dict]:
        """Newest month first, and last what was collected without a date on
        it, so the page adds up to the dashboard's Collected."""
        months: dict[str, list[Decimal]] = defaultdict(list)
        for lead in await self._leads(section):
            for month, amount in _payments(lead):
                months[month].append(amount)
        undated = months.pop(NO_DATE, None)
        rows = [(month, months[month]) for month in sorted(months, reverse=True)[:limit_months]]
        if undated:
            rows.append((NO_DATE, undated))
        return [
            {"month": month, "total_collected": sum(amounts, Decimal(0)), "payment_count": len(amounts)}
            for month, amounts in rows
        ]

    async def admissions_by_course(self, section: str | None = None) -> list[dict]:
        """The students at Batch Confirmation, by the course they took."""
        courses: dict[str, list[Decimal]] = defaultdict(list)
        for lead in await self._leads(section, status=LeadStatus.BATCH_CONFIRMATION.value):
            paid = sum((amount for _, amount in _payments(lead)), Decimal(0))
            courses[lead.course_interest or NO_COURSE].append(paid)
        rows = [
            {"course_name": course, "admissions_count": len(paid), "total_revenue": sum(paid, Decimal(0))}
            for course, paid in courses.items()
        ]
        return sorted(rows, key=lambda row: (-row["admissions_count"], row["course_name"]))

    async def attendance_by_batch(self, section: str | None = None) -> list[dict]:
        """Every batch with a class held, over the students in it now - counted
        as the Student Portal's own attendance is."""
        today = local_today()
        sessions: dict[uuid.UUID, list[ClassSession]] = defaultdict(list)
        for session in await ClassSession.find({"is_deleted": False}).to_list():
            if session.held_on <= today:
                sessions[session.batch_id].append(session)
        if not sessions:
            return []
        students: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        for student in await Student.find(
            {"batch_id": {"$in": list(sessions)}, "is_deleted": False, "status": {"$ne": StudentStatus.DROPPED.value}}
        ).to_list():
            students[student.batch_id].append(student.id)
        marks = {
            (row.session_id, row.student_id): row
            for row in await SessionAttendance.find(
                # By class, not by the row's batch: a student moved to another
                # batch takes their old rows' batch_id with them.
                {"session_id": {"$in": [session.id for held in sessions.values() for session in held]}}
            ).to_list()
        }
        rows = []
        for batch in await Batch.find({"_id": {"$in": list(sessions)}, "is_deleted": False}).sort("-created_at").to_list():
            seats = [(session.id, student) for session in sessions[batch.id] for student in students[batch.id]]
            present = sum(1 for seat in seats if resolve(marks.get(seat), held=True)[0])
            rows.append(
                {
                    "batch_name": batch.name,
                    "total_sessions": len(sessions[batch.id]),
                    "present_count": present,
                    "absent_count": len(seats) - present,
                    "attendance_rate": round(present * 100 / len(seats), 2) if seats else 0.0,
                }
            )
        return rows

    async def lead_conversion(self, section: str | None = None) -> list[dict]:
        match = {**_LEADS, **({"section": section} if section else {})}
        rows = await Lead.aggregate([{"$match": match}, {"$group": {"_id": "$status", "count": {"$sum": 1}}}]).to_list()
        counts = {row["_id"]: row["count"] for row in rows}
        return [{"status": stage.value, "count": counts[stage.value]} for stage in _STAGES if counts.get(stage.value)]
