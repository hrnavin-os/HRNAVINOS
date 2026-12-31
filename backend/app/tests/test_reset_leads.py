"""Tests for the "reset leads" action in Settings - Super Admin's, and the
Admin Head's on the Admin portal's own Settings page.

The destructive endpoint in the app, so what it does NOT do matters as much as
what it does.
"""
from app.tests.staff_helpers import password_is_their_own, role_id, staff_fields

INDUCTION_URL = "/api/v1/public/induction-form/submit"
FOUNDATION_URL = "/api/v1/public/foundation-form/submit"
RESET_URL = "/api/v1/settings/reset-leads"
CONFIRM = {"confirm": "DELETE ALL LEADS"}


def foundation_payload(**overrides) -> dict:
    return {
        "name": "Arun Kumar",
        "mobile_number": "9876543210",
        "email": "arun@example.com",
        "program_interest": "only_recruitment",
        "payment_timeline": "immediate",
        "queries": "None",
        **overrides,
    }


def induction_payload(**overrides) -> dict:
    return {
        "name": "Arun",
        "phone": "9876543210",
        "registration_date": "2026-08-04",
        **overrides,
    }


async def seed_programs(client) -> None:
    assert (await client.get("/api/v1/public/foundation-form/pricing")).status_code == 200


async def test_reset_clears_every_lead(client, auth_headers):
    await seed_programs(client)
    await client.post(FOUNDATION_URL, json=foundation_payload())
    await client.post(FOUNDATION_URL, json=foundation_payload(name="Two", mobile_number="9123456789"))

    response = await client.post(RESET_URL, json=CONFIRM, headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["leads_deleted"] == 2

    assert (await client.get("/api/v1/leads", headers=auth_headers)).json()["total"] == 0


async def test_reset_clears_the_induction_board_too(client, auth_headers):
    """Both pending entries and ones already moved to Foundation go."""
    await seed_programs(client)
    await client.post(INDUCTION_URL, json=induction_payload())
    await client.post(FOUNDATION_URL, json=foundation_payload())
    await client.post(INDUCTION_URL, json=induction_payload(name="Pending", phone="9123456789"))

    body = (await client.post(RESET_URL, json=CONFIRM, headers=auth_headers)).json()
    assert body["induction_entries_deleted"] == 2
    assert body["leads_deleted"] == 1

    for status in ("pending_induction", "moved_to_foundation"):
        after = await client.get(f"/api/v1/induction-entries?status={status}", headers=auth_headers)
        assert after.json()["total"] == 0, status


async def test_the_same_number_can_submit_induction_again_after_a_reset(client, auth_headers):
    await seed_programs(client)
    await client.post(INDUCTION_URL, json=induction_payload())
    await client.post(RESET_URL, json=CONFIRM, headers=auth_headers)

    assert (await client.post(INDUCTION_URL, json=induction_payload())).status_code in (200, 201)

    pending = await client.get("/api/v1/induction-entries?status=pending_induction", headers=auth_headers)
    assert pending.json()["total"] == 1


async def test_the_same_number_can_submit_again_after_a_reset(client, auth_headers):
    """Otherwise it is not a reset: the duplicate check would merge the new
    submission into the soft-deleted lead and nothing would appear."""
    await seed_programs(client)
    await client.post(FOUNDATION_URL, json=foundation_payload())
    await client.post(RESET_URL, json=CONFIRM, headers=auth_headers)

    assert (await client.post(FOUNDATION_URL, json=foundation_payload())).status_code == 201

    leads = (await client.get("/api/v1/leads", headers=auth_headers)).json()
    assert leads["total"] == 1


async def test_reset_refuses_without_the_exact_phrase(client, auth_headers):
    await seed_programs(client)
    await client.post(FOUNDATION_URL, json=foundation_payload())

    for bad in ({"confirm": ""}, {"confirm": "delete all leads"}, {"confirm": "DELETE"}):
        response = await client.post(RESET_URL, json=bad, headers=auth_headers)
        assert response.status_code == 400, bad

    # Nothing was touched by any of the refused attempts.
    assert (await client.get("/api/v1/leads", headers=auth_headers)).json()["total"] == 1


async def login_as(client, auth_headers, role_name: str, email: str) -> dict:
    """Headers for a fresh user holding `role_name`."""
    created = await client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": email,
            "password": "AnotherPass123!",
            "first_name": "Not",
            "last_name": "Super",
            "role_id": await role_id(client, auth_headers, role_name),
            **(await staff_fields(client, auth_headers)),
        },
    )
    assert created.status_code == 201, created.text

    await password_is_their_own(email)
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": "AnotherPass123!"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_reset_requires_super_admin_or_admin_head(client, seeded, auth_headers):
    """Gated on the role rather than a permission code, so it cannot be handed
    out by ticking a box on some other role - not even one that can already
    edit every lead."""
    for role_name, email in (("Sales Head", "sales.head@hrnavinos.com"), ("B-Section Admin", "sec.b@hrnavinos.com")):
        other = await login_as(client, auth_headers, role_name, email)
        assert (await client.post(RESET_URL, json=CONFIRM, headers=other)).status_code == 403, role_name


async def test_admin_head_can_reset_from_the_admin_settings(client, seeded, auth_headers):
    """The Admin portal's Settings page carries the same Danger zone."""
    await seed_programs(client)
    await client.post(FOUNDATION_URL, json=foundation_payload())
    admin_head = await login_as(client, auth_headers, "Admin Head", "admin.head@hrnavinos.com")

    response = await client.post(RESET_URL, json=CONFIRM, headers=admin_head)

    assert response.status_code == 200, response.text
    assert response.json()["leads_deleted"] == 1


async def test_a_role_still_named_admin_can_reset_too(client, seeded, auth_headers):
    """The reported bug: the Admin portal's user sat on a role carrying the old
    name "Admin", so the Danger zone never showed for them."""
    from app.models.role import Role

    await Role(name="Admin").insert()
    admin = await login_as(client, auth_headers, "Admin", "portal.admin@hrnavinos.com")

    assert (await client.get("/api/v1/auth/me", headers=admin)).json()["can_reset_leads"] is True
    assert (await client.post(RESET_URL, json=CONFIRM, headers=admin)).status_code == 200


async def test_the_page_is_told_who_can_reset(client, seeded, auth_headers):
    """/auth/me carries the endpoint's own answer, so the page shows the Danger
    zone exactly to the roles the endpoint lets through."""
    assert (await client.get("/api/v1/auth/me", headers=auth_headers)).json()["can_reset_leads"] is True
    sales = await login_as(client, auth_headers, "Sales Head", "sales.head@hrnavinos.com")
    assert (await client.get("/api/v1/auth/me", headers=sales)).json()["can_reset_leads"] is False


# --------------------------------------------------------------------------
# Scoped resets: one board at a time.
#
# The whole point of the scopes is what they leave alone, so every test here
# asserts the other board is still standing.
# --------------------------------------------------------------------------
INDUCTION_ONLY = {"confirm": "DELETE INDUCTION LEADS", "scope": "induction"}
FOUNDATION_ONLY = {"confirm": "DELETE FOUNDATION LEADS", "scope": "foundation"}


async def test_induction_scope_leaves_the_foundation_board_alone(client, auth_headers):
    await seed_programs(client)
    await client.post(INDUCTION_URL, json=induction_payload(name="Pending", phone="9123456789"))
    await client.post(FOUNDATION_URL, json=foundation_payload())

    body = (await client.post(RESET_URL, json=INDUCTION_ONLY, headers=auth_headers)).json()
    assert body["leads_deleted"] == 0
    assert body["induction_entries_deleted"] == 1

    assert (await client.get("/api/v1/leads", headers=auth_headers)).json()["total"] == 1
    pending = await client.get("/api/v1/induction-entries?status=pending_induction", headers=auth_headers)
    assert pending.json()["total"] == 0


async def test_foundation_scope_leaves_the_induction_board_alone(client, auth_headers):
    await seed_programs(client)
    await client.post(INDUCTION_URL, json=induction_payload(name="Pending", phone="9123456789"))
    await client.post(FOUNDATION_URL, json=foundation_payload())

    body = (await client.post(RESET_URL, json=FOUNDATION_ONLY, headers=auth_headers)).json()
    assert body["leads_deleted"] == 1
    assert body["induction_entries_deleted"] == 0

    assert (await client.get("/api/v1/leads", headers=auth_headers)).json()["total"] == 0
    pending = await client.get("/api/v1/induction-entries?status=pending_induction", headers=auth_headers)
    assert pending.json()["total"] == 1


async def test_foundation_scope_hands_converted_entries_back_to_induction(client, auth_headers):
    """The entry's status is derived from foundation_lead_id, so an entry whose
    lead was just deleted would otherwise read as "moved to Foundation" while
    the lead it moved to is gone - and sit on neither board."""
    await seed_programs(client)
    await client.post(INDUCTION_URL, json=induction_payload())
    await client.post(FOUNDATION_URL, json=foundation_payload())

    moved = await client.get("/api/v1/induction-entries?status=moved_to_foundation", headers=auth_headers)
    assert moved.json()["total"] == 1

    body = (await client.post(RESET_URL, json=FOUNDATION_ONLY, headers=auth_headers)).json()
    assert body["induction_links_cleared"] == 1

    moved = await client.get("/api/v1/induction-entries?status=moved_to_foundation", headers=auth_headers)
    assert moved.json()["total"] == 0
    pending = await client.get("/api/v1/induction-entries?status=pending_induction", headers=auth_headers)
    assert pending.json()["total"] == 1


async def test_a_scope_refuses_another_scopes_phrase(client, auth_headers):
    """The guard against clicking the wrong one of three buttons and then
    typing the words the dialog asked for."""
    await seed_programs(client)
    await client.post(INDUCTION_URL, json=induction_payload())
    await client.post(FOUNDATION_URL, json=foundation_payload())

    crossed = (
        {"confirm": "DELETE ALL LEADS", "scope": "induction"},
        {"confirm": "DELETE ALL LEADS", "scope": "foundation"},
        {"confirm": "DELETE INDUCTION LEADS", "scope": "foundation"},
        {"confirm": "DELETE FOUNDATION LEADS", "scope": "all"},
    )
    for bad in crossed:
        assert (await client.post(RESET_URL, json=bad, headers=auth_headers)).status_code == 400, bad

    assert (await client.get("/api/v1/leads", headers=auth_headers)).json()["total"] == 1
    moved = await client.get("/api/v1/induction-entries?status=moved_to_foundation", headers=auth_headers)
    assert moved.json()["total"] == 1


async def test_a_reset_with_no_scope_still_clears_both(client, auth_headers):
    """The scope is defaulted, so a client that predates the split means what
    it always meant."""
    await seed_programs(client)
    await client.post(INDUCTION_URL, json=induction_payload())
    await client.post(FOUNDATION_URL, json=foundation_payload())

    body = (await client.post(RESET_URL, json=CONFIRM, headers=auth_headers)).json()
    assert body["leads_deleted"] == 1
    assert body["induction_entries_deleted"] == 1
