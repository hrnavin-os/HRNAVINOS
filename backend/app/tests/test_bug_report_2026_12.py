"""The December 2026 bug report: reports that were always empty, counts that
disagreed between pages, forms that took anything, and access that was wider
than the pages showed."""
from datetime import date, timedelta
from decimal import Decimal

from app.core.security import hash_password
from app.models.batch import Batch
from app.models.class_session import ClassSession, SessionAttendance
from app.models.course import Course
from app.models.enums import InstallmentPaymentMode, LeadStatus, PaymentEntryKind
from app.models.induction_entry import InductionEntry
from app.models.lead import Lead, PaymentInstallment
from app.models.role import Role
from app.models.student import Student
from app.models.user import User
from app.services.class_attendance_service import local_today
from app.utils.categories import match_category, tidy_options

API = "/api/v1"


async def _user(role_name: str, email: str) -> User:
    role = await Role.find_one({"name": role_name, "is_deleted": False})
    user = User(
        email=email, first_name="Test", last_name=role_name, password_hash=hash_password("Passw0rd!23"),
        role_id=role.id, is_active=True,
    )
    await user.insert()
    return user


async def _login(client, email: str) -> dict:
    login = await client.post(f"{API}/auth/login", json={"email": email, "password": "Passw0rd!23"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _payment(amount: int, paid_at: date, **fields) -> PaymentInstallment:
    return PaymentInstallment(
        kind=PaymentEntryKind.PAYMENT, label="Payment 1", amount=Decimal(amount), received_amount=Decimal(amount),
        gst_amount=Decimal(amount) * 18 / 100, mode=InstallmentPaymentMode.UPI, paid=True, paid_at=paid_at, **fields,
    )


async def _lead(name: str, phone: str, **fields) -> Lead:
    lead = Lead(name=name, phone=phone, **fields)
    await lead.insert()
    return lead


# ---------- Reports ----------


async def test_the_reports_read_the_leads_and_classes(client, auth_headers):
    await _lead("One", "9000000201", status=LeadStatus.BATCH_CONFIRMATION, course_interest="HR Recruitment",
                section="a", installments=[_payment(10000, date(2026, 11, 5)), _payment(5000, date(2026, 12, 5))])
    await _lead("Two", "9000000202", status=LeadStatus.FINANCIAL_APPROVAL, course_interest="HR Recruitment",
                section="b", installments=[_payment(7000, date(2026, 12, 6))])
    await _lead("Old", "9000000203", status=LeadStatus.PRE_SCREENING, paying_amount=Decimal(500))
    await _lead("Unchecked", "9000000204", status=LeadStatus.NEW_LEAD, reviewed=False)

    # The fee alone: GST is owed on, not revenue.
    revenue = (await client.get(f"{API}/reports/revenue", headers=auth_headers)).json()
    assert [(row["month"], Decimal(row["total_collected"]), row["payment_count"]) for row in revenue] == [
        ("2026-12", 12000, 2), ("2026-11", 10000, 1), ("Date not recorded", 500, 1),
    ]
    admissions = (await client.get(f"{API}/reports/admissions", headers=auth_headers)).json()
    assert [(row["course_name"], row["admissions_count"], Decimal(row["total_revenue"])) for row in admissions] == [
        ("HR Recruitment", 1, 15000)
    ]
    stages = (await client.get(f"{API}/reports/lead-conversion", headers=auth_headers)).json()
    assert {row["status"]: row["count"] for row in stages} == {
        "pre_screening": 1, "financial_approval": 1, "batch_confirmation": 1,
    }


async def test_attendance_by_batch_counts_the_portal_classes(client, auth_headers):
    course = Course(name="HR", code="HR-1", duration_weeks=8, fee="15000")
    await course.insert()
    batch = Batch(course_id=course.id, name="Batch-9", start_date=date(2026, 9, 1), end_date=date(2026, 11, 1))
    await batch.insert()
    students = []
    for index in range(2):
        student = Student(first_name=f"S{index}", last_name="X", email=f"s{index}@mail.com", batch_id=batch.id,
                          course_id=course.id, admission_date=date(2026, 9, 1))
        await student.insert()
        students.append(student)
    held = ClassSession(batch_id=batch.id, sequence=1, title="One", held_on=local_today() - timedelta(days=1))
    await held.insert()
    await ClassSession(batch_id=batch.id, sequence=2, title="Two", held_on=local_today() + timedelta(days=2)).insert()
    await SessionAttendance(session_id=held.id, student_id=students[0].id, batch_id=batch.id, start_mark=True).insert()

    rows = (await client.get(f"{API}/reports/attendance", headers=auth_headers)).json()
    assert rows == [{"batch_name": "Batch-9", "total_sessions": 1, "present_count": 1, "absent_count": 1,
                     "attendance_rate": 50.0}]


# ---------- One figure on every page ----------


async def test_moved_to_foundation_is_the_same_number_everywhere(client, auth_headers):
    lead = await _lead("Moved", "9000000210")
    for index, remark in enumerate(["Interested", "Quit", None]):
        await InductionEntry(
            name=f"Candidate {index}", phone=f"900000022{index}", registration_date=local_today(),
            call_remark=remark, foundation_lead_id=lead.id if index < 2 else None,
        ).insert()

    stats = (await client.get(f"{API}/induction-entries/stats", headers=auth_headers)).json()
    insights = (await client.get(f"{API}/dashboard/insights", headers=auth_headers)).json()
    analytics = (await client.get(f"{API}/induction-entries/analytics", headers=auth_headers)).json()

    assert stats["by_status"]["moved_to_foundation"] == 1
    assert _find(insights, "moved_to_foundation") == 1
    assert sum(item["moved"] for item in analytics["items"]) == 1
    assert analytics["current"]["moved"] == 1


def _find(body, key):
    if isinstance(body, dict):
        if key in body:
            return body[key]
        body = list(body.values())
    if isinstance(body, list):
        for item in body:
            found = _find(item, key)
            if found is not None:
                return found
    return None


# ---------- Who may do what ----------


async def test_whoever_recorded_a_payment_cannot_approve_it(seeded):
    client = seeded
    recorder = await _user("Finance", "finance1@example.com")
    await _user("Finance", "finance2@example.com")
    lead = await _lead("Paid", "9000000230", status=LeadStatus.FINANCIAL_APPROVAL,
                       installments=[_payment(9000, date(2026, 12, 1), recorded_by=recorder.id)])
    url = f"{API}/leads/{lead.id}/finance-approve"

    own = await client.post(url, headers=await _login(client, "finance1@example.com"))
    assert own.status_code == 403
    assert "somebody else" in own.text
    other = await client.post(url, headers=await _login(client, "finance2@example.com"))
    assert other.status_code == 200, other.text
    # The popup turns Approve off by this.
    assert other.json()["installments"][0]["recorded_by"] == str(recorder.id)


async def test_a_section_admin_cannot_approve_a_payment(seeded):
    client = seeded
    await _user("A-Section Admin", "a-admin@example.com")
    lead = await _lead("Paid", "9000000231", status=LeadStatus.FINANCIAL_APPROVAL, section="a",
                       installments=[_payment(9000, date(2026, 12, 1))])
    refused = await client.post(
        f"{API}/leads/{lead.id}/finance-approve", headers=await _login(client, "a-admin@example.com")
    )
    assert refused.status_code == 403


async def test_a_student_reads_only_their_own_tickets(seeded, auth_headers):
    client = seeded
    await _user("Student", "student@example.com")
    headers = await _login(client, "student@example.com")
    body = {"subject": "Certificate", "description": "When will it be issued?"}
    theirs = (await client.post(f"{API}/tickets", headers=headers, json=body)).json()
    other = (await client.post(f"{API}/tickets", headers=auth_headers, json=body)).json()

    listed = (await client.get(f"{API}/tickets", headers=headers, params={"search": "cert"})).json()
    assert [row["id"] for row in listed["items"]] == [theirs["id"]]
    assert (await client.get(f"{API}/tickets/{other['id']}", headers=headers)).status_code == 404
    assert (await client.get(f"{API}/tickets/{theirs['id']}", headers=headers)).status_code == 200
    assert (await client.get(f"{API}/tickets", headers=auth_headers)).json()["total"] == 2


async def test_staffs_leaves_the_students_out(seeded, auth_headers):
    client = seeded
    student = await _user("Student", "student@example.com")
    await _user("Finance", "finance1@example.com")
    staffs = f"{API}/staffs"
    emails = {row["email"] for row in (await client.get(staffs, headers=auth_headers)).json()["items"]}
    assert "finance1@example.com" in emails
    assert "student@example.com" not in emails
    asked = await client.get(staffs, headers=auth_headers, params={"role_id": str(student.role_id)})
    assert asked.json()["total"] == 0


# ---------- Forms ----------


async def test_the_induction_form_refuses_what_cannot_be_right(client, auth_headers):
    good = {"name": "Meena Kumari", "phone": "9876501234", "registration_date": local_today().isoformat()}
    url = f"{API}/induction-entries"
    for wrong in (
        {"phone": "12345"},
        {"name": "12345"},
        {"email": "meena@mail"},
        {"registration_date": (local_today() + timedelta(days=3)).isoformat()},
    ):
        refused = await client.post(url, headers=auth_headers, json={**good, **wrong})
        assert refused.status_code == 422, (wrong, refused.text)
    assert (await client.post(url, headers=auth_headers, json=good)).status_code == 201


def test_one_spelling_per_category():
    options = tidy_options(["Fresher", "Experienced i HR"], ["Non IT-IT", "Non IT toIT", "Fresher"])
    assert options == ["Fresher", "Experienced in HR", "Non IT to IT"]
    for typed in ("Non IT to IT", "Non IT - IT", "Non IT-IT", "Non IT toIT"):
        assert match_category(typed, options) == "Non IT to IT"
    assert match_category("Astronaut", options) is None
