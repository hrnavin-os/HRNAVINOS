"""Admin HTTP routes for editing the Form Collection form's fields, offer
text, and program/pricing config. GET is readable by any board that draws the
section list (harmless to read); PUT requires the dedicated
FORM_COLLECTION_CONFIGURE permission, deliberately separate from LEADS_UPDATE
- Section Admins need LEADS_UPDATE to manage their own section's leads, but
must not be able to edit the shared form every section uses."""
from fastapi import APIRouter, Depends, status

from app.core.dependencies import RequireAnyPermission, RequirePermissions
from app.models.user import User
from app.permissions.permission_codes import Permissions
from app.schemas.foundation_form_schema import FoundationFormConfigResponse, FoundationFormConfigUpdate
from app.services.foundation_form_config_service import FoundationFormConfigService

router = APIRouter(prefix="/foundation-form/config", tags=["Foundation Form (Admin Config)"])


def _to_response(config) -> FoundationFormConfigResponse:
    # config.fields/categories are FoundationFormField/Category model instances
    # (from app.models.foundation_form_config) - a different class than the
    # FoundationFormFieldConfig/etc. response schema types, even though the
    # field names match. Pydantic v2 won't auto-coerce one model instance into
    # another; model_dump() to plain dicts first so validation has something it
    # actually knows how to build the response schema from.
    #
    # Programs are absent by design: they're their own module now
    # (GET /programs), so this editor no longer round-trips them.
    return FoundationFormConfigResponse(
        offer_info=config.offer_info,
        fields=[f.model_dump() for f in config.fields],
        categories=[c.model_dump() for c in config.categories],
        sections=[s.model_dump() for s in config.sections],
        updated_at=config.updated_at,
    )


@router.get("", response_model=FoundationFormConfigResponse)
async def get_foundation_form_config(
    # The section list behind this config is drawn by five different menus -
    # Form Collection, Lead Dashboard, Statistics, Programs, and the role
    # editor's "Restrict to section" dropdown - each of which has a permission
    # of its own now. Any one of them is enough to read it, so granting a role
    # a single board doesn't also require handing it leads.view to fill in a
    # dropdown. Writing still needs FORM_COLLECTION_CONFIGURE below.
    actor: User = Depends(
        RequireAnyPermission(
            Permissions.LEADS_VIEW,
            Permissions.LEAD_ANALYTICS_VIEW,
            Permissions.FORM_COLLECTION_VIEW,
            Permissions.PROGRAMS_VIEW,
            Permissions.ROLES_VIEW,
            Permissions.INVOICE_APPROVALS_VIEW,
        )
    ),
) -> FoundationFormConfigResponse:
    config = await FoundationFormConfigService().get_config()
    return _to_response(config)


@router.put("", response_model=FoundationFormConfigResponse)
async def update_foundation_form_config(
    payload: FoundationFormConfigUpdate,
    actor: User = Depends(RequirePermissions(Permissions.FORM_COLLECTION_CONFIGURE)),
) -> FoundationFormConfigResponse:
    config = await FoundationFormConfigService().update_config(payload, actor_id=actor.id)
    return _to_response(config)


@router.post("/sections", response_model=FoundationFormConfigResponse, status_code=status.HTTP_201_CREATED)
async def add_form_collection_section(
    actor: User = Depends(RequirePermissions(Permissions.FORM_COLLECTION_CONFIGURE)),
) -> FoundationFormConfigResponse:
    # Also auto-creates a matching "Admin <CODE>-Section" role (scoped to
    # just this section's leads) if one doesn't already exist.
    config = await FoundationFormConfigService().add_section(actor_id=actor.id)
    return _to_response(config)


@router.delete("/sections/{code}", response_model=FoundationFormConfigResponse)
async def delete_form_collection_section(
    code: str,
    actor: User = Depends(RequirePermissions(Permissions.FORM_COLLECTION_CONFIGURE)),
) -> FoundationFormConfigResponse:
    config = await FoundationFormConfigService().delete_section(code, actor_id=actor.id)
    return _to_response(config)
