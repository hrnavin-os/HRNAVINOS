"""The Attendance Coordinator's Onboarded Students menu: who is listed, and the
read-only popup of a student's details, course, fees and course progress."""
from datetime import date, timedelta
from decimal import Decimal

from app.core.security import hash_password
from app.database.base import utcnow
from app.models.batch import Batch
from app.models.class_session import ClassSession, SessionAttendance
from app.models.course import Course
from app.models.enums import LeadStatus, PaymentEntryKind
from app.models.lead import Lead, PaymentInstallment
from app.models.role import Role
from app.models.student import Student
from app.models.user import User
from app.services.class_attendance_service import local_today

URL = "/api/v1/onboarded-students"


async def _login_as(client, role_name: str, email: str) -> dict:
    role = await Role.find_one({"name": role_name, "is_deleted": False})
    await User(
        email=email,
        first_name="Test",
        last_name=role_name,
        password_hash=hash_password("Passw0rd!23"),
        role_id=role.id,
        is_active=True,
    ).insert()
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": "Passw0rd!23"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def _lead(name, phone, *, status=LeadStatus.TOKEN_AMOUNT, remark="onboarded", **fields) -> Lead:
    lead = Lead(name=name, phone=phone, status=status, payment_call_remarks=remark, **fields)
    await lead.insert()
    return lead


def _ledger(paid: int, owed: int) -> list[PaymentInstallment]:
    return [
        PaymentInstallment(
            kind=PaymentEntryKind.TOKEN, label="Token", amount=Decimal(paid), paid=True, finance_approved_at=utcnow()
        ),
        PaymentInstallment(kind=PaymentEntryKind.BALANCE, label="Balance", amount=Decimal(owed)),
    ]


async def test_the_list_holds_only_onboarded_leads_that_are_not_lost(seeded):
    client = seeded
    headers = await _login_as(client, "Attendance Coordinator", "attendance@example.com")
    waiting = await _lead("Waiting Student", "9000000101", section="a", installments=_ledger(5000, 25000))
    enrolled = await _lead("Enrolled Student", "9000000102", status=LeadStatus.BATCH_CONFIRMATION)
    await _lead("Lost Student", "9000000103", status=LeadStatus.LOST)
    await _lead("Not Onboarded", "9000000104", remark=None)
    await _lead("Deleted", "9000000105", is_deleted=True)

    response = await client.get(URL, headers=headers)
    assert response.status_code == 200, response.text
    rows = {row["name"]: row for row in response.json()["items"]}
    assert set(rows) == {"Waiting Student", "Enrolled Student"}
    assert rows["Waiting Student"]["in_batch"] is False
    assert rows["Enrolled Student"]["in_batch"] is True
    assert Decimal(rows["Waiting Student"]["paid"]) == 5000
    assert Decimal(rows["Waiting Student"]["balance"]) == 25000

    stats = (await client.get(f"{URL}/stats", headers=headers)).json()
    assert stats == {"total": 2, "in_batch": 1, "awaiting_batch": 1}

    awaiting = (await client.get(URL, headers=headers, params={"stage": "awaiting_batch"})).json()["items"]
    assert [row["id"] for row in awaiting] == [str(waiting.id)]
    in_batch = (await client.get(URL, headers=headers, params={"stage": "in_batch"})).json()["items"]
    assert [row["id"] for row in in_batch] == [str(enrolled.id)]
    found = (await client.get(URL, headers=headers, params={"search": "9000000101"})).json()["items"]
    assert [row["id"] for row in found] == [str(waiting.id)]


async def test_the_popup_shows_details_course_fees_and_progress(seeded):
    client = seeded
    headers = await _login_as(client, "Attendance Coordinator", "attendance@example.com")
    course = Course(name="HR Generalist", code="HRG-1", duration_weeks=8, fee="15000")
    await course.insert()
    batch = Batch(course_id=course.id, name="Batch-7", start_date=date(2026, 9, 1), end_date=date(2026, 11, 1))
    await batch.insert()
    lead = await _lead(
        "Enrolled Student",
        "9000000102",
        email="enrolled@mail.com",
        status=LeadStatus.BATCH_CONFIRMATION,
        installments=_ledger(10000, 20000),
    )
    student = Student(
        first_name="Enrolled",
        last_name="Student",
        email="enrolled@mail.com",
        batch_id=batch.id,
        course_id=course.id,
        admission_date=date(2026, 9, 1),
        lead_id=lead.id,
    )
    await student.insert()
    for sequence, held_on in ((1, local_today() - timedelta(days=2)), (2, local_today() - timedelta(days=1)),
                              (3, local_today() + timedelta(days=3)), (4, local_today() + timedelta(days=7))):
        session = ClassSession(batch_id=batch.id, sequence=sequence, title=f"Class {sequence}", held_on=held_on)
        await session.insert()
        # At the first class, not the second.
        if sequence == 1:
            await SessionAttendance(
                session_id=session.id, student_id=student.id, batch_id=batch.id, override=True
            ).insert()

    response = await client.get(f"{URL}/{lead.id}", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["basic"]["name"] == "Enrolled Student"
    assert body["basic"]["email"] == "enrolled@mail.com"
    assert body["course"]["batch_name"] == "Batch-7"
    assert Decimal(body["fees"]["fee"]) == 30000
    assert Decimal(body["fees"]["approved_amount"]) == 10000
    assert Decimal(body["fees"]["pending_amount"]) == 20000
    progress = body["progress"]
    assert (progress["classes_held"], progress["classes_total"]) == (2, 4)
    # Their own progress: one class attended of four, not the batch's two held.
    assert progress["classes_attended"] == 1
    assert Decimal(progress["percent"]) == 25
    assert Decimal(progress["attendance_percent"]) == 50
    assert progress["next_class"]["title"] == "Class 3"


async def test_a_student_with_no_batch_has_no_progress_yet(seeded):
    client = seeded
    headers = await _login_as(client, "Attendance Coordinator", "attendance@example.com")
    lead = await _lead("Waiting Student", "9000000101")

    body = (await client.get(f"{URL}/{lead.id}", headers=headers)).json()
    assert body["progress"] is None
    assert body["basic"]["has_portal_login"] is False


async def test_a_lead_off_the_list_is_not_found(seeded):
    client = seeded
    headers = await _login_as(client, "Attendance Coordinator", "attendance@example.com")
    lost = await _lead("Lost Student", "9000000103", status=LeadStatus.LOST)
    assert (await client.get(f"{URL}/{lost.id}", headers=headers)).status_code == 404


async def test_only_roles_granted_the_menu_can_open_it(seeded):
    client = seeded
    headers = await _login_as(client, "Operation Coordinator", "ops@example.com")
    assert (await client.get(URL, headers=headers)).status_code == 403
