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
from app.services.student_account_service import DEFAULT_PORTAL_QR_CODE
from app.tests.test_student_teacher_portals import AGREE, COORDINATOR, FINANCE, MY, STUDENT, login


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
    # Paid into the institute's account, as Finance's QR Code column shows it.
    assert lead.qr_code == DEFAULT_PORTAL_QR_CODE
    [payment] = [entry for entry in lead.installments if entry.kind == "payment"]
    assert payment.qr_code == DEFAULT_PORTAL_QR_CODE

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


async def test_a_finished_demo_order_is_closed_for_a_fresh_payment(demo, uploads):
    """An earlier test paid in full and Finance approved it: the demo payment
    closes that order and starts a new one, which waits on Finance."""
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    course = page["courses"][0]
    bought = await demo.post(
        f"{MY}/student/purchase",
        headers=student,
        json={"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "full", **AGREE},
    )
    assert bought.status_code == 200, bought.text
    paid = await demo.post(
        f"{MY}/student/payments",
        headers=student,
        data={"mode": "upi", "transaction_id": "EARLIER-TEST"},
        files={"file": ("payment.png", b"\x89PNG\r\n\x1a\n" + b"0" * 16, "image/png")},
    )
    assert paid.status_code == 200, paid.text
    old_lead_id = (await Student.find_one({"email": STUDENT})).purchase_lead_id
    finance = await login(demo, FINANCE)
    assert (await demo.post(f"/api/v1/leads/{old_lead_id}/finance-approve", headers=finance)).status_code == 200

    assert await seed_demo_payment() is True

    old = await Lead.get(old_lead_id)
    assert old.status == LeadStatus.LOST
    assert old.lost_reason
    assert old.finance_approved_at is not None
    record = await Student.find_one({"email": STUDENT})
    assert record.purchase_lead_id not in (None, old_lead_id)
    assert record.lead_id is None
    assert record.batch_id is not None

    page = (await demo.get(f"{MY}/student", headers=student)).json()
    assert [(e["transaction_id"], e["status"]) for e in page["payments"]["entries"]] == [
        (DEMO_TRANSACTION_ID, "awaiting")
    ]
    awaiting = await demo.get("/api/v1/leads", params={"awaiting_finance": "true", "page_size": 100}, headers=finance)
    assert str(record.purchase_lead_id) in {item["id"] for item in awaiting.json()["items"]}
    # The closed order is kept on Approved Students.
    approved = await demo.get("/api/v1/leads", params={"finance_approved": "true", "page_size": 100}, headers=finance)
    assert str(old_lead_id) in {item["id"] for item in approved.json()["items"]}


async def test_no_demo_payment_while_one_waits_on_finance(demo, uploads):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    course = page["courses"][0]
    bought = await demo.post(
        f"{MY}/student/purchase",
        headers=student,
        json={"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "full", **AGREE},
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


async def test_a_section_scoped_finance_role_sees_portal_payments(demo, uploads):
    """A live Finance role kept to one Form Collection section hid every portal
    purchase, which has no section. On the Finance page's two tabs it sees and
    approves them; its other boards stay kept to its section."""
    from app.models.role import Role

    finance_user = await User.find_one({"email": FINANCE})
    role = await Role.get(finance_user.role_id)
    role.scoped_section = "foundation"
    await role.save()

    assert await seed_demo_payment() is True
    lead_id = str((await Student.find_one({"email": STUDENT})).purchase_lead_id)
    finance = await login(demo, FINANCE)

    awaiting = await demo.get("/api/v1/leads", params={"awaiting_finance": "true", "page_size": 100}, headers=finance)
    assert awaiting.status_code == 200, awaiting.text
    assert lead_id in {item["id"] for item in awaiting.json()["items"]}
    # The course is on the row, under the plan.
    [row] = [item for item in awaiting.json()["items"] if item["id"] == lead_id]
    assert row["course_interest"]

    # Not on the section's other boards.
    board = await demo.get("/api/v1/leads", params={"page_size": 100}, headers=finance)
    assert lead_id not in {item["id"] for item in board.json()["items"]}

    approved = await demo.post(f"/api/v1/leads/{lead_id}/finance-approve", headers=finance)
    assert approved.status_code == 200, approved.text
    listed = await demo.get("/api/v1/leads", params={"finance_approved": "true", "page_size": 100}, headers=finance)
    assert lead_id in {item["id"] for item in listed.json()["items"]}


async def test_a_new_order_after_a_lost_lead_goes_to_finance(demo, uploads):
    """A student enrolled from a lead keeps it as `lead_id`. When that lead is
    marked Lost they may buy again; the new order's payment must go to the new
    lead and on to Finance - not onto the Lost one, where Finance never looks."""
    from app.tests.test_student_teacher_portals import SCREENSHOT

    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    course = next(c for c in page["courses"] if c["emi"])
    order = {"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "emi", **AGREE}
    assert (await demo.post(f"{MY}/student/purchase", headers=student, json=order)).status_code == 200
    paid = await demo.post(f"{MY}/student/payments", headers=student, data={"mode": "upi"}, files=SCREENSHOT)
    assert paid.status_code == 200, paid.text

    # Enrolled from it, as the enrolment sync does, then marked Lost by staff.
    record = await Student.find_one({"email": STUDENT})
    old = await Lead.get(record.purchase_lead_id)
    record.lead_id = old.id
    await record.save()
    old.status = LeadStatus.LOST
    await old.save()
    old_payments = len(old.installments)

    page = (await demo.get(f"{MY}/student", headers=student)).json()
    assert page["can_buy"] is True
    assert (await demo.post(f"{MY}/student/purchase", headers=student, json=order)).status_code == 200
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    assert page["next_payment"] is not None
    paid = await demo.post(f"{MY}/student/payments", headers=student, data={"mode": "upi"}, files=SCREENSHOT)
    assert paid.status_code == 200, paid.text

    record = await Student.find_one({"email": STUDENT})
    new = await Lead.get(record.purchase_lead_id)
    assert new.id != old.id
    assert new.status == LeadStatus.FINANCIAL_APPROVAL
    assert [e.submitted_by_student for e in new.installments if e.kind == "payment"] == [True]
    # Nothing more on the Lost lead.
    assert len((await Lead.get(old.id)).installments) == old_payments

    finance = await login(demo, FINANCE)
    awaiting = await demo.get("/api/v1/leads", params={"awaiting_finance": "true", "page_size": 100}, headers=finance)
    assert str(new.id) in {item["id"] for item in awaiting.json()["items"]}
