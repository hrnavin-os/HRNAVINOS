"""Invoice Approvals: the Operation Coordinator's own list of student payments,
and their approval - which, with Finance's, releases the invoice. The HR
Coordinator used to give it."""
import pytest

from app.models.lead import Lead
from app.tests.test_admin_team_roles import _login_as
from app.tests.test_student_payments import PUBLIC, SCREENSHOT, lead_in_class, signed_link, student_of

URL = "/api/v1/invoice-approvals"


@pytest.fixture
def uploads(monkeypatch, tmp_path):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def _list(client, headers, **params) -> dict:
    response = await client.get(URL, headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def test_the_operation_coordinator_approves_and_the_invoice_opens(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000081")
    token = await signed_link(client, auth_headers, lead_id)
    operations = await _login_as(client, "Operation Coordinator", "ops@example.com")

    page = await _list(client, operations)
    assert (page["awaiting_total"], page["approved_total"]) == (1, 0)
    [row] = page["items"]
    assert row["student_code"] == "B31G2SB001"
    assert row["batch"] == "Batch-31"
    assert row["finance_status"] == "approved"
    assert row["invoice_available"] is False
    invoice = f"{PUBLIC}/{token}/payments/{row['index']}/invoice.pdf"
    assert (await client.get(invoice)).status_code == 403

    approve = f"{URL}/{row['student_id']}/{row['index']}/approve"
    done = await client.post(approve, headers=operations)
    assert done.status_code == 200, done.text
    assert (await client.get(invoice)).status_code == 200
    # Once only.
    assert (await client.post(approve, headers=operations)).status_code == 400

    assert (await _list(client, operations))["items"] == []
    [row] = (await _list(client, operations, approved="true"))["items"]
    assert row["invoice_available"] is True
    assert row["coordinator_approved_by_name"] == "Test Operation Coordinator"


async def test_the_hr_coordinator_no_longer_approves(client, auth_headers, uploads):
    lead_id = await lead_in_class(client, auth_headers, phone="9000000082")
    student = await student_of(lead_id)
    [row] = (await _list(client, auth_headers))["items"]
    for role, email in (("HR Coordinator", "hr@example.com"), ("Finance", "fin@example.com")):
        headers = await _login_as(client, role, email)
        assert (await client.get(URL, headers=headers)).status_code == 403
        for path in (
            f"{URL}/{student.id}/{row['index']}/approve",
            f"/api/v1/student-portal/students/{student.id}/payments/{row['index']}/coordinator-approve",
        ):
            assert (await client.post(path, headers=headers)).status_code == 403, (role, path)


async def test_the_list_filters_and_searches(client, auth_headers, uploads):
    one = await lead_in_class(client, auth_headers, phone="9000000083", batch="31", group=1)
    await lead_in_class(client, auth_headers, phone="9000000084", batch="32", group=2)
    token = await signed_link(client, auth_headers, one)
    sent = await client.post(
        f"{PUBLIC}/{token}/payments",
        data={"payment_type": "emi", "mode": "upi", "amount": "2000", "transaction_id": "UTR777"},
        files=SCREENSHOT,
    )
    assert sent.status_code == 200, sent.text

    async def count(**params) -> int:
        page = await _list(client, auth_headers, **params)
        assert page["total"] == len(page["items"]) == page["awaiting_total"]
        return page["total"]

    assert await count() == 3
    assert await count(batch="Batch-31") == 2
    assert await count(foundation_group=2) == 1
    assert await count(finance_status="awaiting") == 1
    assert await count(search="utr777") == 1
    assert await count(search="90000 00084") == 1
    assert await count(search="B32G2") == 1
    assert await count(date_to="2001-01-01") == 0

    # One Finance rejects leaves the list: it can't be approved.
    rejected = await client.post(f"/api/v1/leads/{one}/finance-reject", headers=auth_headers, json={"reason": "Not credited"})
    assert rejected.status_code == 200, rejected.text
    assert await count() == 2


async def test_a_section_scoped_approver_keeps_to_their_section(client, auth_headers, uploads):
    from app.models.role import Role

    lead_id = await lead_in_class(client, auth_headers, phone="9000000085")
    lead = await Lead.get(lead_id)
    lead.section = "b"
    await lead.save()
    [row] = (await _list(client, auth_headers))["items"]
    headers = await _login_as(client, "Operation Coordinator", "ops@example.com")
    role = await Role.find_one({"name": "Operation Coordinator"})
    role.scoped_section = "a"
    await role.save()

    assert (await _list(client, headers))["items"] == []
    refused = await client.post(f"{URL}/{row['student_id']}/{row['index']}/approve", headers=headers)
    assert refused.status_code == 403
