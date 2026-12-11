"""Student IDs: "B31G2SB001".

    B31  - the batch, 31
    G2   - the foundation class group, 2
    SB   - fixed
    001  - the student's number within that batch and group, from 1

Issued once per student, at enrolment (see StudentEnrollmentService, which
enrols a lead when it reaches Batch Confirmation - Finance's first approval is
what moves it there). Never rewritten afterwards: an ID is something students
write on forms and staff search by, so a later batch or group change leaves it
as it was.

Numbering is per batch and group, from a counter kept in its own small
collection and advanced with one atomic `$inc`, so two enrolments at the same
moment - two workers, or two portal loads - can never be handed the same
number. The unique index on Student.student_code is the backstop behind that.
"""
import logging
import re
import uuid

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.models.lead import Lead
from app.models.student import Student

logger = logging.getLogger(__name__)

COUNTER_COLLECTION = "student_code_counters"
FIXED = "SB"
# Three digits as asked ("001"); a batch-group past 999 students simply grows a
# fourth digit rather than failing.
WIDTH = 3
# A handful of tries is plenty: a clash needs a code written by hand outside
# this service, and each retry moves past it.
MAX_ATTEMPTS = 5


def code_prefix(batch_number: int, group: int) -> str:
    return f"B{batch_number}G{group}{FIXED}"


def format_code(batch_number: int, group: int, sequence: int) -> str:
    return f"{code_prefix(batch_number, group)}{sequence:0{WIDTH}d}"


class StudentCodeService:
    def _counters(self):
        return Student.get_motor_collection().database[COUNTER_COLLECTION]

    async def _highest_issued(self, prefix: str) -> int:
        """The highest number already on a student under `prefix`, so the
        counter never hands out one that is taken - whatever state it is in."""
        pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
        cursor = Student.get_motor_collection().find(
            {"student_code": {"$regex": f"^{re.escape(prefix)}\\d+$"}}, {"student_code": 1}
        )
        highest = 0
        async for row in cursor:
            match = pattern.match(row.get("student_code") or "")
            if match:
                highest = max(highest, int(match.group(1)))
        return highest

    async def _next_sequence(self, prefix: str) -> int:
        counters = self._counters()
        # Lifted to at least the highest number on record first ($max never
        # lowers it), then advanced. Both atomic, so concurrent callers each
        # get their own number.
        await counters.update_one(
            {"_id": prefix}, {"$max": {"seq": await self._highest_issued(prefix)}}, upsert=True
        )
        row = await counters.find_one_and_update(
            {"_id": prefix}, {"$inc": {"seq": 1}}, return_document=ReturnDocument.AFTER
        )
        return int(row["seq"])

    async def assign(self, student: Student, *, batch_number: int | None, group: int | None) -> str | None:
        """Gives `student` their ID if they have none and their batch and group
        are both known. Returns the ID they hold afterwards, if any."""
        if student.student_code:
            return student.student_code
        if batch_number is None or group is None or batch_number < 0 or group < 0:
            return None
        prefix = code_prefix(batch_number, group)
        collection = Student.get_motor_collection()
        for _ in range(MAX_ATTEMPTS):
            code = format_code(batch_number, group, await self._next_sequence(prefix))
            try:
                # Conditional on the student still having no ID, so two callers
                # racing over the same student can't both give them one.
                result = await collection.update_one(
                    {"_id": student.id, "student_code": None}, {"$set": {"student_code": code}}
                )
            except DuplicateKeyError:
                logger.warning("Student ID %s already taken; trying the next number.", code)
                continue
            if result.modified_count == 0:
                # Given one by another caller in the meantime.
                fresh = await Student.get(student.id)
                student.student_code = fresh.student_code if fresh else None
                return student.student_code
            student.student_code = code
            await self._mirror_on_lead(student.lead_id, code)
            return code
        logger.error("Could not issue a Student ID under %s after %d attempts.", prefix, MAX_ATTEMPTS)
        return None

    @staticmethod
    async def _mirror_on_lead(lead_id: uuid.UUID | None, code: str) -> None:
        if lead_id is None:
            return
        await Lead.get_motor_collection().update_one({"_id": lead_id}, {"$set": {"student_code": code}})
