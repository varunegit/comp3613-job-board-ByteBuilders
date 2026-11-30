from fastapi import HTTPException, Request, status
from fastapi.responses import HTMLResponse

from app.dependencies.auth import PageAuthDep
from app.models.user import User
from app.services import listings
from . import router, templates


def _require_admin(user: User) -> int:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    if user.id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The signed-in user could not be identified.",
        )
    return user.id


@router.get("/admin", response_class=HTMLResponse)
async def admin_home_view(request: Request, user: PageAuthDep):
    _require_admin(user)
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "user": user,
            "pending_count": len(listings.list_pending_for_admin()),
            "listings": listings.list_all_listings_for_admin(),
        },
    )
