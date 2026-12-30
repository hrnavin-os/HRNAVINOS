"""The Batch filter on the three Statistics tabs, and the Finance page's own
search and filters."""
from datetime import date, datetime

from app.models.enums import LeadStatus
from app.models.induction_entry import InductionEntry
from app.models.lead import Lead, PaymentInstallment
from app.tests.test_admin_team_roles import _login_as


async def _people() -> None:
    entry = InductionEntry(name="From call", phone="9000000201", registration_date=date.today(), batch_number=30)
    await entry.insert()
    await InductionEntry(
        name="Quitter", phone="9000000202", registration_date=date.today(), batch_number=31, call_remark="Quit - X"
    ).insert()
    # The induction batch wins over the one typed on the lead.
    await Lead(
        name="From call", phone="9000000201", induction_entry_id=entry.id, batch_number="31",
        status=LeadStatus.BATCH_CONFIRMATION, course_interest="HR",
    ).insert()
    await Lead(name="Typed", phone="9000000203", batch_number="30", status=LeadStatus.LOST, course_interest="HR").insert()
    await Lead(name="Other", phone="9000000204", batch_number="31", status=LeadStatus.FINANCIAL_APPROVAL).insert()


async def test_every_statistics_tab_filters_by_batch(client, auth_headers):
    await _people()
    headers = await _login_as(client, "Operation Coordinator", "ops@example.com")

    async def get(path, **params):
        response = await client.get(f"/api/v1/{path}", headers=headers, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    assert await get("leads/batch-options") == ["Batch-31", "Batch-30"]
    assert await get("induction-entries/batch-options") == ["Batch-31", "Batch-30"]

    induction = await get("induction-entries/analytics", batch="Batch-31")
    assert induction["total"] == 1
    assert induction["current"]["total"] == 1 and induction["current"]["quit"] == 1
    # A batch no induction entry can have matches nobody, not everybody.
    assert (await get("induction-entries/analytics", batch="Batch 29B"))["total"] == 0

    for dimension in ("course", "batch"):
        foundation = await get("leads/analytics", dimension=dimension, batch="Batch-30")
        assert foundation["total"] == 2
        assert sum(item["lost"] for item in foundation["items"]) == 1
        assert (foundation["current"]["total"], foundation["current"]["lost"]) == (2, 1)
    # With a clicked card as well.
    assert (await get("leads/analytics", batch="Batch-30", outcome="lost"))["total"] == 1

    assert [row["name"] for row in await get("leads/finance", batch="Batch-30")] == ["From call"]
    assert [row["name"] for row in await get("leads/finance", batch="Batch-31")] == ["Other"]


def _payment(**fields) -> PaymentInstallment:
    return PaymentInstallment(label="Payment 1", kind="payment", amount=1000, received_amount=1000, paid=True, **fields)


async def test_the_finance_tabs_filter_on_what_their_columns_show(client, auth_headers):
    await Lead(
        name="Asha", phone="9000000211", student_code="B30G1SB001", status=LeadStatus.BATCH_CONFIRMATION,
        # 20:00 UTC on the 1st is the 2nd at the institute.
        finance_approved_at=datetime(2026, 3, 1, 20, 0), qr_code="Second",
        installments=[
            _payment(qr_code="First", transaction_id="UTR55", finance_approved_at=datetime(2026, 3, 1, 20, 0)),
        ],
    ).insert()
    await Lead(
        name="Bala", phone="9000000212", status=LeadStatus.BATCH_CONFIRMATION,
        installments=[_payment(paid_at=date(2026, 4, 10))],
    ).insert()
    new = Lead(name="Chitra", phone="9000000213", status=LeadStatus.FINANCIAL_APPROVAL)
    new.created_at = datetime(2026, 4, 9, 6, 0)
    await new.insert()
    headers = await _login_as(client, "Finance", "finance@example.com")

    async def names(**params) -> set[str]:
        response = await client.get("/api/v1/leads", headers=headers, params=params)
        assert response.status_code == 200, response.text
        return {row["name"] for row in response.json()["items"]}

    approved, awaiting = {"finance_approved": "true"}, {"awaiting_finance": "true"}
    assert await names(**approved) == {"Asha"}
    assert await names(**awaiting) == {"Bala", "Chitra"}

    # Approved On, in the institute's day.
    assert await names(**approved, finance_from="2026-03-02", finance_to="2026-03-02") == {"Asha"}
    assert await names(**approved, finance_to="2026-03-01") == set()
    # Awaiting: the payment's day for a student in class, else the lead's.
    assert await names(**awaiting, finance_from="2026-04-10", finance_to="2026-04-10") == {"Bala"}
    assert await names(**awaiting, finance_from="2026-04-09", finance_to="2026-04-09") == {"Chitra"}

    # Any account the payments went into, not only the latest.
    assert await names(**approved, qr_code="First") == {"Asha"}
    assert await names(**approved, qr_code="Second") == {"Asha"}
    assert await names(**approved, qr_code="Third") == set()

    assert await names(**approved, search="b30g1") == {"Asha"}
    assert await names(**approved, search="utr55") == {"Asha"}
    assert await names(**awaiting, search="chit") == {"Chitra"}
    assert await names(**awaiting, search="chit", qr_code="First") == set()
