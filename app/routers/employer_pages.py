from typing import Any

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.dependencies.auth import PageAuthDep
from app.models.user import User
from app.services import applications, listings
from app.services.application_states import ApplicationState, ApplicationStateFactory
from app.utilities.flash import flash
from . import templates


router = APIRouter(tags=["Employer Pages"])

_ACTION_METHODS = (
    ("review", "mark_reviewed", "Mark reviewed"),
    ("shortlist", "shortlist", "Shortlist"),
    ("reject", "reject", "Reject"),
    ("hire", "hire", "Hire"),
)


def _require_employer(user: User) -> int:
    if user.role != "employer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employer access is required.",
        )
    if user.id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The signed-in user could not be identified.",
        )
    return user.id


def _available_actions(application_status: str) -> list[dict[str, str]]:
    state = ApplicationStateFactory.from_status(application_status)
    return [
        {"action": action, "label": label}
        for method, action, label in _ACTION_METHODS
        if getattr(type(state), method) is not getattr(ApplicationState, method)
    ]


@router.get(
    "/employer/listings",
    response_class=HTMLResponse,
    name="employer_listings_page",
)
async def employer_listings_page(request: Request, user: PageAuthDep):
    employer_id = _require_employer(user)
    rows = listings.list_employer_listings(employer_id)
    return templates.TemplateResponse(
        request=request,
        name="employer_listings.html",
        context={"user": user, "listings": rows},
    )


@router.get(
    "/employer/listings/new",
    response_class=HTMLResponse,
    name="new_employer_listing_page",
)
async def new_employer_listing_page(request: Request, user: PageAuthDep):
    _require_employer(user)
    return templates.TemplateResponse(
        request=request,
        name="employer_listing_form.html",
        context={"user": user},
    )


@router.post("/employer/listings/new", name="create_employer_listing_page")
async def create_employer_listing_page(
    request: Request,
    user: PageAuthDep,
    title: str = Form(),
    company: str = Form(),
    description: str = Form(),
    apply_mode: str = Form(),
    deadline: str = Form(),
    external_url: str | None = Form(default=None),
):
    employer_id = _require_employer(user)
    result = listings.submit_listing(
        employer_id,
        title,
        company,
        description,
        apply_mode,
        deadline,
        external_url,
    )
    if result.get("ok"):
        flash(request, "Listing submitted and is pending review.")
        destination = "employer_listings_page"
    else:
        flash(
            request,
            result.get("error", "The listing could not be submitted."),
            "danger",
        )
        destination = "new_employer_listing_page"
    return RedirectResponse(
        url=request.url_for(destination),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get(
    "/employer/listings/{listing_id}/applicants",
    response_class=HTMLResponse,
    name="employer_applicants_page",
)
async def employer_applicants_page(
    request: Request,
    listing_id: int,
    user: PageAuthDep,
):
    employer_id = _require_employer(user)
    result = applications.listing_applicants(employer_id, listing_id)
    if not result.get("ok"):
        error = result.get("error")
        if error == "listing not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Listing not found.",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may only view applicants for your own listings.",
        )

    listing = next(
        (
            row
            for row in listings.list_employer_listings(employer_id)
            if row["id"] == listing_id
        ),
        None,
    )
    if listing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listing not found.",
        )

    applicants: list[dict[str, Any]] = result["applicants"]
    for application in applicants:
        application["available_actions"] = _available_actions(application["status"])
    return templates.TemplateResponse(
        request=request,
        name="employer_applicants.html",
        context={
            "user": user,
            "listing_id": listing_id,
            "applicants": applicants,
            "listing_title": listing["title"],
        },
    )


@router.post(
    "/employer/applications/{application_id}/transition",
    name="employer_transition_application_page",
)
async def employer_transition_application_page(
    application_id: int,
    user: PageAuthDep,
    action: str = Form(),
):
    employer_id = _require_employer(user)
    result = applications.transition_application(employer_id, application_id, action)
    if not result.get("ok"):
        error_code = result.get("code")
        http_status = {
            "unauthorized": status.HTTP_401_UNAUTHORIZED,
            "forbidden": status.HTTP_403_FORBIDDEN,
            "not_found": status.HTTP_404_NOT_FOUND,
            "unknown_action": status.HTTP_400_BAD_REQUEST,
            "invalid_transition": status.HTTP_409_CONFLICT,
        }.get(error_code, status.HTTP_400_BAD_REQUEST)
        return JSONResponse(
            status_code=http_status,
            content={"detail": result.get("error", "The status could not be changed.")},
        )

    application = result["application"]
    return {
        "application": application,
        "actions": _available_actions(application["status"]),
    }
