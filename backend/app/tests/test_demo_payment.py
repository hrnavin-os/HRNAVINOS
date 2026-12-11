"""The demo student's payment, made once at startup: it waits on Finance's
Awaiting Approval and the HR Coordinator, both are told, and their two
approvals open the invoice - the same loop a real student goes through."""
from pathlib import Path

import pytest

from app.database.demo_accounts import DEMO_TRANSACTION_ID, seed_demo_accounts, seed_demo_payment
from app.models.enums import LeadStatus, NotificationCategory
from app.models.lead import Lead
from app.models.notification import Notification
from app.models.student import Student
from app.models.user import User
from app.tests.test_student_teacher_portals import COORDINATOR, FINANCE, MY, STUDENT, login


@pytest.fixture
def uploads(monkeypatch, tmp_path):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
async def demo(seeded):
    assert await seed_demo_accounts() is True
    return seeded


async def test_demo_payment_goes_to_finance_and_the_coordinator(demo, uploads):
    assert await seed_demo_payment() is True
    # Once only.
    assert await seed_demo_payment() is False

    student = await Student.find_one({"email": STUDENT})
    lead = await Lead.get(student.purchase_lead_id)
    assert lead.status == LeadStatus.FINANCIAL_APPROVAL
    assert lead.payment_plan == "two_shot"

    page = (await demo.get(f"{MY}/student", headers=await login(demo, STUDENT))).json()
    [entry] = page["payments"]["entries"]
    assert entry["status"] == "awaiting"
    assert entry["submitted_by_student"] is True
    assert entry["transaction_id"] == DEMO_TRANSACTION_ID
    [proof] = entry["proof_urls"]
    saved = Path(uploads) / proof.removeprefix("/uploads/")
    assert saved.read_bytes().startswith(b"\x89PNG")
    assert page["my_courses"][0]["approval_status"] == "awaiting_approval"

    # On Finance's Awaiting Approval tab.
    finance = await login(demo, FINANCE)
    awaiting = await demo.get("/api/v1/leads", params={"awaiting_finance": "true", "page_size": 100}, headers=finance)
    assert awaiting.status_code == 200, awaiting.text
    assert str(lead.id) in {item["id"] for item in awaiting.json()["items"]}

    # Finance and the coordinators are told.
    told = {
        (await User.get(n.user_id)).email
        for n in await Notification.find({"category": NotificationCategory.PAYMENT_SUBMITTED}).to_list()
    }
    assert {FINANCE, COORDINATOR} <= told

    # Both approve, and the invoice opens.
    assert (await demo.post(f"/api/v1/leads/{lead.id}/finance-approve", headers=finance)).status_code == 200
    coordinator = await login(demo, COORDINATOR)
    approved = await demo.post(
        f"/api/v1/student-portal/students/{student.id}/payments/{entry['index']}/coordinator-approve",
        headers=coordinator,
    )
    assert approved.status_code == 200, approved.text
    student_headers = await login(demo, STUDENT)
    invoice = await demo.get(f"{MY}/student/payments/{entry['index']}/invoice.pdf", headers=student_headers)
    assert invoice.status_code == 200, invoice.text
    # The second half is still the student's to pay.
    page = (await demo.get(f"{MY}/student", headers=student_headers)).json()
    assert page["next_payment"] is not None


async def test_no_demo_payment_for_a_student_who_already_bought(demo, uploads):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    course = page["courses"][0]
    bought = await demo.post(
        f"{MY}/student/purchase",
        headers=student,
        json={"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "full"},
    )
    assert bought.status_code == 200, bought.text
    paid = await demo.post(
        f"{MY}/student/payments",
        headers=student,
        data={"mode": "upi", "transaction_id": "THEIR-OWN"},
        files={"file": ("payment.png", b"\x89PNG\r\n\x1a\n" + b"0" * 16, "image/png")},
    )
    assert paid.status_code == 200, paid.text

    assert await seed_demo_payment() is False
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    assert [entry["transaction_id"] for entry in page["payments"]["entries"]] == ["THEIR-OWN"]
