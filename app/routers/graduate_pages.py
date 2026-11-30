from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from app.dependencies.auth import PageAuthDep
from app.models.user import User
from app.services import applications, listings
from app.utilities.flash import flash
from . import templates


router = APIRouter(tags=["Graduate Pages"])


def _require_graduate(user: User) -> int:
    if user.role != "graduate":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Graduate access is required.",
        )
    if user.id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The signed-in user could not be identified.",
        )
    return user.id


def _progress_steps(application: dict) -> list[dict[str, bool | str]]:
    current_status = application["status"]
    return [
        {
            "status": step,
            "current": current_status == step,
            "complete": complete,
        }
        for step, complete in (
            ("submitted", current_status != "submitted"),
            (
                "reviewed",
                bool(application["flag_reviewed"]) and current_status != "reviewed",
            ),
            (
                "shortlisted",
                bool(application["flag_shortlisted"])
                and current_status != "shortlisted",
            ),
            ("rejected", False),
            ("hired", False),
        )
    ]


@router.get("/jobs", response_class=HTMLResponse, name="jobs_page")
async def jobs_page(request: Request, user: PageAuthDep):
    _require_graduate(user)
    jobs = listings.list_jobs_for_graduates()
    return templates.TemplateResponse(
        request=request,
        name="jobs.html",
        context={
            "user": user,
            "jobs": jobs,
            "eligible": user.programme in listings.ELIGIBLE_PROGRAMMES,
        },
    )


@router.post("/jobs/apply", name="submit_application_page")
async def submit_application_page(
    request: Request,
    user: PageAuthDep,
    listing_id: int = Form(),
    cover_letter: str = Form(),
    resume_text: str | None = Form(default=None),
):
    graduate_id = _require_graduate(user)
    result = applications.apply(
        graduate_id,
        listing_id,
        cover_letter,
        resume_text,
    )
    if result.get("ok"):
        flash(request, "Your application was submitted.")
    else:
        flash(request, result.get("error", "Your application could not be submitted."), "danger")
    return RedirectResponse(
        url=request.url_for("jobs_page"),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/jobs/subscribe", name="subscribe_to_alerts_page")
async def subscribe_to_alerts_page(request: Request, user: PageAuthDep):
    graduate_id = _require_graduate(user)
    result = listings.subscribe(graduate_id)
    if result.get("ok"):
        flash(request, "You are subscribed to job alerts.")
    else:
        flash(request, result.get("error", "You could not be subscribed to job alerts."), "danger")
    return RedirectResponse(
        url=request.url_for("jobs_page"),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/my-applications", response_class=HTMLResponse, name="my_applications_page")
async def my_applications_page(request: Request, user: PageAuthDep):
    graduate_id = _require_graduate(user)
    rows = applications.my_applications_with_listing_titles(graduate_id)
    for application in rows:
        application["progress_steps"] = _progress_steps(application)
    return templates.TemplateResponse(
        request=request,
        name="my_applications.html",
        context={"user": user, "applications": rows},
    )
