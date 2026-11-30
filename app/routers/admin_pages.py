from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from app.dependencies.auth import PageAuthDep
from app.services import applications, listings
from app.utilities.flash import flash
from . import templates
from .admin_home import _require_admin


router = APIRouter(tags=["Administrator Pages"])


@router.get(
    "/admin/review",
    response_class=HTMLResponse,
    name="admin_review_page",
)
async def admin_review_page(request: Request, user: PageAuthDep):
    _require_admin(user)
    return templates.TemplateResponse(
        request=request,
        name="admin_review.html",
        context={
            "user": user,
            "pending_listings": listings.list_pending_for_admin(),
        },
    )


@router.post(
    "/admin/review/{listing_id}/publish",
    name="publish_listing_page",
)
async def publish_listing_page(
    request: Request,
    listing_id: int,
    user: PageAuthDep,
):
    admin_id = _require_admin(user)
    pending_ids = {
        listing["id"] for listing in listings.list_pending_for_admin()
    }
    if listing_id not in pending_ids:
        exists = any(
            listing["id"] == listing_id
            for listing in listings.list_all_listings_for_admin()
        )
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Listing not found.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This listing is no longer pending review.",
        )

    result = listings.publish_listing(admin_id, listing_id)
    if not result.get("ok"):
        if result.get("error") == "listing not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Listing not found.",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required to publish listings.",
        )

    count = result["count"]
    noun = "subscriber was" if count == 1 else "subscribers were"
    flash(request, f"Listing published. {count} {noun} notified.")
    return RedirectResponse(
        url=request.url_for("admin_review_page"),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get(
    "/admin/listings/{listing_id}/export",
    response_class=HTMLResponse,
    name="admin_export_page",
)
async def admin_export_page(
    request: Request,
    listing_id: int,
    user: PageAuthDep,
):
    admin_id = _require_admin(user)
    result = applications.export_applicants(admin_id, listing_id)
    if not result.get("ok"):
        if result.get("error") == "listing not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Listing not found.",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required to export applicants.",
        )

    listing = next(
        (
            row
            for row in listings.list_all_listings_for_admin()
            if row["id"] == listing_id
        ),
        None,
    )
    if listing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listing not found.",
        )

    return templates.TemplateResponse(
        request=request,
        name="admin_export.html",
        context={
            "user": user,
            "listing": listing,
            "applicants": result["package"],
        },
    )
