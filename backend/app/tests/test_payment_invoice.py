"""A student's invoice for a payment: downloadable from their link only once
both Finance and an Operation Coordinator have approved that payment."""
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
    assert number in first.headers["content-disposition"]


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
