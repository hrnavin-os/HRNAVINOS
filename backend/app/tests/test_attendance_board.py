"""Tests for the induction Attendance board.

The board lists induction entries, so every test here seeds one. Distinct from
the classroom attendance a Tutor marks against a batch.
"""
from app.tests.staff_helpers import password_is_their_own, staff_fields

INDUCTION_URL = "/api/v1/induction-entries"
STUDENTS_URL = "/api/v1/induction-attendance/students"
STATS_URL = "/api/v1/induction-attendance/stats"
DOCUMENT_URL = "/api/v1/induction-attendance/terms-document"

FOUNDATION_URL = "/api/v1/public/foundation-form/submit"

# The default for a seeded student: their induction call is done, which is
# what puts them on the Terms board as well as the other three.
COMPLETED = "Induction Call Completed - Gmeet"


async def set_remark(client, auth_headers, entry_id: str, remark: str | None) -> None:
    if remark is None:
        return
    response = await client.put(f"{INDUCTION_URL}/{entry_id}", headers=auth_headers, json={"call_remark": remark})
    assert response.status_code == 200, response.text


async def add_student(
    client,
    auth_headers,
    *,
    name: str = "Arun",
    phone: str = "9876543210",
    batch: int = 28,
    remark: str | None = COMPLETED,
) -> str:
    response = await client.post(
        INDUCTION_URL,
        headers=auth_headers,
        json={
            "name": name,
            "phone": phone,
            "registration_date": "2026-08-04",
            "sales_person": "Priya",
            "lead_source": "Instagram",
            "batch": batch,
        },
    )
    assert response.status_code in (200, 201), response.text
    entry_id = response.json()["id"]
    await set_remark(client, auth_headers, entry_id, remark)
    return entry_id


async def mark(client, auth_headers, entry_id: str, marker: str, marked):
    return await client.put(
        f"{STUDENTS_URL}/{entry_id}/marks/{marker}", headers=auth_headers, json={"marked": marked}
    )


async def test_all_students_lists_the_induction_roll_unmarked(client, auth_headers):
    await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Divya", phone="9876500000")

    body = (await client.get(STUDENTS_URL, headers=auth_headers)).json()
    assert body["total"] == 2
    # Every marker travels on every row, and nothing has been marked yet.
    for row in body["items"]:
        assert set(row["marks"]) == {"terms", "polls", "success_meet", "foundation_class"}
        assert all(mark["marked"] is False for mark in row["marks"].values())


async def test_each_marker_splits_the_roll_independently(client, auth_headers):
    arun = await add_student(client, auth_headers)
    await add_student(client, auth_headers, name="Divya", phone="9876500000")

    assert (await mark(client, auth_headers, arun, "polls", True)).status_code == 200

    selected = await client.get(
        STUDENTS_URL, headers=auth_headers, params={"marker": "polls", "state": "yes"}
    )
    assert [row["id"] for row in selected.json()["items"]] == [arun]

    pending = await client.get(
        STUDENTS_URL, headers=auth_headers, params={"marker": "polls", "state": "no"}
    )
    assert [row["name"] for row in pending.json()["items"]] == ["Divya"]

    # Marking the poll says nothing about the success meet.
    meet = await client.get(
        STUDENTS_URL, headers=auth_headers, params={"marker": "success_meet", "state": "yes"}
    )
    assert meet.json()["total"] == 0


async def test_a_mark_records_who_made_it_and_clearing_removes_them(client, auth_headers):
    entry_id = await add_student(client, auth_headers)

    marked = await mark(client, auth_headers, entry_id, "success_meet", True)
    assert marked.json()["marks"]["success_meet"]["marked"] is True
    assert marked.json()["marks"]["success_meet"]["source"] == "manual"
    assert marked.json()["marks"]["success_meet"]["by_name"]

    cleared = await mark(client, auth_headers, entry_id, "success_meet", None)
    assert cleared.json()["marks"]["success_meet"]["marked"] is False
    # A cleared marker has no answer, so it has nobody vouching for one.
    assert cleared.json()["marks"]["success_meet"]["source"] == "none"
    assert cleared.json()["marks"]["success_meet"]["by_name"] is None


async def test_foundation_class_is_answered_by_the_foundation_link(client, auth_headers):
    """Nobody ticks the common case: an induction entry that reached a
    Foundation Form submission got there through the foundation class, and the
    link is already made on mobile-number match."""
    entry_id = await add_student(client, auth_headers, phone="9876543210")
    # The pricing endpoint lazily seeds the programs a submission validates
    # program_interest against.
    assert (await client.get("/api/v1/public/foundation-form/pricing")).status_code == 200
    submitted = await client.post(
        FOUNDATION_URL,
        json={
            "name": "Arun Kumar",
            "mobile_number": "9876543210",
            "email": "arun@example.com",
            "program_interest": "only_recruitment",
            "payment_timeline": "immediate",
            "queries": "None",
        },
    )
    assert submitted.status_code in (200, 201), submitted.text

    attended = await client.get(
        STUDENTS_URL, headers=auth_headers, params={"marker": "foundation_class", "state": "yes"}
    )
    assert [row["id"] for row in attended.json()["items"]] == [entry_id]
    assert attended.json()["items"][0]["marks"]["foundation_class"]["source"] == "auto"


async def link_to_foundation(client, auth_headers, *, phone: str, remark: str | None = "onboarded") -> None:
    """Takes a student through the Foundation Form - which links their lead to
    the induction entry on mobile number - and sets the lead's payment remark
    the way the Foundation board does."""
    from app.models.induction_entry import InductionEntry

    assert (await client.get("/api/v1/public/foundation-form/pricing")).status_code == 200
    submitted = await client.post(
        FOUNDATION_URL,
        json={
            "name": "Student",
            "mobile_number": phone,
            "email": f"{phone}@example.com",
            "program_interest": "only_recruitment",
            "payment_timeline": "immediate",
            "queries": "None",
        },
    )
    assert submitted.status_code in (200, 201), submitted.text
    entry = await InductionEntry.find_one({"phone": phone})
    assert entry.foundation_lead_id is not None
    if remark is not None:
        updated = await client.put(
            f"/api/v1/leads/{entry.foundation_lead_id}", headers=auth_headers, json={"payment_call_remarks": remark}
        )
        assert updated.status_code == 200, updated.text


async def test_onboarded_on_foundation_shows_on_the_board(client, auth_headers):
    """Onboarded is the Foundation lead's payment remark, read from there -
    not a mark anybody makes on this board."""
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Divya", phone="9876500000")
    await link_to_foundation(client, auth_headers, phone="9876543210")
    await link_to_foundation(client, auth_headers, phone="9876500000", remark="confirmed_to_pay")

    rows = (await client.get(STUDENTS_URL, headers=auth_headers)).json()["items"]
    assert {row["name"]: row["onboarded"] for row in rows} == {"Arun": True, "Divya": False}

    # A row sent back after a mark carries it too.
    signed = await mark(client, auth_headers, arun, "terms", True)
    assert signed.json()["onboarded"] is True


async def test_onboarded_filter_narrows_the_terms_board_and_its_counts(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Divya", phone="9876500000")
    await add_student(client, auth_headers, name="Chitra", phone="9876511111")
    await link_to_foundation(client, auth_headers, phone="9876543210")
    await link_to_foundation(client, auth_headers, phone="9876500000", remark="confirmed_to_pay")
    await mark(client, auth_headers, arun, "terms", True)

    onboarded = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "terms", "onboarded": True})
    assert [row["name"] for row in onboarded.json()["items"]] == ["Arun"]

    # Not onboarded takes in the students with no Foundation lead at all.
    rest = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "terms", "onboarded": False})
    assert sorted(row["name"] for row in rest.json()["items"]) == ["Chitra", "Divya"]

    stats = (await client.get(STATS_URL, headers=auth_headers, params={"onboarded": True})).json()
    assert stats["markers"]["terms"] == {"total": 1, "yes": 1, "no": 0}


async def test_a_manual_no_overrides_the_automatic_foundation_answer(client, auth_headers):
    entry_id = await add_student(client, auth_headers, phone="9876543210")
    assert (await client.get("/api/v1/public/foundation-form/pricing")).status_code == 200
    await client.post(
        FOUNDATION_URL,
        json={
            "name": "Arun Kumar",
            "mobile_number": "9876543210",
            "email": "arun@example.com",
            "program_interest": "only_recruitment",
            "payment_timeline": "immediate",
            "queries": "None",
        },
    )

    corrected = await mark(client, auth_headers, entry_id, "foundation_class", False)
    assert corrected.json()["marks"]["foundation_class"]["marked"] is False
    assert corrected.json()["marks"]["foundation_class"]["source"] == "manual"

    # And the correction moves them across the tab, not just on their own row.
    pending = await client.get(
        STUDENTS_URL, headers=auth_headers, params={"marker": "foundation_class", "state": "no"}
    )
    assert [row["id"] for row in pending.json()["items"]] == [entry_id]

    # Clearing hands them back to what the Foundation link says.
    restored = await mark(client, auth_headers, entry_id, "foundation_class", None)
    assert restored.json()["marks"]["foundation_class"]["marked"] is True
    assert restored.json()["marks"]["foundation_class"]["source"] == "auto"


async def test_stats_cover_every_marker(client, auth_headers):
    entry_id = await add_student(client, auth_headers)
    await add_student(client, auth_headers, name="Divya", phone="9876500000")
    await mark(client, auth_headers, entry_id, "terms", True)

    stats = (await client.get(STATS_URL, headers=auth_headers)).json()
    assert stats["total"] == 2
    assert set(stats["markers"]) == {"terms", "polls", "success_meet", "foundation_class"}
    assert stats["markers"]["terms"] == {"total": 2, "yes": 1, "no": 1}
    # Every marker's two sides add back up to the roll.
    for split in stats["markers"].values():
        assert split["yes"] + split["no"] == split["total"] == 2


async def test_the_terms_board_lists_only_completed_induction_calls(client, auth_headers):
    """The terms are signed after the induction call, so a student whose call
    hasn't happened - not yet called, only scheduled, quit before it - is not
    on the Terms board. The other markers still cover everyone."""
    await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(
        client, auth_headers, name="Bala", phone="9876511111", remark="Induction Call Completed - Phone Call"
    )
    await add_student(client, auth_headers, name="Chitra", phone="9876522222", remark=None)
    await add_student(
        client, auth_headers, name="Divya", phone="9876500000", remark="Induction Call Scheduled - Today"
    )
    await add_student(client, auth_headers, name="Eswar", phone="9876533333", remark="Didn't Pick Up - Attempt 1")

    for state in ("all", "no"):
        terms = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "terms", "state": state})
        assert sorted(row["name"] for row in terms.json()["items"]) == ["Arun", "Bala"], state

    polls = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "polls"})
    assert polls.json()["total"] == 5


async def test_the_terms_counts_are_out_of_completed_calls_only(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Bala", phone="9876511111")
    await add_student(client, auth_headers, name="Chitra", phone="9876522222", remark=None)
    await mark(client, auth_headers, arun, "terms", True)

    stats = (await client.get(STATS_URL, headers=auth_headers)).json()
    assert stats["total"] == 3
    assert stats["markers"]["terms"] == {"total": 2, "yes": 1, "no": 1}
    assert stats["markers"]["polls"] == {"total": 3, "yes": 0, "no": 3}


async def test_a_signed_student_whose_call_is_no_longer_completed_leaves_the_terms_board(client, auth_headers):
    """The board follows the remark: a signature is kept on the record, but the
    row and its count go with the remark that put them there."""
    arun = await add_student(client, auth_headers)
    await mark(client, auth_headers, arun, "terms", True)

    # A quit remark needs a reason, so set_remark can't set it.
    quit = await client.put(
        f"{INDUCTION_URL}/{arun}",
        headers=auth_headers,
        json={"call_remark": "Quit - After Foundation Session", "quit_reason": "Moved city"},
    )
    assert quit.status_code == 200, quit.text

    signed = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "terms", "state": "yes"})
    assert signed.json()["total"] == 0
    stats = (await client.get(STATS_URL, headers=auth_headers)).json()
    assert stats["markers"]["terms"] == {"total": 0, "yes": 0, "no": 0}


async def test_a_typed_completed_remark_counts_whatever_its_case(client, auth_headers):
    await add_student(client, auth_headers, remark="induction call completed - WhatsApp")

    terms = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "terms"})
    assert terms.json()["total"] == 1


async def test_the_induction_update_form_and_the_terms_tab_write_the_same_field(client, auth_headers):
    """Page four of the update form has always carried the terms tick. The
    board reads that field rather than one of its own, so a signature recorded
    on either surface is visible on both."""
    entry_id = await add_student(client, auth_headers)

    await client.put(
        f"{INDUCTION_URL}/{entry_id}/details",
        headers=auth_headers,
        json={"other_details": {"terms_form_signed": True}},
    )

    signed = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "terms", "state": "yes"})
    assert [row["id"] for row in signed.json()["items"]] == [entry_id]
    # And the tick made over there is attributed here too.
    assert signed.json()["items"][0]["marks"]["terms"]["by_name"]


async def test_search_narrows_the_board(client, auth_headers):
    await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Divya", phone="9876500000")

    found = await client.get(STUDENTS_URL, headers=auth_headers, params={"search": "Divya"})
    assert [row["name"] for row in found.json()["items"]] == ["Divya"]


async def test_search_and_a_marker_filter_apply_together(client, auth_headers):
    """The foundation marker's query is an `$or`, and so is search - one would
    silently replace the other if they weren't kept apart."""
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Divya", phone="9876500000")
    await mark(client, auth_headers, arun, "foundation_class", True)

    found = await client.get(
        STUDENTS_URL,
        headers=auth_headers,
        params={"marker": "foundation_class", "state": "yes", "search": "Divya"},
    )
    # Divya has not attended, so narrowing the attended tab to her finds
    # nobody - rather than search widening the tab back to the whole roll.
    assert found.json()["total"] == 0


async def test_unknown_marker_is_rejected(client, auth_headers):
    response = await client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "nonsense"})
    assert response.status_code == 422


async def test_document_is_created_empty_and_then_edited(client, auth_headers):
    first = await client.get(DOCUMENT_URL, headers=auth_headers)
    assert first.status_code == 200
    assert first.json()["body"] == ""

    saved = await client.put(
        DOCUMENT_URL,
        headers=auth_headers,
        json={"title": "HRNAVINOS Terms", "body": "1. Attend every session.\n2. Pay on time."},
    )
    assert saved.status_code == 200
    assert saved.json()["title"] == "HRNAVINOS Terms"
    assert saved.json()["updated_by_name"]

    # Singleton: a second read returns the edit rather than a fresh blank one.
    again = await client.get(DOCUMENT_URL, headers=auth_headers)
    assert again.json()["body"].startswith("1. Attend every session.")


async def set_section(name: str, section: str) -> None:
    """Sections are assigned by the round-robin over Section Admin users, and
    the test database has none - so the value is written directly here rather
    than through an endpoint that cannot set it."""
    from app.models.induction_entry import InductionEntry

    entry = await InductionEntry.find_one({"name": name})
    entry.section = section
    await entry.save()


async def test_section_filter_narrows_the_roll_and_its_counts(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Divya", phone="9876500000")
    await set_section("Arun", "a")
    await set_section("Divya", "b")
    await mark(client, auth_headers, arun, "terms", True)

    listed = await client.get(STUDENTS_URL, headers=auth_headers, params={"section": "a"})
    assert [row["name"] for row in listed.json()["items"]] == ["Arun"]

    # The counts follow the filter, or the tabs would describe a population
    # the rows underneath them don't.
    stats = (await client.get(STATS_URL, headers=auth_headers, params={"section": "a"})).json()
    assert stats["total"] == 1
    assert stats["markers"]["terms"] == {"total": 1, "yes": 1, "no": 0}


async def test_batch_filter_matches_the_typed_batch_number(client, auth_headers):
    """Batch is the number typed on the form, not the registration month: two
    students registered the same day can sit in different batches."""
    await add_student(client, auth_headers, name="Arun", phone="9876543210", batch=28)
    await add_student(client, auth_headers, name="Divya", phone="9876500000", batch=29)

    august = await client.get(STUDENTS_URL, headers=auth_headers, params={"batch": "Batch-28"})
    assert [row["name"] for row in august.json()["items"]] == ["Arun"]
    assert august.json()["items"][0]["batch"] == "Batch-28"

    later = await client.get(STUDENTS_URL, headers=auth_headers, params={"batch": "Batch-29"})
    assert [row["name"] for row in later.json()["items"]] == ["Divya"]


async def test_filters_combine_with_a_marker_and_with_each_other(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Bala", phone="9876511111")
    await set_section("Arun", "a")
    await set_section("Bala", "a")
    await mark(client, auth_headers, arun, "polls", True)

    pending = await client.get(
        STUDENTS_URL,
        headers=auth_headers,
        params={"marker": "polls", "state": "no", "section": "a", "batch": "Batch-28"},
    )
    assert [row["name"] for row in pending.json()["items"]] == ["Bala"]


async def test_filter_options_offer_only_what_is_on_the_roll(client, auth_headers):
    await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await set_section("Arun", "a")

    options = (await client.get("/api/v1/induction-attendance/filter-options", headers=auth_headers)).json()
    assert options["sections"] == ["a"]
    assert options["batches"] == ["Batch-28"]


async def test_an_unparseable_batch_narrows_nothing(client, auth_headers):
    await add_student(client, auth_headers, name="Arun", phone="9876543210")

    response = await client.get(STUDENTS_URL, headers=auth_headers, params={"batch": "nonsense"})
    # A junk query param returns the roll rather than a 500.
    assert response.status_code == 200
    assert response.json()["total"] == 1


async def add_student_on(
    client,
    auth_headers,
    *,
    name: str,
    phone: str,
    registration_date: str,
    group: str | None = None,
    batch: int = 28,
    remark: str | None = COMPLETED,
) -> str:
    response = await client.post(
        INDUCTION_URL,
        headers=auth_headers,
        json={
            "name": name,
            "phone": phone,
            "registration_date": registration_date,
            "sales_person": "Priya",
            "lead_source": "Instagram",
            "batch": batch,
            **({"group": group} if group else {}),
        },
    )
    assert response.status_code in (200, 201), response.text
    entry_id = response.json()["id"]
    await set_remark(client, auth_headers, entry_id, remark)
    return entry_id


async def test_the_roll_shows_the_group_the_form_put_them_in(client, auth_headers):
    """The group comes off the Induction Call Form's Group dropdown and is not
    tied to the batch: three students registered in the same month sit in
    whichever of the three classes they were put in."""
    await add_student_on(
        client, auth_headers, name="Arun", phone="9876543210", registration_date="2026-08-04", group="Group 1"
    )
    await add_student_on(
        client, auth_headers, name="Divya", phone="9876500000", registration_date="2026-08-15", group="Group 1"
    )
    await add_student_on(
        client, auth_headers, name="Bala", phone="9876511111", registration_date="2026-08-16", group="Group 3"
    )

    rows = (await client.get(STUDENTS_URL, headers=auth_headers)).json()["items"]
    groups = {row["name"]: row["foundation_group"] for row in rows}
    assert groups == {"Arun": 1, "Divya": 1, "Bala": 3}
    assert {row["batch"] for row in rows} == {"Batch-28"}


async def test_a_student_with_no_group_yet_shows_none(client, auth_headers):
    """The Group field is optional on the form - often the class isn't decided
    when the student is keyed in - and an unanswered one stays unanswered
    rather than defaulting into the first class."""
    await add_student_on(client, auth_headers, name="Arun", phone="9876543210", registration_date="2026-08-04")

    rows = (await client.get(STUDENTS_URL, headers=auth_headers)).json()["items"]
    assert rows[0]["foundation_group"] is None


async def test_group_filter_cuts_across_batches(client, auth_headers):
    """The group is a class, not a half of a month, so it is free to hold
    students from more than one batch - and is narrowed by combining it with
    the batch filter rather than by being contained in one."""
    await add_student_on(
        client, auth_headers, name="Arun", phone="9876543210", registration_date="2026-08-04", group="Group 1"
    )
    await add_student_on(
        client, auth_headers, name="Bala", phone="9876511111", registration_date="2026-08-20", group="Group 2"
    )
    await add_student_on(
        client, auth_headers, name="Divya", phone="9876500000", registration_date="2026-09-22", group="Group 2",
        batch=29,
    )

    second = await client.get(STUDENTS_URL, headers=auth_headers, params={"group": 2})
    assert sorted(row["name"] for row in second.json()["items"]) == ["Bala", "Divya"]

    within = await client.get(STUDENTS_URL, headers=auth_headers, params={"group": 2, "batch": "Batch-28"})
    assert [row["name"] for row in within.json()["items"]] == ["Bala"]

    first = await client.get(STUDENTS_URL, headers=auth_headers, params={"group": 1})
    assert [row["name"] for row in first.json()["items"]] == ["Arun"]


async def test_group_filter_also_narrows_the_marker_counts(client, auth_headers):
    """The stat cards have to describe the rows under them - a group filter
    that moved the table but not the counts would have the two disagreeing."""
    arun = await add_student_on(
        client, auth_headers, name="Arun", phone="9876543210", registration_date="2026-08-04", group="Group 1"
    )
    await add_student_on(
        client, auth_headers, name="Bala", phone="9876511111", registration_date="2026-08-20", group="Group 2"
    )
    await mark(client, auth_headers, arun, "polls", True)

    stats = (await client.get(STATS_URL, headers=auth_headers, params={"group": 1})).json()
    assert stats["total"] == 1
    assert stats["markers"]["polls"] == {"total": 1, "yes": 1, "no": 0}

    other = (await client.get(STATS_URL, headers=auth_headers, params={"group": 2})).json()
    assert other["markers"]["polls"] == {"total": 1, "yes": 0, "no": 1}


async def test_group_filter_combines_with_a_marker_split(client, auth_headers):
    arun = await add_student_on(
        client, auth_headers, name="Arun", phone="9876543210", registration_date="2026-08-04", group="Group 1"
    )
    await add_student_on(
        client, auth_headers, name="Chitra", phone="9876522222", registration_date="2026-08-06", group="Group 1"
    )
    await add_student_on(
        client, auth_headers, name="Bala", phone="9876511111", registration_date="2026-08-20", group="Group 2"
    )
    await mark(client, auth_headers, arun, "polls", True)

    pending = await client.get(
        STUDENTS_URL, headers=auth_headers, params={"marker": "polls", "state": "no", "group": 1}
    )
    assert [row["name"] for row in pending.json()["items"]] == ["Chitra"]


async def test_the_roll_still_loads_once_somebody_has_been_moved(client, auth_headers):
    """A move is a nested model on the entry, and the response declares its own
    schema for it - Pydantic v2 will not coerce one model class into the other,
    so handing it the stored objects fails validation and takes the whole board
    down with a 500.

    Invisible until a move exists: an empty history validates against anything,
    so every other test on this board passes either way. Hence a test that
    actually moves somebody.
    """
    entry_id = await add_student_on(
        client, auth_headers, name="Arun", phone="9876543210", registration_date="2026-08-04", group="Group 1"
    )
    moved = await client.put(
        f"/api/v1/induction-entries/{entry_id}", headers=auth_headers, json={"foundation_group": 2}
    )
    assert moved.status_code == 200, moved.text

    response = await client.get(STUDENTS_URL, headers=auth_headers)
    assert response.status_code == 200, response.text
    row = response.json()["items"][0]
    assert row["foundation_group"] == 2
    assert [(m["from_group"], m["to_group"]) for m in row["foundation_group_history"]] == [(1, 2)]


# ---------------------------------------------------------------------------
# Section Admins: the Polls menu
# ---------------------------------------------------------------------------


async def section_admin_headers(client, auth_headers, section: str = "a") -> dict:
    """Logs in as a user of the seeded Section Admin role for `section`."""
    roles = (await client.get("/api/v1/roles", headers=auth_headers, params={"page_size": 100})).json()["items"]
    role = next(r for r in roles if r["name"] == f"{section.upper()}-Section Admin")
    created = await client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "email": f"polls-{section}@hrnavinos.com",
            "password": "PollsPass123",
            "first_name": "Section",
            "last_name": "Admin",
            "role_id": role["id"],
            **(await staff_fields(client, auth_headers)),
        },
    )
    assert created.status_code == 201, created.text
    await password_is_their_own(f"polls-{section}@hrnavinos.com")
    login = await client.post(
        "/api/v1/auth/login", json={"email": f"polls-{section}@hrnavinos.com", "password": "PollsPass123"}
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_a_section_admin_sees_polls_for_their_own_section_only(client, auth_headers):
    await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Bala", phone="9876511111")
    await set_section("Arun", "a")
    await set_section("Bala", "b")
    headers = await section_admin_headers(client, auth_headers, "a")

    rows = await client.get(STUDENTS_URL, headers=headers, params={"marker": "polls", "section": "b"})
    assert rows.status_code == 200, rows.text
    # Asking for another section is overridden by their own.
    assert [row["name"] for row in rows.json()["items"]] == ["Arun"]


async def test_a_section_admin_can_mark_polls_in_their_section(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await set_section("Arun", "a")
    headers = await section_admin_headers(client, auth_headers, "a")

    response = await mark(client, headers, arun, "polls", True)
    assert response.status_code == 200, response.text
    assert response.json()["marks"]["polls"]["marked"] is True


async def test_a_section_admin_cannot_mark_another_section_or_another_marker(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    bala = await add_student(client, auth_headers, name="Bala", phone="9876511111")
    await set_section("Arun", "a")
    await set_section("Bala", "b")
    headers = await section_admin_headers(client, auth_headers, "a")

    assert (await mark(client, headers, bala, "polls", True)).status_code == 404
    assert (await mark(client, headers, arun, "terms", True)).status_code == 403


# ---------------------------------------------------------------------------
# Polls: following up the students who didn't select
# ---------------------------------------------------------------------------


async def follow_up(client, headers, entry_id: str, remark: str):
    return await client.post(
        f"{STUDENTS_URL}/{entry_id}/poll-follow-ups", headers=headers, json={"remark": remark}
    )


async def test_a_section_admin_records_why_a_student_did_not_select_the_poll(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await set_section("Arun", "a")
    headers = await section_admin_headers(client, auth_headers, "a")

    first = await follow_up(client, headers, arun, "Did not see the poll in the group")
    assert first.status_code == 200, first.text
    second = await follow_up(client, headers, arun, "  Will select it tonight  ")
    assert second.status_code == 200, second.text

    # Kept as a history, newest first, each with who wrote it.
    remarks = second.json()["poll_follow_ups"]
    assert [item["remark"] for item in remarks] == ["Will select it tonight", "Did not see the poll in the group"]
    assert remarks[0]["by_name"] == "Section Admin"


async def test_follow_up_counts_and_filter_split_the_not_selected_side(client, auth_headers):
    arun = await add_student(client, auth_headers, name="Arun", phone="9876543210")
    await add_student(client, auth_headers, name="Bala", phone="9876511111")
    chitra = await add_student(client, auth_headers, name="Chitra", phone="9876522222")
    await mark(client, auth_headers, chitra, "polls", True)
    await follow_up(client, auth_headers, arun, "Busy this week")

    stats = (await client.get(STATS_URL, headers=auth_headers)).json()
    polls = stats["markers"]["polls"]
    assert (polls["yes"], polls["no"], stats["polls_followed_up"]) == (1, 2, 1)

    def names(params):
        return client.get(STUDENTS_URL, headers=auth_headers, params={"marker": "polls", "state": "no", **params})

    pending = (await names({"follow_up": "pending"})).json()["items"]
    done = (await names({"follow_up": "done"})).json()["items"]
    assert [row["name"] for row in pending] == ["Bala"]
    assert [row["name"] for row in done] == ["Arun"]


async def test_a_selected_student_has_nothing_to_follow_up(client, auth_headers):
    arun = await add_student(client, auth_headers)
    await mark(client, auth_headers, arun, "polls", True)
    assert (await follow_up(client, auth_headers, arun, "Why though")).status_code == 400


async def test_a_blank_follow_up_is_refused(client, auth_headers):
    arun = await add_student(client, auth_headers)
    assert (await follow_up(client, auth_headers, arun, "   ")).status_code == 400


async def test_a_section_admin_cannot_follow_up_another_sections_student(client, auth_headers):
    bala = await add_student(client, auth_headers, name="Bala", phone="9876511111")
    await set_section("Bala", "b")
    headers = await section_admin_headers(client, auth_headers, "a")
    assert (await follow_up(client, headers, bala, "Not reachable")).status_code == 404
