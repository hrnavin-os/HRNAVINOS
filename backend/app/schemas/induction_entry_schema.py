"""Request/response DTOs for the Induction Call Form."""
import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import InductionStatus
from app.schemas.foundation_group_schema import FoundationGroupMoveSchema
from app.schemas.rejoin_schema import RejoinAnswer
from app.utils.contact_rules import check_email, check_mobile, check_name, check_past_date
from app.utils.foundation_groups import MAX_FOUNDATION_GROUP


class InductionEntryCreate(RejoinAnswer):
    name: str = Field(min_length=2, max_length=150)
    email: str | None = Field(default=None, max_length=255)
    phone: str = Field(min_length=6, max_length=20)
    registration_date: date
    paid_date: date | None = None
    sales_person: str | None = Field(default=None, max_length=100)
    lead_source: str | None = Field(default=None, max_length=150)
    payment_mode: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=150)
    # The batch number alone (20); shown back as "Batch-20". The form's field
    # takes digits only.
    batch: int | None = Field(default=None, ge=1, le=999999)
    # The section to file this entry under - a section code ("a") or its label
    # ("A Section"). Absent means the round-robin across every section picks.
    section: str | None = Field(default=None, max_length=100)
    # The foundation class group, as the form's dropdown words it ("Group 2").
    # Named `group` because that is the label on the form and the key an admin
    # sees in the editor; read into the number stored as `foundation_group` by
    # InductionEntryService.create.
    group: str | None = Field(default=None, max_length=50)

    _name = field_validator("name")(check_name)
    _phone = field_validator("phone")(check_mobile)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        return check_email(value) if value and value.strip() else None

    @field_validator("registration_date", "paid_date")
    @classmethod
    def _not_in_the_future(cls, value: date | None) -> date | None:
        return check_past_date(value) if value else value


class InductionFormSubmitResponse(BaseModel):
    message: str


class InductionEntryStatsResponse(BaseModel):
    total: int
    by_section: dict[str, int]
    # One count per tab, so each tab shows how much is behind it without being
    # opened. Not scoped by section: it labels the tabs, which sit above the
    # section cards rather than inside one.
    by_status: dict[str, int] = {}
    # Per tab, how many are ticked as added to the WhatsApp group. The rest of
    # that tab's by_status count are the ones not added yet.
    whatsapp_added_by_status: dict[str, int] = {}


class InductionAnalyticsItem(BaseModel):
    """One distinct value of whichever field is being broken down.

    `moved` and `quit` sit beside the count because the useful question is not
    how many arrived under a category, it's how many of them converted and how
    many walked - a bare total answers neither.
    """

    value: str
    count: int
    moved: int
    quit: int


class InductionAnalyticsComparison(BaseModel):
    """The same three figures for the period before this one, so the board can
    say whether things are moving rather than only where they stand.

    `label` is written by the service because only it knows what "before this
    one" turned out to mean - the window the filters describe, or the last
    thirty days when they describe none.
    """

    label: str
    total: int
    moved: int
    quit: int


class InductionAnalyticsResponse(BaseModel):
    dimension: str
    total: int
    items: list[InductionAnalyticsItem]
    # Absent only if there is no earlier period to compare against.
    comparison: InductionAnalyticsComparison | None = None
    # The current figures the comparison is against - which are not always the
    # headline totals: with no window set the board totals everything, and
    # comparing all time against last month would be nonsense, so the trend is
    # measured over the last thirty days instead and says so.
    current: InductionAnalyticsComparison | None = None


class InductionQualificationSchema(BaseModel):
    ug_degree: str | None = Field(default=None, max_length=150)
    ug_passed_out_year: str | None = Field(default=None, max_length=10)
    pg_degree: str | None = Field(default=None, max_length=150)
    pg_passed_out_year: str | None = Field(default=None, max_length=10)


class InductionPlacementSchema(BaseModel):
    work_experience: str | None = Field(default=None, max_length=500)
    training_or_extra_course: str | None = Field(default=None, max_length=500)
    current_location: str | None = Field(default=None, max_length=200)
    preferred_location: str | None = Field(default=None, max_length=200)


class InductionRemarksSchema(BaseModel):
    session_preference: str | None = Field(default=None, max_length=50)
    requirements: str | None = Field(default=None, max_length=1000)
    details: str | None = Field(default=None, max_length=1000)
    doubts_clarified: str | None = Field(default=None, max_length=1000)


class InductionOtherDetailsSchema(BaseModel):
    induction_call_date: date | None = None
    scheduled_time: str | None = Field(default=None, max_length=20)
    terms_form_signed: bool | None = None
    whatsapp_group_added: bool | None = None
    call_recording_url: str | None = Field(default=None, max_length=500)
    confidence: str | None = Field(default=None, max_length=50)


class InductionDetailsUpdate(BaseModel):
    """The four pages of the post-call update form. Each page is optional, so
    a partially-completed form saves what it has rather than being rejected."""

    qualification: InductionQualificationSchema | None = None
    placement: InductionPlacementSchema | None = None
    remarks: InductionRemarksSchema | None = None
    other_details: InductionOtherDetailsSchema | None = None


class BatchChangeSchema(BaseModel):
    """One change of batch, as the board prints it under the batch.

    `by` - the changer's id - is left off for the reason it is on a group move:
    the name is snapshotted beside it, and the id is no use to a table cell.
    The response is built from model_dump(), so these arrive as dicts and no
    model-to-model conversion is involved.
    """

    from_batch: int | None = None
    to_batch: int | None = None
    reason: str
    at: datetime
    by_name: str | None = None


class InductionEntryUpdate(RejoinAnswer):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, min_length=6, max_length=20)
    registration_date: date | None = None
    paid_date: date | None = None
    sales_person: str | None = Field(default=None, max_length=100)
    lead_source: str | None = Field(default=None, max_length=150)
    payment_mode: str | None = Field(default=None, max_length=150)
    category: str | None = Field(default=None, max_length=150)
    batch_number: int | None = Field(default=None, ge=1, le=999999)
    # Required with a batch_number that replaces a batch the entry already
    # had - the service refuses the change without one. Ignored otherwise, so
    # an edit form that always sends it does no harm.
    batch_change_reason: str | None = Field(default=None, max_length=500)
    call_remark: str | None = Field(default=None, max_length=100)
    # Sent alongside call_remark when the remark says quit - the service
    # refuses a quit remark that arrives without one, and clears the stored
    # reason when the remark moves off quit.
    quit_reason: str | None = Field(default=None, max_length=500)
    # Why they haven't moved to Foundation yet. Empty clears it.
    foundation_pending_reason: str | None = Field(default=None, max_length=500)
    # Moving a student between groups. A number here, not the form's label:
    # the board already knows which group it picked, and the service records
    # the move from whatever was there before.
    foundation_group: int | None = Field(default=None, ge=1, le=MAX_FOUNDATION_GROUP)
    # With a group change: True when the student belongs in the new group
    # outright rather than being moved there, so no "moved from" is shown.
    foundation_group_direct: bool | None = None


class InductionEntryDelete(BaseModel):
    """Why an induction entry is being removed. Required - see
    InductionEntryService.delete."""

    reason: str = Field(min_length=3, max_length=500)


class DeletedInductionEntryResponse(BaseModel):
    """One row of the Induction board's Deleted History - the Foundation
    board's DeletedLeadResponse, for an induction entry."""

    id: uuid.UUID
    name: str
    phone: str
    section: str | None
    batch_number: int | None
    # Which tab it was on when it was deleted.
    status: InductionStatus
    registration_date: date
    deleted_at: datetime | None
    deleted_by_name: str | None = None
    deleted_reason: str | None

    model_config = {"from_attributes": True}


class InductionEntryResponse(BaseModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str
    # "Batch-20", built from the stored batch_number; None when none was entered.
    batch: str | None = None
    batch_number: int | None = None
    # Every change of batch with its reason, oldest first. Sent with each row
    # because the board prints the last one under the batch.
    batch_history: list[BatchChangeSchema] = Field(default_factory=list)
    # The old batch of a rejoining student; None for everybody else.
    rejoin_batch: int | None = None
    registration_date: date
    paid_date: date | None
    sales_person: str | None
    lead_source: str | None
    payment_mode: str | None
    category: str | None
    # Where the candidate stands after the induction call, set from the board's
    # dropdown. Open text, not an enum - see the field on the model.
    call_remark: str | None = None
    # Why they quit. Only ever set while the remark says quit.
    quit_reason: str | None = None
    # Why they haven't moved to Foundation yet, typed from the board.
    foundation_pending_reason: str | None = None
    # Set by the round-robin at creation, not by the form.
    assigned_to: uuid.UUID | None = None
    assigned_to_name: str | None = None
    section: str | None = None
    # Which foundation class group, and how it got there. The history is sent
    # with every row rather than fetched on demand, because the board prints
    # the last move beside the group - a student who was moved has to say so
    # in the cell, not two clicks away.
    foundation_group: int | None = None
    foundation_group_history: list[FoundationGroupMoveSchema] = Field(default_factory=list)
    qualification: InductionQualificationSchema = Field(default_factory=InductionQualificationSchema)
    placement: InductionPlacementSchema = Field(default_factory=InductionPlacementSchema)
    remarks: InductionRemarksSchema = Field(default_factory=InductionRemarksSchema)
    other_details: InductionOtherDetailsSchema = Field(default_factory=InductionOtherDetailsSchema)
    # Which tab this entry belongs to, derived from foundation_lead_id - see
    # InductionEntry.status. Sent so the row can say so without the client
    # re-deriving the same rule from the id.
    status: InductionStatus = InductionStatus.PENDING_INDUCTION
    # Set once this person submitted the Foundation Form with a matching mobile
    # number. converted_at is the Foundation move date the Moved tab shows.
    foundation_lead_id: uuid.UUID | None = None
    converted_at: datetime | None = None
    # The linked lead's pipeline stage. Resolved per page by the route, so it
    # is None on the pending tab, where there is no lead to read it from.
    foundation_status: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
