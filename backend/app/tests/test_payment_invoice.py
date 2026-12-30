"""A student's invoice for a payment: downloadable from their link only once
both Finance and an Operation Coordinator have approved that payment."""
import re

import pytest

from app.tests.test_student_payments import PUBLIC, SCREENSHOT, lead_in_class, signed_link, student_of


@pytest.fixture
def uploads(monkeypatch, tmp_path):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def _latest(client, token):
    return (await client.get(f"{PUBLIC}/{token}")).json()["payments"]["entries"][-1]


async def test_invoice_needs_finance_and_coordinator_approval(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000071")
    token = await signed_link(client, auth_headers, lead_id)
    student = await student_of(lead_id)
    await client.post(
        f"{PUBLIC}/{token}/payments", data={"payment_type": "emi", "mode": "upi", "amount": "2000"}, files=SCREENSHOT
    )
    entry = await _latest(client, token)
    invoice_url = f"{PUBLIC}/{token}/payments/{entry['index']}/invoice.pdf"
    assert entry["invoice_available"] is False
    assert (await client.get(invoice_url)).status_code == 403

    # Finance alone is not enough.
    approved = await client.post(f"/api/v1/leads/{lead_id}/finance-approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    assert (await _latest(client, token))["invoice_available"] is False
    assert (await client.get(invoice_url)).status_code == 403

    # The coordinator's approval completes it.
    coordinated = await client.post(
        f"/api/v1/student-portal/students/{student.id}/payments/{entry['index']}/coordinator-approve",
        headers=auth_headers,
    )
    assert coordinated.status_code == 200, coordinated.text
    entry = await _latest(client, token)
    assert entry["coordinator_approved_at"] is not None
    assert entry["invoice_available"] is True

    first = await client.get(invoice_url)
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == "application/pdf"
    assert first.content.startswith(b"%PDF")

    # The number is given once and kept.
    number = (await _latest(client, token))["invoice_number"]
    assert number
    await client.get(invoice_url)
    assert (await _latest(client, token))["invoice_number"] == number
    # "<prefix>/<year>/<batch><nnn>", with the slashes made dashes in the filename.
    assert re.fullmatch(r"[^/]+/\d{4}/[A-Z0-9]+\d{3}", number), number
    assert number.replace("/", "-") in first.headers["content-disposition"]


async def test_coordinator_cannot_approve_twice_or_a_missing_payment(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000072")
    await signed_link(client, auth_headers, lead_id)
    student = await student_of(lead_id)
    base = f"/api/v1/student-portal/students/{student.id}/payments"

    assert (await client.post(f"{base}/99/coordinator-approve", headers=auth_headers)).status_code == 404
    index = (await client.get(f"/api/v1/student-portal/students/{student.id}", headers=auth_headers)).json()[
        "payments"
    ]["entries"][0]["index"]
    assert (await client.post(f"{base}/{index}/coordinator-approve", headers=auth_headers)).status_code == 200
    assert (await client.post(f"{base}/{index}/coordinator-approve", headers=auth_headers)).status_code == 400


def test_payment_lines_follow_the_plan():
    from app.services.student_payment_service import payment_description

    assert payment_description("single_shot", 1) == "HR Master Class Fees"
    assert payment_description("two_shot", 1) == "HR Master Class Fees I Month"
    assert payment_description("two_shot", 2) == "HR Master Class Fees II Month"
    assert payment_description("emi_6_weeks", 1) == "HR Master Class Fees 1st Week"
    assert payment_description("emi_6_weeks", 3) == "HR Master Class Fees 3rd Week"
    assert payment_description("emi_6_weeks", 6) == "HR Master Class Fees 6th Week"
    # Past the plan's count, or with no plan, they are simply numbered.
    assert payment_description("single_shot", 2) == "HR Master Class Fees - Payment 2"
    assert payment_description(None, 1) == "HR Master Class Fees - Payment 1"


def test_prices_and_rupees_as_the_invoice_writes_them():
    from decimal import Decimal

    from app.services.payment_invoice_pdf import rupees
    from app.services.student_payment_service import _amount_in

    assert _amount_in("₹15,000") == Decimal(15000)
    assert _amount_in("NIL") == 0
    assert _amount_in(None) == 0
    assert rupees(Decimal(2500)) == "₹ 2,500"
    assert rupees(Decimal("125000.50")) == "₹ 1,25,000.50"
    assert rupees(Decimal(0)) == "₹ 0"
