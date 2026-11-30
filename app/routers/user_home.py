from fastapi import HTTPException, Request, status
from fastapi.responses import HTMLResponse

from app.dependencies.auth import PageAuthDep
from . import router, templates


@router.get("/app", response_class=HTMLResponse)
async def user_home_view(request: Request, user: PageAuthDep):
    if user.role not in {"graduate", "employer", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account does not have a supported dashboard.",
        )
    return templates.TemplateResponse(
        request=request,
        name="app.html",
        context={"user": user},
    )