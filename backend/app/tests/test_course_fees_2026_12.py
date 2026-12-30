"""The December 2026 course fee table, written into the live pricing once on
startup (see apply_course_fees_2026_12)."""
from decimal import Decimal

from app.database.backfills import COURSE_FEES_MIGRATION, apply_course_fees_2026_12
from app.models.foundation_form_config import FoundationFormCategory, FoundationFormConfig, FoundationFormPlan
from app.repositories.foundation_form_config_repository import FoundationFormConfigRepository, _seed_config


def _category(config: FoundationFormConfig, code: str) -> FoundationFormCategory:
    return next(c for c in config.categories if c.code == code)


def _plan(category: FoundationFormCategory, value: str) -> FoundationFormPlan:
    return next(p for p in category.plans if p.value == value)


async def _old_priced_config() -> FoundationFormConfig:
    """A config as an installation had it before the new table: old fees, a
    renamed category and a category an admin added."""
    config = _seed_config()
    internship = _category(config, "internship_or_generalist")
    internship.label = "Internship or Generalist (renamed by admin)"
    internship.training_fee = "₹15,000"
    single = _plan(internship, "single_shot")
    single.summary, single.amounts = "₹15,000", [Decimal(15000)]
    combined = _category(config, "generalist_internship")
    emi = _plan(combined, "emi_6_weeks")
    emi.summary, emi.amounts = "₹3,300 Per Week & 6th week ₹3,000", [Decimal(3300)] * 5 + [Decimal(3000)]
    config.categories.append(
        FoundationFormCategory(
            code="custom",
            label="Custom",
            training_fee="₹1",
            after_placement_fee="NIL",
            plans=[FoundationFormPlan(value="single_shot", label="One", summary="₹1", after_placement="NIL", amounts=[1])],
        )
    )
    await config.insert()
    return config


async def test_writes_the_new_fees_once_and_keeps_labels(client):
    await _old_priced_config()

    assert await apply_course_fees_2026_12() is True

    config = await FoundationFormConfig.find_one({})
    recruitment = _category(config, "only_recruitment")
    assert recruitment.training_fee == "₹15,000"
    assert [p.amounts for p in recruitment.plans] == [
        [Decimal(15000)],
        [Decimal(7500)] * 2,
        [Decimal(2500)] * 6,
    ]
    assert [p.after_placement for p in recruitment.plans] == ["₹7,500", "₹8,500", "₹10,000"]

    internship = _category(config, "internship_or_generalist")
    assert internship.label == "Internship or Generalist (renamed by admin)"
    assert internship.training_fee == "₹20,000"
    assert _plan(internship, "single_shot").amounts == [Decimal(20000)]
    assert _plan(internship, "two_shot").amounts == [Decimal(10000)] * 2
    assert sum(_plan(internship, "emi_6_weeks").amounts) == Decimal(20000)

    combined = _category(config, "generalist_internship")
    assert combined.training_fee == "₹25,000"
    assert [sum(p.amounts) for p in combined.plans] == [Decimal(22500), Decimal(23500), Decimal(25000)]
    assert _plan(combined, "single_shot").label == "Single shot"

    custom = _category(config, "custom")
    assert custom.training_fee == "₹1" and custom.plans[0].amounts == [Decimal(1)]

    migrations = FoundationFormConfig.get_motor_collection().database["migrations"]
    assert await migrations.find_one({"_id": COURSE_FEES_MIGRATION})


async def test_a_later_admin_edit_survives_a_restart(client):
    await _old_priced_config()
    await apply_course_fees_2026_12()
    repository = FoundationFormConfigRepository()
    config = await repository.get_or_create()
    _plan(_category(config, "only_recruitment"), "single_shot").amounts = [Decimal(14000)]
    await repository.save(config)

    assert await apply_course_fees_2026_12() is False

    config = await FoundationFormConfig.find_one({})
    assert _plan(_category(config, "only_recruitment"), "single_shot").amounts == [Decimal(14000)]


async def test_a_fresh_install_seeds_the_new_fees(client):
    assert await apply_course_fees_2026_12() is False

    config = await FoundationFormConfigRepository().get_or_create()
    assert [sum(p.amounts) for p in _category(config, "generalist_internship").plans] == [
        Decimal(22500),
        Decimal(23500),
        Decimal(25000),
    ]
