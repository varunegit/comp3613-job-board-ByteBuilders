from fastapi import APIRouter
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from app.utilities.flash import get_flashed_messages
from jinja2 import Environment, FileSystemLoader
from app.config import get_settings


template_env = Environment(loader = FileSystemLoader("app/templates",), )
template_env.globals['get_flashed_messages'] = get_flashed_messages
templates = Jinja2Templates(env=template_env)
static_files = StaticFiles(directory="app/static")

router = APIRouter(tags=["Jinja Based Endpoints"], include_in_schema=get_settings().env.lower() in ["dev","development"])
api_router = APIRouter(tags=["API Endpoints"], prefix="/api")

from . import (
    index,
    login,
    register,
    admin_home,
    user_home,
    users,
    logout,
    server_config,
    board,
    lifecycle_demo,
    graduate_pages,
    employer_pages,
    admin_pages,
)

router.include_router(lifecycle_demo.router)
router.include_router(graduate_pages.router)
router.include_router(employer_pages.router)
router.include_router(admin_pages.router)
api_router.include_router(board.router)