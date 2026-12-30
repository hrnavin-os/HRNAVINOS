"""Student IDs ("B31G2SB001") and payments a student submits from their own
link: Full or EMI, with a screenshot, verified by Finance on Income Approvals.

Everything runs against the throwaway test database the `client` fixture
creates and drops; nothing here touches real records."""
import asyncio
import uuid

import pytest

from app.core.security import hash_password
from app.models.enums import NotificationCategory
from app.models.lead import Lead
from app.models.notification import Notification
from app.models.role import Role
from app.models.student import Student
from app.models.user import User
from app.services.student_code_service import StudentCodeService, format_code
from app.services.student_enrollment_service import StudentEnrollmentService
from app.tests.test_part_payment import PNG, pay

PUBLIC = "/api/v1/public/student-portal"
DUE = "2099-12-27"
SCREENSHOT = {"file": ("screenshot.png", PNG, "image/png")}


@pytest.fixture
def uploads(monkeypatch, tmp_path):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def lead_in_class(client, auth_headers, *, phone: str, batch="31", group=2, first="5000", plan="emi_6_weeks"):
    """A lead whose first payment Finance has approved, in `batch` and `group`."""
    await client.get("/api/v1/leads/course-catalog", headers=auth_headers)
    created = await client.post(
        "/api/v1/leads",
        headers=auth_headers,
        json={
            "name": f"Student {phone[-3:]}",
            "phone": phone,
            "program_interest": "recruitment_internship",
            "payment_plan": plan,
            "batch_number": batch,
            "foundation_group": group,
        },
    )
    assert created.status_code == 201, created.text
    lead_id = created.json()["id"]
    paid = await pay(client, auth_headers, lead_id, received_amount=first, balance_due_at=DUE)
    assert paid.status_code == 200, paid.text
    approved = await client.post(f"/api/v1/leads/{lead_id}/finance-approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    return lead_id


async def student_of(lead_id: str) -> Student:
    return await Student.find_one({"lead_id": uuid.UUID(lead_id)})


async def signed_link(client, auth_headers, lead_id: str) -> str:
    student = await student_of(lead_id)
    issued = await client.post(f"/api/v1/student-portal/students/{student.id}/link", headers=auth_headers)
    assert issued.status_code == 200, issued.text
    token = (await Student.get(student.id)).portal_token
    signed = await client.post(f"{PUBLIC}/{token}/terms", data={"signed_name": "Student Signature", "agreed": "true"})
    assert signed.status_code == 200, signed.text
    return token


async def make_user(role_name: str, email: str) -> User:
    role = await Role.find_one({"name": role_name})
    user = User(
        email=email,
        first_name="Test",
        last_name=role_name,
        password_hash=hash_password("Passw0rd!23"),
        role_id=role.id,
        is_active=True,
    )
    await user.insert()
    return user


# ---------------------------------------------------------------------------
# Student ID
# ---------------------------------------------------------------------------


def test_the_code_reads_batch_group_sb_and_a_three_digit_number():
    assert format_code(31, 2, 1) == "B31G2SB001"
    assert format_code(31, 2, 45) == "B31G2SB045"
    assert format_code(7, 1, 1000) == "B7G1SB1000"


async def test_finance_approval_issues_sequential_ids_per_batch_and_group(client, auth_headers, uploads):
    first = await lead_in_class(client, auth_headers, phone="9000000001")
    second = await lead_in_class(client, auth_headers, phone="9000000002")
    other_group = await lead_in_class(client, auth_headers, phone="9000000003", group=1)

    # Issued by the approval itself, without anybody opening the portal.
    assert (await student_of(first)).student_code == "B31G2SB001"
    assert (await student_of(second)).student_code == "B31G2SB002"
    assert (await student_of(other_group)).student_code == "B31G1SB001"
    # Mirrored on the lead, for Finance's boards.
    body = (await client.get(f"/api/v1/leads/{second}", headers=auth_headers)).json()
    assert body["student_code"] == "B31G2SB002"


async def test_no_id_until_batch_and_group_are_known_then_it_is_issued(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000011", group=None)
    assert (await student_of(lead_id)).student_code is None

    updated = await client.put(f"/api/v1/leads/{lead_id}", headers=auth_headers, json={"foundation_group": 2})
    assert updated.status_code == 200, updated.text
    await StudentEnrollmentService().sync()

    assert (await student_of(lead_id)).student_code == "B31G2SB001"


async def test_an_issued_id_never_changes(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000021")
    assert (await student_of(lead_id)).student_code == "B31G2SB001"

    await client.put(f"/api/v1/leads/{lead_id}", headers=auth_headers, json={"foundation_group": 1})
    await StudentEnrollmentService().sync()

    assert (await student_of(lead_id)).student_code == "B31G2SB001"


async def test_simultaneous_issues_never_share_a_number(client, auth_headers, uploads):
    lead_ids = [
        await lead_in_class(client, auth_headers, phone=f"90000001{n:02d}", group=None) for n in range(8)
    ]
    students = [await student_of(lead_id) for lead_id in lead_ids]
    assert all(student.student_code is None for student in students)

    codes = await asyncio.gather(
        *(StudentCodeService().assign(student, batch_number=40, group=1) for student in students)
    )

    assert sorted(codes) == [format_code(40, 1, n) for n in range(1, 9)]


async def test_the_counter_never_reissues_a_number_already_on_record(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000031", group=None)
    taken = await lead_in_class(client, auth_headers, phone="9000000032", group=None)
    # An ID already on a student, written before the counter knew of it.
    await Student.get_motor_collection().update_one(
        {"_id": (await student_of(taken)).id}, {"$set": {"student_code": "B50G1SB007"}}
    )

    assert await StudentCodeService().assign(await student_of(lead_id), batch_number=50, group=1) == "B50G1SB008"


# ---------------------------------------------------------------------------
# Payments from the student's link
# ---------------------------------------------------------------------------


async def test_the_link_shows_the_id_and_the_fee(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000041")
    token = await signed_link(client, auth_headers, lead_id)

    page = (await client.get(f"{PUBLIC}/{token}")).json()

    assert page["student_code"] == "B31G2SB001"
    payments = page["payments"]
    assert float(payments["approved_amount"]) == 5000
    assert float(payments["awaiting_amount"]) == 0
    assert float(payments["pending_amount"]) == float(payments["fee"]) - 5000
    assert payments["can_submit"] is True
    assert [entry["status"] for entry in payments["entries"]] == ["approved"]


async def test_no_payments_before_the_terms_are_signed(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000042")
    student = await student_of(lead_id)
    await client.post(f"/api/v1/student-portal/students/{student.id}/link", headers=auth_headers)
    token = (await Student.get(student.id)).portal_token

    assert (await client.get(f"{PUBLIC}/{token}")).json()["payments"] is None
    response = await client.post(
        f"{PUBLIC}/{token}/payments", data={"payment_type": "emi", "mode": "upi", "amount": "1000"}, files=SCREENSHOT
    )
    assert response.status_code == 403


async def test_an_emi_payment_goes_to_finance_and_notifies_finance_and_coordinators(client, auth_headers, uploads):
    finance = await make_user("Finance", "finance.user@example.com")
    coordinator = await make_user("Operation Coordinator", "coordinator.user@example.com")
    lead_id = await lead_in_class(client, auth_headers, phone="9000000051")
    token = await signed_link(client, auth_headers, lead_id)

    response = await client.post(
        f"{PUBLIC}/{token}/payments",
        data={"payment_type": "emi", "mode": "upi", "amount": "2000", "transaction_id": "UTR123"},
        files=SCREENSHOT,
    )

    assert response.status_code == 200, response.text
    payments = response.json()["payments"]
    assert float(payments["awaiting_amount"]) == 2000
    assert payments["can_submit"] is False  # one at a time
    latest = payments["entries"][-1]
    assert latest["status"] == "awaiting" and latest["submitted_by_student"] is True
    assert latest["payment_type"] == "emi" and latest["proof_urls"]

    # On Finance's Income Approvals list, like a payment staff recorded.
    listed = await client.get("/api/v1/leads", headers=auth_headers, params={"awaiting_finance": "true"})
    assert [lead["id"] for lead in listed.json()["items"]] == [lead_id]

    sent = await Notification.find({"category": NotificationCategory.PAYMENT_SUBMITTED}).to_list()
    by_user = {note.user_id: note for note in sent}
    assert by_user[finance.id].link == "/payments"
    assert by_user[coordinator.id].link == "/invoice-approvals"
    message = by_user[finance.id].message
    assert "B31G2SB001" in message and "EMI Payment" in message and "₹2,000" in message
    assert "awaiting verification" in message

    # A second one waits until Finance has checked the first.
    again = await client.post(
        f"{PUBLIC}/{token}/payments", data={"payment_type": "emi", "mode": "upi", "amount": "500"}, files=SCREENSHOT
    )
    assert again.status_code == 400


async def test_opening_the_notification_does_not_move_the_lead(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000052")
    token = await signed_link(client, auth_headers, lead_id)
    await client.post(
        f"{PUBLIC}/{token}/payments", data={"payment_type": "emi", "mode": "upi", "amount": "1000"}, files=SCREENSHOT
    )
    note = await Notification.find_one({"category": NotificationCategory.PAYMENT_SUBMITTED})

    opened = await client.post(f"/api/v1/notifications/{note.id}/acknowledge", headers=auth_headers)

    assert opened.status_code == 200, opened.text
    assert (await Lead.get(uuid.UUID(lead_id))).status == "batch_confirmation"


async def test_finance_approval_updates_paid_and_pending(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000061")
    token = await signed_link(client, auth_headers, lead_id)
    before = (await client.get(f"{PUBLIC}/{token}")).json()["payments"]
    await client.post(
        f"{PUBLIC}/{token}/payments", data={"payment_type": "emi", "mode": "card", "amount": "3000"}, files=SCREENSHOT
    )

    approved = await client.post(f"/api/v1/leads/{lead_id}/finance-approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text

    after = (await client.get(f"{PUBLIC}/{token}")).json()["payments"]
    assert float(after["approved_amount"]) == 8000
    assert float(after["pending_amount"]) == float(before["pending_amount"]) - 3000
    assert after["entries"][-1]["status"] == "approved"
    assert after["can_submit"] is True


async def test_finance_rejection_shows_the_reason_and_lets_the_student_pay_again(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000062")
    token = await signed_link(client, auth_headers, lead_id)
    await client.post(
        f"{PUBLIC}/{token}/payments", data={"payment_type": "emi", "mode": "upi", "amount": "1500"}, files=SCREENSHOT
    )

    rejected = await client.post(
        f"/api/v1/leads/{lead_id}/finance-reject", headers=auth_headers, json={"reason": "Not credited to the bank"}
    )
    assert rejected.status_code == 200, rejected.text

    payments = (await client.get(f"{PUBLIC}/{token}")).json()["payments"]
    latest = payments["entries"][-1]
    assert latest["status"] == "rejected" and latest["rejected_reason"] == "Not credited to the bank"
    # A rejected payment isn't counted as paid or as waiting.
    assert float(payments["awaiting_amount"]) == 0
    assert payments["can_submit"] is True


async def test_a_full_payment_is_always_the_whole_balance(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000071")
    token = await signed_link(client, auth_headers, lead_id)
    pending = float((await client.get(f"{PUBLIC}/{token}")).json()["payments"]["pending_amount"])

    response = await client.post(
        f"{PUBLIC}/{token}/payments",
        # A typed amount is ignored for a full payment.
        data={"payment_type": "full", "mode": "netbanking", "amount": "1"},
        files=SCREENSHOT,
    )

    assert response.status_code == 200, response.text
    payments = response.json()["payments"]
    assert float(payments["awaiting_amount"]) == pending
    assert float(payments["pending_amount"]) == 0
    assert payments["entries"][-1]["payment_type"] == "full"


async def test_a_payment_needs_a_screenshot_and_cannot_exceed_the_balance(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000081")
    token = await signed_link(client, auth_headers, lead_id)
    pending = float((await client.get(f"{PUBLIC}/{token}")).json()["payments"]["pending_amount"])

    without = await client.post(f"{PUBLIC}/{token}/payments", data={"payment_type": "emi", "mode": "upi", "amount": "100"})
    assert without.status_code == 422

    too_much = await client.post(
        f"{PUBLIC}/{token}/payments",
        data={"payment_type": "emi", "mode": "upi", "amount": str(pending + 1)},
        files=SCREENSHOT,
    )
    assert too_much.status_code == 400
    # Nothing recorded by either.
    assert (await client.get(f"{PUBLIC}/{token}")).json()["payments"]["entries"][-1]["status"] == "approved"


async def test_staff_see_the_id_and_payments_on_the_student(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000091")
    student = await student_of(lead_id)

    detail = await client.get(f"/api/v1/student-portal/students/{student.id}", headers=auth_headers)

    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["student_code"] == "B31G2SB001"
    assert float(body["payments"]["approved_amount"]) == 5000
