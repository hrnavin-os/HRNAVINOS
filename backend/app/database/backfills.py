"""One-time data backfills, run at startup.

The deploy script restarts the app but doesn't run migrations, so a new derived
field that existing rows don't carry has to fill itself in. Each backfill here
is idempotent and only touches rows that are actually missing the value, so
every boot after the first one is a single cheap query that matches nothing.
"""
import logging
import uuid
from decimal import Decimal, InvalidOperation

from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError

from app.database.base import BaseDocument, utcnow
from app.database.demo_accounts import seed_demo_accounts, seed_demo_payment
from app.models.audit_log import AuditLog
from app.models.foundation_form_config import FoundationFormConfig
from app.models.enums import LeadStatus, PaymentEntryKind
from app.models.induction_entry import InductionEntry
from app.models.lead import Lead, PaymentInstallment
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.permissions.permission_codes import all_permission_definitions
from app.repositories.foundation_form_config_repository import FoundationFormConfigRepository
from app.repositories.induction_form_config_repository import InductionFormConfigRepository
from app.permissions.role_definitions import (
    ADMIN_TEAM_DESIGNATIONS,
    ADMIN_TEAM_ROLES,
    DEFAULT_ROLE_PERMISSIONS,
    RETIRED_ADMIN_ROLE,
    ROLE_SCOPED_SECTION,
)
from app.services.foundation_form_pricing import PRICING
from app.services.payment_ledger import RECEIVED_KINDS, to_ledger
from app.utils.categories import match_category, tidy_options
from app.utils.phone import normalize_phone

logger = logging.getLogger(__name__)


async def backfill_phone_normalized(model: type[BaseDocument]) -> int:
    """Fills `phone_normalized` from `phone` on rows created before the field
    existed.

    Without this, every lead and induction entry already in the database is
    invisible to mobile-number matching - the field they'd be matched on is
    simply absent - so the first Foundation Form submission after deploying
    would fail to find a perfectly good induction record.

    Done in Python rather than as an aggregation-pipeline update because the
    normalization is a regex strip plus a suffix take, which is a great deal
    clearer here than as `$regexFindAll`/`$reduce` stages.
    """
    collection = model.get_motor_collection()
    cursor = collection.find(
        {"$or": [{"phone_normalized": {"$exists": False}}, {"phone_normalized": None}]},
        {"_id": 1, "phone": 1},
    )
    operations = [
        UpdateOne({"_id": row["_id"]}, {"$set": {"phone_normalized": normalized}})
        async for row in cursor
        # Rows with no usable number stay unset. They'll be re-examined on the
        # next boot, which is harmless - a lead with no phone can't be matched
        # on one anyway.
        if (normalized := normalize_phone(row.get("phone"))) is not None
    ]
    if not operations:
        return 0
    result = await collection.bulk_write(operations, ordered=False)
    return result.modified_count


async def backfill_foundation_group(model: type[BaseDocument], *, date_field: str) -> int:
    """Writes down the group every existing row was already being shown as.

    The group used to be computed on read from a date - the 1st-15th of the
    month was Group 1, the 16th onward Group 2 - and is now a stored field that
    people set and change (app/utils/foundation_groups.py). Without this, every
    lead and induction entry in the database would lose the group its board has
    been printing for months the moment that rule stopped being applied, and
    someone would have to re-enter thousands of them by hand.

    So the old rule runs one last time, here, and its answer is written down.
    It is only an opening position: from this point on the group is whatever
    somebody says it is.

    Only touches rows with no group at all, so it can't overwrite a move made
    after the first boot, and so every boot after that matches nothing.
    """
    collection = model.get_motor_collection()
    result = await collection.update_many(
        {
            "$or": [{"foundation_group": {"$exists": False}}, {"foundation_group": None}],
            # Rows whose date is missing or isn't a date get no group rather
            # than Group 1: $dayOfMonth of null is null, which sorts below
            # every number and would otherwise sweep the lot into the first
            # group. "Nobody has said" is the honest answer for them.
            date_field: {"$type": "date"},
        },
        [
            {
                "$set": {
                    "foundation_group": {
                        "$cond": [{"$lte": [{"$dayOfMonth": f"${date_field}"}, 15]}, 1, 2]
                    },
                    # The history stays empty: these rows were never moved,
                    # they were only ever being read off a calendar, and a
                    # board that said "moved to Group 1" about all of them
                    # would be reporting an event that never happened.
                    "foundation_group_history": [],
                }
            }
        ],
    )
    return result.modified_count


async def sync_permission_catalog() -> set[str]:
    """Inserts a Permission row for any code the app has gained since the
    database was seeded.

    scripts/seed_db.py writes this catalogue, and it only ever runs by hand on
    a fresh database - the deploy restarts the app and nothing else. So a new
    permission code existed in Python and nowhere in Mongo, which made
    backfill_role_permissions below a no-op for it (it can only grant rows that
    exist) and left the feature behind it unreachable on the one database that
    matters.

    Insert-only. Codes are never removed here: a permission that has left the
    enum may still be granted to a role somebody edited by hand, and deleting
    the row would silently revoke it.

    Returns the codes inserted on *this* boot. Every later boot returns an
    empty set for them, which is what makes it safe to hang a one-shot
    migration off the result - see backfill_navigation_permissions below.
    """
    existing = {permission.code for permission in await Permission.find({}).to_list()}
    missing = [definition for definition in all_permission_definitions() if definition["code"] not in existing]
    if not missing:
        return set()
    await Permission.insert_many([Permission(**definition) for definition in missing])
    logger.info("Added %d new permission(s) to the catalogue.", len(missing))
    return {definition["code"] for definition in missing}


# A menu that used to be reachable on somebody else's permission, mapped to the
# permission that used to open it. When the new code appears in the catalogue
# for the first time, whoever could already reach the menu is granted it, so
# splitting the permission apart doesn't quietly take the page away from them.
GRANDFATHERED_NAV_PERMISSIONS: dict[str, str] = {
    # Statistics and Form Collection both rode on leads.view.
    "lead_analytics.view": "leads.view",
    "form_collection.view": "leads.view",
    # WhatsApp Links rode on the Batch Confirmation board's.
    "whatsapp_links.view": "batch_confirmation.view",
    # Not split out of anything, but new menus under Employee that whoever
    # adds users now needs: the Users form asks for a department, and the
    # Staffs directory is where the details it collects are read back. Keyed
    # on users.create rather than users.view - reading the login list is not
    # the same as reading everybody's bank and ID details.
    "staffs.view": "users.create",
    "departments.view": "users.create",
}

# Notifications had no permission at all: it was shown to any user whose role
# is scoped to a section, since Finance's payment reminders are addressed to
# them. So the thing to grandfather on is the scope, not another code.
SCOPED_ONLY_NAV_PERMISSION = "notifications.view"


async def backfill_navigation_permissions(new_codes: set[str]) -> int:
    """Grants each newly split-out menu permission to the roles that could
    already open that menu.

    Every sidebar entry now carries a permission of its own, so a role can be
    given or refused each page individually. Four of them previously had none:
    they were gated on a neighbour's code, or on nothing but the user being a
    Section Admin. Introducing their codes would therefore have hidden four
    working pages from every role in the database the moment this deployed.

    Runs once, on the boot where the code first enters the catalogue. That
    matters: this is a migration, not a default. Re-running it every boot would
    re-grant Statistics to anyone holding leads.view, which would make the new
    permission impossible to take away - the opposite of the point of it.
    """
    wanted = {code: source for code, source in GRANDFATHERED_NAV_PERMISSIONS.items() if code in new_codes}
    scoped_wanted = SCOPED_ONLY_NAV_PERMISSION in new_codes
    if not wanted and not scoped_wanted:
        return 0

    permissions = {permission.code: permission.id for permission in await Permission.find({}).to_list()}
    granted = 0
    for role in await Role.find({"is_deleted": False}).to_list():
        held = set(role.permission_ids)
        additions = [
            permissions[code]
            for code, source in wanted.items()
            if code in permissions and permissions.get(source) in held and permissions[code] not in held
        ]
        if (
            scoped_wanted
            and role.scoped_section
            and SCOPED_ONLY_NAV_PERMISSION in permissions
            and permissions[SCOPED_ONLY_NAV_PERMISSION] not in held
        ):
            additions.append(permissions[SCOPED_ONLY_NAV_PERMISSION])
        if not additions:
            continue
        role.permission_ids = [*role.permission_ids, *additions]
        role.touch()
        await role.save()
        granted += len(additions)
        logger.info("Kept %d menu(s) open on the %s role after splitting their permissions out.", len(additions), role.name)
    return granted


async def _roles_for_definition(name: str) -> list[Role]:
    """Which live roles a DEFAULT_ROLE_PERMISSIONS entry describes.

    Normally the one with that name. But a section admin's role gets renamed -
    the seed calls it "A-Section Admin" and the database in use calls it
    "Admin A-Section" - and a name lookup then silently matches nothing, so
    the role quietly stops receiving anything the definition gains. For the
    three section-scoped definitions the section is the stable identity, not
    the name: a role scoped to "a" *is* the A-Section Admin whatever it has
    been called since. All of them, not the first found, since an installation
    is free to have more than one role working a section.
    """
    named = await Role.find({"name": name, "is_deleted": False}).to_list()
    if named:
        return named
    section = ROLE_SCOPED_SECTION.get(name)
    if section is None:
        return []
    return await Role.find({"scoped_section": section, "is_deleted": False}).to_list()


async def backfill_role_permissions() -> int:
    """Grants a seeded role any permission its definition has gained since the
    database was seeded.

    DEFAULT_ROLE_PERMISSIONS is a seed, not a migration: adding a permission to
    a role there changes what a *fresh* database gets and leaves every existing
    one exactly as it was. So Admin kept the rights it was created with, and
    the Programs tab it had been given stayed invisible on the one database
    that matters.

    Additive on purpose. A permission taken out of the definition is left alone
    rather than revoked, because a permission granted by hand in Roles &
    Permissions is a decision somebody made, and a boot is no place to
    second-guess it.
    """
    permissions = {permission.code: permission.id for permission in await Permission.find({}).to_list()}
    granted = 0
    roles_and_codes = [
        (role, codes)
        for name, codes in DEFAULT_ROLE_PERMISSIONS.items()
        for role in await _roles_for_definition(name)
    ]
    for role, codes in roles_and_codes:
        missing = [
            permissions[code] for code in codes if code in permissions and permissions[code] not in role.permission_ids
        ]
        if not missing:
            continue
        role.permission_ids = [*role.permission_ids, *missing]
        role.touch()
        await role.save()
        granted += len(missing)
        logger.info("Granted %d new permission(s) to the %s role.", len(missing), role.name)
    return granted


ADMIN_TEAM_MIGRATION = "align_admin_team_roles"


async def align_admin_team_roles() -> bool:
    """Sets the Admin team's live roles to exactly what their designations
    are: Admin Head, the Section Admins, the Attendance Coordinator and the
    Operation Coordinator (ADMIN_TEAM_ROLES).

    Unlike backfill_role_permissions this takes permissions away, because the
    point is that each role matches its designation and nothing more - Admin
    Head had been carrying a dozen modules nothing links to, and the Section
    Admins had menus that are no longer theirs. Roles missing entirely are
    created, and the old "Admin" role, which was Admin Head's job under
    another name, is folded into it: its members move across and the role is
    retired with the reason written against it.

    Runs once, recorded in the `migrations` collection. After that the roles
    are the Super Admin's to edit in Roles & Permissions again, and a boot has
    no business undoing what they chose.
    """
    migrations = Role.get_motor_collection().database["migrations"]
    if await migrations.find_one({"_id": ADMIN_TEAM_MIGRATION}):
        return False

    permissions = {permission.code: permission.id for permission in await Permission.find({}).to_list()}

    for name in ADMIN_TEAM_ROLES:
        wanted = [permissions[code] for code in DEFAULT_ROLE_PERMISSIONS[name] if code in permissions]
        roles = await _roles_for_definition(name)
        # Created only when the name is free: a role of that name that was
        # deleted on purpose stays deleted.
        if not roles and not await Role.find_one({"name": name}):
            await Role(name=name, permission_ids=wanted, scoped_section=ROLE_SCOPED_SECTION.get(name)).insert()
            logger.info("Created the %s role.", name)
        for role in roles:
            role.permission_ids = wanted
            role.touch()
            await role.save()
            logger.info("Aligned the %s role with its designation.", role.name)

    head = next(iter(await _roles_for_definition("Admin Head")), None)
    retired = await Role.find_one({"name": RETIRED_ADMIN_ROLE, "is_deleted": False})
    if head is not None and retired is not None:
        members = await User.find({"role_id": retired.id}).to_list()
        for user in members:
            user.role_id = head.id
            user.touch()
            await user.save()
        retired.soft_delete(reason="Folded into Admin Head when the Admin team's roles were aligned.")
        retired.touch()
        await retired.save()
        logger.info("Moved %d user(s) from %s to Admin Head and retired it.", len(members), RETIRED_ADMIN_ROLE)

    await migrations.insert_one({"_id": ADMIN_TEAM_MIGRATION, "applied_at": utcnow()})
    return True


# From before the Operation Coordinator gave the second approval on invoices.
_OLD_DESCRIPTIONS = {
    "Statistics: lead analysis, finance analysis and repayment reminders to section admins.",
}


async def describe_admin_team_roles() -> int:
    """Gives each Admin team role its designation's description, so the Roles
    list says what each one is for.

    Only where the role has none, or still has an earlier wording of ours: a
    description somebody wrote in the role editor is theirs, and a boot
    doesn't overwrite it.
    """
    described = 0
    for designation in ADMIN_TEAM_DESIGNATIONS:
        for name in designation["roles"]:
            for role in await _roles_for_definition(name):
                if role.description and role.description not in _OLD_DESCRIPTIONS:
                    continue
                role.description = designation["description"]
                role.touch()
                await role.save()
                described += 1
    return described


FINANCE_TAB_MIGRATION = "finance_tab_for_admin"


async def grant_finance_tab_to_admin() -> int:
    """Gives the Statistics Finance tab to the admin roles, once.

    Admin Head gains it through its definition, which backfill_role_permissions
    tops up on every boot. A role still called "Admin" - the old name, which a
    database can carry again after the alignment retired it - has no definition
    any more, so nothing else would reach it. Once, recorded in `migrations`:
    after that it is the Super Admin's to take away in the role editor.
    """
    migrations = Role.get_motor_collection().database["migrations"]
    if await migrations.find_one({"_id": FINANCE_TAB_MIGRATION}):
        return 0
    finance_tab = await Permission.find_one({"code": "finance_analytics.view"})
    granted = 0
    if finance_tab is not None:
        roles = await Role.find(
            {"name": {"$in": [RETIRED_ADMIN_ROLE, "Admin Head"]}, "is_deleted": False, "scoped_section": None}
        ).to_list()
        for role in roles:
            if finance_tab.id in role.permission_ids:
                continue
            role.permission_ids = [*role.permission_ids, finance_tab.id]
            role.touch()
            await role.save()
            granted += 1
            logger.info("Gave the %s role the Statistics Finance tab.", role.name)
    await migrations.insert_one({"_id": FINANCE_TAB_MIGRATION, "applied_at": utcnow()})
    return granted


LEAD_DELETE_MIGRATION = "lead_delete_for_admin"


async def grant_lead_delete_to_admin() -> int:
    """Gives the admin roles the delete option on every Induction and
    Foundation lead, once.

    It replaces the Super Admin's "Admin can delete leads" switch, which
    granted the permission at request time while it was on. Now it is an
    ordinary permission on the role - deletes are accounted for by the reason
    each one has to give - so it is granted here and, like any other, taken
    away in the role editor. Same reach and same once-only rule as
    grant_finance_tab_to_admin, for the same reason: a role still called
    "Admin" has no definition for backfill_role_permissions to top up.
    """
    migrations = Role.get_motor_collection().database["migrations"]
    if await migrations.find_one({"_id": LEAD_DELETE_MIGRATION}):
        return 0
    lead_delete = await Permission.find_one({"code": "leads.delete"})
    granted = 0
    if lead_delete is not None:
        roles = await Role.find(
            {"name": {"$in": [RETIRED_ADMIN_ROLE, "Admin Head"]}, "is_deleted": False, "scoped_section": None}
        ).to_list()
        for role in roles:
            if lead_delete.id in role.permission_ids:
                continue
            role.permission_ids = [*role.permission_ids, lead_delete.id]
            role.touch()
            await role.save()
            granted += 1
            logger.info("Gave the %s role the delete option on leads.", role.name)
    await migrations.insert_one({"_id": LEAD_DELETE_MIGRATION, "applied_at": utcnow()})
    return granted


async def backfill_payment_ledger() -> int:
    """Turns every lead's old per-plan slots (Week 1..6, Payment 1/2) into the
    free-form payment collection - see app/services/payment_ledger.py.

    The money recorded on them is kept as payments and what they still owed
    becomes the balance, so no total, due amount or due date changes. The
    original slots are copied to `lead_installments_backup` first: a slot with
    details typed in but no money recorded has no place in the new shape, and
    if anybody needs what was on it, it is there.

    Only touches leads that still have an old slot, so every boot after the
    first matches nothing. One lead failing is logged and skipped rather than
    stopping the app from starting.
    """
    collection = Lead.get_motor_collection()
    backups = collection.database["lead_installments_backup"]
    rows = await collection.find(
        {"installments": {"$elemMatch": {"kind": None}}}, {"_id": 1, "installments": 1}
    ).to_list(length=None)
    converted = 0
    for row in rows:
        try:
            # $setOnInsert: the first copy is the original, whatever happens after.
            await backups.update_one(
                {"_id": row["_id"]},
                {"$setOnInsert": {"installments": row["installments"], "backed_up_at": utcnow()}},
                upsert=True,
            )
            lead = await Lead.find_one({"_id": row["_id"]})
            if lead is None:
                continue
            lead.installments = to_ledger(lead.installments)
            await lead.save()
            converted += 1
        except Exception:
            logger.exception("Couldn't convert the payment collection on lead %s.", row["_id"])
    return converted


FINANCE_APPROVALS_MIGRATION = "finance_approvals_from_batch_confirmation"


async def backfill_finance_approvals() -> int:
    """Puts the students Finance approved before approvals were recorded onto
    the Finance page's Approved Students tab, once.

    Approving used to move a lead to Batch Confirmation and record nothing
    else, so reaching that stage is the record there is. Each lead that ever
    did gets the time of its latest move there, and who made it, from the
    audit log; one sitting in the stage with no such entry (imported, seeded)
    is dated by its last update. A lead back in Financial Approval is skipped -
    it is waiting to be approved again. Once, recorded in `migrations`: from
    then on only Finance's own Approve sets it.
    """
    collection = Lead.get_motor_collection()
    migrations = collection.database["migrations"]
    if await migrations.find_one({"_id": FINANCE_APPROVALS_MIGRATION}):
        return 0
    moves = await AuditLog.get_motor_collection().aggregate(
        [
            {"$match": {"entity_type": "Lead", "changes.status": LeadStatus.BATCH_CONFIRMATION.value}},
            {"$sort": {"created_at": -1}},
            {"$group": {"_id": "$entity_id", "at": {"$first": "$created_at"}, "by": {"$first": "$user_id"}}},
        ]
    ).to_list(length=None)
    approvals: dict[uuid.UUID, dict] = {}
    for move in moves:
        try:
            approvals[uuid.UUID(str(move["_id"]))] = move
        except ValueError:
            continue
    leads = await collection.find(
        {
            "finance_approved_at": None,
            "status": {"$ne": LeadStatus.FINANCIAL_APPROVAL.value},
            "$or": [{"status": LeadStatus.BATCH_CONFIRMATION.value}, {"_id": {"$in": list(approvals)}}],
        },
        {"_id": 1, "updated_at": 1},
    ).to_list(length=None)
    approver_ids = {move["by"] for move in approvals.values() if move.get("by")}
    names = {
        user["_id"]: f"{user.get('first_name', '')} {user.get('last_name', '')}".strip() or None
        async for user in User.get_motor_collection().find(
            {"_id": {"$in": list(approver_ids)}}, {"first_name": 1, "last_name": 1}
        )
    }
    operations = []
    for lead in leads:
        move = approvals.get(lead["_id"])
        by = move.get("by") if move else None
        operations.append(
            UpdateOne(
                {"_id": lead["_id"]},
                {
                    "$set": {
                        "finance_approved_at": move["at"] if move else lead.get("updated_at"),
                        "finance_approved_by": by,
                        "finance_approved_by_name": names.get(by),
                    }
                },
            )
        )
    approved = (await collection.bulk_write(operations, ordered=False)).modified_count if operations else 0
    await migrations.insert_one({"_id": FINANCE_APPROVALS_MIGRATION, "applied_at": utcnow()})
    return approved


PAYMENT_APPROVALS_MIGRATION = "finance_approval_per_payment"


async def backfill_payment_approvals() -> int:
    """Marks the payments Finance approved before approval was held on each
    payment, once.

    Approving used to be recorded on the lead alone, so a lead's approval
    covers every payment recorded up to it. What came in after it was never
    shown to Finance - the lead was already past Financial Approval - and is
    left unmarked, which is what puts it on the Awaiting Approval tab. So is
    everything on a student moved into Batch Confirmation by hand: Finance
    approved none of it.

    A payment is dated by the day only, so one recorded on the day of the
    approval is placed before or after it by the audit log, and counts as
    approved if the log doesn't say. Once, recorded in `migrations`: from then
    on only Finance's own Approve marks a payment.
    """
    collection = Lead.get_motor_collection()
    migrations = collection.database["migrations"]
    if await migrations.find_one({"_id": PAYMENT_APPROVALS_MIGRATION}):
        return 0
    operations = []
    rows = await collection.find(
        {"finance_approved_at": {"$ne": None}, "installments.0": {"$exists": True}}, {"_id": 1}
    ).to_list(length=None)
    for row in rows:
        # One at a time: a lead that can't be read is skipped rather than
        # stopping the app from starting.
        try:
            lead = await Lead.find_one({"_id": row["_id"]})
            if lead is not None:
                operations.extend(await _approvals_covered(lead))
        except Exception:
            logger.exception("Couldn't record the finance approval on the payments of lead %s.", row["_id"])
    if operations:
        await collection.bulk_write(operations, ordered=False)
    try:
        await migrations.insert_one({"_id": PAYMENT_APPROVALS_MIGRATION, "applied_at": utcnow()})
    except DuplicateKeyError:
        # Every worker runs this at startup, and another finished first. They
        # wrote the same values, and one that fails to start takes the whole
        # service down with it.
        pass
    return len(operations)


async def _approvals_covered(lead: Lead) -> list[UpdateOne]:
    """The approval of each payment the lead's own approval covers."""
    approved_on = lead.finance_approved_at.date()
    operations = []
    for index, entry in enumerate(lead.installments):
        if entry.kind not in RECEIVED_KINDS or entry.finance_approved_at or entry.finance_rejected_at:
            continue
        if entry.paid_at and entry.paid_at > approved_on:
            continue
        if entry.paid_at == approved_on and await _recorded_after_approval(lead, entry):
            continue
        operations.append(
            UpdateOne(
                {"_id": lead.id},
                {
                    "$set": {
                        f"installments.{index}.finance_approved_at": lead.finance_approved_at,
                        f"installments.{index}.finance_approved_by": lead.finance_approved_by,
                        f"installments.{index}.finance_approved_by_name": lead.finance_approved_by_name,
                    }
                },
            )
        )
    return operations


async def _recorded_after_approval(lead: Lead, entry: PaymentInstallment) -> bool:
    """Whether the audit log has this payment first recorded after the lead
    was approved. Corrections are logged the same way, hence the first."""
    rows = (
        await AuditLog.find(
            {"entity_type": "Lead", "entity_id": str(lead.id), "action": "UPDATE", "changes.payment": entry.label}
        )
        .sort("+created_at")
        .to_list()
    )
    for row in rows:
        try:
            amount = Decimal(str(row.changes.get("received_amount")))
        except InvalidOperation:
            continue
        if amount == entry.collected():
            return row.created_at > lead.finance_approved_at
    return False


TOKEN_AMOUNT_MIGRATION = "token_amount_replaces_partially_paid"

# The retired Partially Paid stage's stored value. LeadStatus no longer has it,
# so only the migration that clears it out still names it.
PARTIALLY_PAID = "partially_paid"


async def move_partially_paid_to_token_amount() -> int:
    """Token Amount replaces Partially Paid, once.

    Every lead that has paid its token and sits before Financial Approval -
    in Partially Paid, or in New Lead, RNR or Follow up call from before
    recording a token moved a lead - goes to Token Amount. A Partially Paid
    lead with no token goes to Financial Approval, where part-payers sat
    before Partially Paid existed, and waits there for Finance like any lead
    entering it (see LeadService.update).

    Raw documents rather than Lead: a Lead can't be read with a status
    LeadStatus no longer has, which is also why this runs before every other
    backfill. Each move goes on the lead's timeline with the reason, so nobody
    finds a lead in a different stage with no idea why. Once, recorded in
    `migrations`: after that the stage is set like any other.
    """
    collection = Lead.get_motor_collection()
    migrations = collection.database["migrations"]
    if await migrations.find_one({"_id": TOKEN_AMOUNT_MIGRATION}):
        return 0
    before_token = [PARTIALLY_PAID, LeadStatus.NEW_LEAD.value, LeadStatus.RNR.value, LeadStatus.PRE_SCREENING.value]
    paid_token = {"installments": {"$elemMatch": {"kind": PaymentEntryKind.TOKEN.value, "paid": True}}}
    moves = [
        (
            {"status": {"$in": before_token}, **paid_token},
            {"status": LeadStatus.TOKEN_AMOUNT.value},
            "Moved to the new Token Amount stage - the token is paid.",
        ),
        (
            {"status": PARTIALLY_PAID},
            {
                "status": LeadStatus.FINANCIAL_APPROVAL.value,
                "finance_approved_at": None,
                "finance_approved_by": None,
                "finance_approved_by_name": None,
            },
            "Partially Paid was replaced by Token Amount, and this lead has no token on record.",
        ),
    ]
    moved = 0
    for match, fields, reason in moves:
        rows = await collection.find(match, {"_id": 1, "status": 1}).to_list(length=None)
        if not rows:
            continue
        result = await collection.update_many(
            {"_id": {"$in": [row["_id"] for row in rows]}, **match},
            {"$set": {**fields, "updated_at": utcnow()}},
        )
        moved += result.modified_count
        for row in rows:
            await AuditLog(
                action="UPDATE",
                entity_type="Lead",
                entity_id=str(row["_id"]),
                changes={"status": fields["status"], "previous_status": row["status"], "reason": reason},
            ).insert()
    await migrations.insert_one({"_id": TOKEN_AMOUNT_MIGRATION, "applied_at": utcnow()})
    return moved


COURSE_FEES_MIGRATION = "course_fees_2026_12"


async def apply_course_fees_2026_12() -> bool:
    """The December 2026 course fee table goes into the live pricing, once.

    Prices live in the FoundationFormConfig document, not in code, so the new
    seed values in foundation_form_pricing.PRICING only reach a fresh install.
    This writes them into an existing one: for each of the three original
    pricing categories, the category fees and every plan's summary, after
    placement fee and installment amounts. Labels are left as they are, and so
    is any category or plan an admin added. Leads keep the fee they already
    chose - their payment collection was priced when they picked the plan.

    Once, recorded in `migrations`: after that an admin's edits in Admin >
    Programs are the prices, and a restart never puts these back over them.
    """
    migrations = FoundationFormConfig.get_motor_collection().database["migrations"]
    if await migrations.find_one({"_id": COURSE_FEES_MIGRATION}):
        return False
    config = await FoundationFormConfig.find_one({})
    changed = False
    if config is not None:
        for category in config.categories:
            seed = PRICING.get(category.code)
            if seed is None:
                continue
            category.training_fee = seed["training_fee"]
            category.after_placement_fee = seed["after_placement_fee"]
            seed_plans = {option.value: data for option, data in seed["plans"].items()}
            for plan in category.plans:
                seed_plan = seed_plans.get(plan.value)
                if seed_plan is None:
                    continue
                plan.summary = seed_plan["summary"]
                plan.after_placement = seed_plan["after_placement"]
                plan.amounts = [Decimal(amount) for amount in seed_plan["amounts"]]
            changed = True
        if changed:
            await FoundationFormConfigRepository().save(config)
    await migrations.insert_one({"_id": COURSE_FEES_MIGRATION, "applied_at": utcnow()})
    return changed


NEW_PASSWORDS_MIGRATION = "everyone_chooses_a_new_password_2026_12"


async def ask_everyone_for_a_new_password() -> int:
    """Every login asks for a new password at its next use, once.

    Staff passwords followed one pattern and had been passed around in chat,
    and every student's was their mobile number. Nobody is locked out: the old
    password still signs in, as far as the page that asks for a new one.
    Sessions already open meet the same page. Returns how many were asked.
    """
    migrations = User.get_motor_collection().database["migrations"]
    if await migrations.find_one({"_id": NEW_PASSWORDS_MIGRATION}):
        return 0
    result = await User.get_motor_collection().update_many(
        # Not somebody who already chose one through the new page.
        {"password_hash": {"$type": "string"}, "password_changed_at": None},
        {"$set": {"must_change_password": True}},
    )
    await migrations.insert_one({"_id": NEW_PASSWORDS_MIGRATION, "applied_at": utcnow()})
    return result.modified_count


EMI_EXAMPLE_MIGRATION = "emi_example_adds_up_2026_12"


async def correct_emi_example() -> bool:
    """The enrolment form's EMI example said ₹3,300 for 6 weeks, which is
    ₹19,800 and not the ₹20,000 fee. The plan itself was always 5 x ₹3,300 and
    a last ₹3,500; the text now says so. Only that wording is replaced, and
    once: anything an admin has written instead is theirs."""
    migrations = FoundationFormConfig.get_motor_collection().database["migrations"]
    if await migrations.find_one({"_id": EMI_EXAMPLE_MIGRATION}):
        return False
    config = await FoundationFormConfig.find_one({})
    changed = False
    if config is not None:
        text = config.offer_info.replace(
            "₹3,300 per week for 6 weeks", "₹3,300 per week for 5 weeks and ₹3,500 in the 6th week"
        )
        if text != config.offer_info:
            config.offer_info = text.replace("6 weekly equal installments", "6 weekly installments")
            await FoundationFormConfigRepository().save(config)
            changed = True
    await migrations.insert_one({"_id": EMI_EXAMPLE_MIGRATION, "applied_at": utcnow()})
    return changed


CATEGORY_SPELLINGS_MIGRATION = "one_spelling_per_category_2026_12"


async def merge_category_spellings() -> int:
    """Induction categories typed several ways become the one on the list, once.

    First the list itself is tidied ("Experienced i HR"), then every entry
    whose category means an option takes that option's spelling. One that means
    none of them is left as it is, for a person to decide. Returns how many
    entries changed."""
    collection = InductionEntry.get_motor_collection()
    migrations = collection.database["migrations"]
    if await migrations.find_one({"_id": CATEGORY_SPELLINGS_MIGRATION}):
        return 0
    used = [value for value in await collection.distinct("category") if isinstance(value, str) and value.strip()]
    config = await InductionFormConfigRepository().get_or_create()
    field = next((field for field in config.fields if field.key == "category"), None)
    changed = 0
    if field is not None and field.options:
        options = tidy_options(field.options, used)
        if options != field.options:
            field.options = options
            await InductionFormConfigRepository().save(config)
        for value in used:
            option = match_category(value, options)
            if option is None or option == value:
                continue
            result = await collection.update_many({"category": value}, {"$set": {"category": option}})
            changed += result.modified_count
            await AuditLog(
                action="UPDATE",
                entity_type="InductionEntry",
                entity_id="category",
                changes={"category": option, "previous_category": value, "entries": result.modified_count},
            ).insert()
    await migrations.insert_one({"_id": CATEGORY_SPELLINGS_MIGRATION, "applied_at": utcnow()})
    return changed


async def run_startup_backfills() -> None:
    # First: until it has run, a lead still in Partially Paid can't be read by
    # the backfills that load a Lead.
    moved = await move_partially_paid_to_token_amount()
    if moved:
        logger.info("Moved %d leads into Token Amount or out of the retired Partially Paid stage.", moved)
    if await apply_course_fees_2026_12():
        logger.info("Applied the December 2026 course fees to the program pricing.")
    asked = await ask_everyone_for_a_new_password()
    if asked:
        logger.info("%d logins will be asked for a new password at their next use.", asked)
    if await correct_emi_example():
        logger.info("Corrected the EMI example on the enrolment form.")
    merged = await merge_category_spellings()
    if merged:
        logger.info("Gave %d induction entries the listed spelling of their category.", merged)
    approved = await backfill_finance_approvals()
    if approved:
        logger.info("Recorded the finance approval on %d leads already past it.", approved)
    updated = await backfill_payment_ledger()
    if updated:
        logger.info("Converted the payment collection on %d leads.", updated)
    # After both: it reads the approval off the lead and the payments off the
    # converted collection.
    updated = await backfill_payment_approvals()
    if updated:
        logger.info("Recorded the finance approval on %d payments made before it.", updated)
    for model in (Lead, InductionEntry):
        updated = await backfill_phone_normalized(model)
        if updated:
            logger.info("Backfilled phone_normalized on %d %s rows.", updated, model.Settings.name)
    # Each collection off its own date, the one the old rule read: an induction
    # entry was grouped by when it registered, a lead by when its Foundation
    # Form landed.
    for model, date_field in ((Lead, "created_at"), (InductionEntry, "registration_date")):
        updated = await backfill_foundation_group(model, date_field=date_field)
        if updated:
            logger.info("Backfilled foundation_group on %d %s rows.", updated, model.Settings.name)
    # Order matters: a role can only be granted a permission that exists, so
    # the catalogue is topped up first.
    new_codes = await sync_permission_catalog()
    # Then the roles that could already reach a newly split-out menu keep it,
    # before the seeded defaults are topped up on top.
    await backfill_navigation_permissions(new_codes)
    # The Admin team is set to its designations once, after the catalogue has
    # every code in it and before the additive top-up, which then finds
    # nothing missing on the roles it just set.
    await align_admin_team_roles()
    await describe_admin_team_roles()
    await grant_finance_tab_to_admin()
    await grant_lead_delete_to_admin()
    await backfill_role_permissions()
    # Last, once the roles are in place. Demo logins are a convenience, so a
    # failure here is logged and never stops the app from starting.
    try:
        if await seed_demo_accounts():
            logger.info("Created the demo Student, Teacher, Finance and Operation Coordinator accounts.")
    except Exception:
        logger.exception("Couldn't create the demo accounts; the next start will try again.")
    # Then the demo student's first payment, sent to Finance and the Operation
    # Coordinators for approval.
    try:
        if await seed_demo_payment():
            logger.info("Sent the demo student's payment to Finance and the Operation Coordinators.")
    except Exception:
        logger.exception("Couldn't make the demo payment; the next start will try again.")
