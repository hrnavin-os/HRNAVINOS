"""The Certification Course and Value-Added Program a student picks on their
first visit to the Student portal, on a plan that comes with one of each."""
import pytest

from app.models.student import Student
from app.tests.test_student_teacher_portals import AGREE, MY, STUDENT, demo, login  # noqa: F401

CATEGORY_OF = {
    "only_recruitment": "only_recruitment",
    "recruitment_internship": "internship_or_generalist",
    "recruitment_generalist": "internship_or_generalist",
    "recruitment_generalist_internship": "generalist_internship",
}
PICK = {"certification": "ai_in_recruitment", "value_added": "experienced_career_support"}


async def buy(client, headers: dict, program: str) -> dict:
    order = {"course_code": CATEGORY_OF[program], "program_value": program, "option": "full", **AGREE}
    response = await client.post(f"{MY}/student/purchase", headers=headers, json=order)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("program", ["only_recruitment", "recruitment_generalist_internship"])
async def test_plans_without_a_choice_go_straight_in(demo, program):
    student = await login(demo, STUDENT)
    assert (await demo.get(f"{MY}/student", headers=student)).json()["program_choice"] is None

    page = await buy(demo, student, program)
    assert page["program_choice"] is None
    refused = await demo.post(f"{MY}/student/program-choices", headers=student, json=PICK)
    assert refused.status_code == 400


@pytest.mark.parametrize("program", ["recruitment_internship", "recruitment_generalist"])
async def test_a_plan_with_a_choice_asks_once(demo, auth_headers, program):
    student = await login(demo, STUDENT)
    page = await buy(demo, student, program)
    choice = page["program_choice"]
    assert choice["pending"] is True
    assert choice["chosen"] is None
    assert [o["code"] for o in choice["options"]] == ["certification", "value_added"]
    assert [c["title"] for c in choice["options"][0]["includes"]] == ["AI in Recruitment", "Strategic HR Analytics"]
    assert [c["title"] for c in choice["options"][1]["includes"]] == [
        "Specialized Communication Program",
        "Experienced Professional Career Support",
    ]

    # One course from each list, and only the courses offered.
    assert [c["code"] for c in choice["options"][0]["includes"]] == ["ai_in_recruitment", "strategic_hr_analytics"]
    for bad in (
        {"certification": "ai_in_recruitment"},
        {"certification": "specialized_communication", "value_added": "experienced_career_support"},
        {"certification": "ai_in_recruitment", "value_added": "strategic_hr_analytics"},
        {"track": "certification"},
        {},
    ):
        assert (await demo.post(f"{MY}/student/program-choices", headers=student, json=bad)).status_code in (400, 422)

    chosen = await demo.post(f"{MY}/student/program-choices", headers=student, json=PICK)
    assert chosen.status_code == 200, chosen.text
    choice = chosen.json()["program_choice"]
    assert choice["pending"] is False
    assert choice["chosen"]["certification_title"] == "AI in Recruitment"
    assert choice["chosen"]["value_added_title"] == "Experienced Professional Career Support"
    assert choice["chosen"]["track"] is None

    # Locked: the student cannot change it.
    again = await demo.post(
        f"{MY}/student/program-choices",
        headers=student,
        json={"certification": "strategic_hr_analytics", "value_added": "specialized_communication"},
    )
    assert again.status_code == 409
    record = await Student.find_one({"email": STUDENT})
    assert record.program_choices.certification == "ai_in_recruitment"

    # Staff see it on the lead and on the Students page.
    lead_id = record.purchase_lead_id
    on_lead = (await demo.get(f"/api/v1/leads/{lead_id}/program-choices", headers=auth_headers)).json()
    assert on_lead["asks"] is True
    assert on_lead["chosen"]["value_added"] == "experienced_career_support"
    on_student = (await demo.get(f"/api/v1/students/{record.id}", headers=auth_headers)).json()
    assert on_student["program_choices"]["certification_title"] == "AI in Recruitment"

    # Reset from the lead: the portal asks again.
    reset = await demo.delete(f"/api/v1/leads/{lead_id}/program-choices", headers=auth_headers)
    assert reset.status_code == 200
    assert reset.json()["chosen"] is None
    assert (await demo.get(f"{MY}/student", headers=student)).json()["program_choice"]["pending"] is True

    # And from the Students page.
    assert (await demo.post(f"{MY}/student/program-choices", headers=student, json=PICK)).status_code == 200
    cleared = await demo.delete(f"/api/v1/students/{record.id}/program-choices", headers=auth_headers)
    assert cleared.status_code == 200
    assert cleared.json()["program_choices"] is None


async def test_students_cannot_reset_their_own_choice(demo):
    student = await login(demo, STUDENT)
    await buy(demo, student, "recruitment_internship")
    assert (await demo.post(f"{MY}/student/program-choices", headers=student, json=PICK)).status_code == 200
    record = await Student.find_one({"email": STUDENT})
    response = await demo.delete(f"/api/v1/students/{record.id}/program-choices", headers=student)
    assert response.status_code == 403
