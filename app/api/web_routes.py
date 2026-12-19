from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


PROJECT_ROOT = Path(__file__).resolve().parents[2]

FRONTEND_DIR = PROJECT_ROOT / "frontend"


def mount_frontend(api: FastAPI):

    api.mount(
        "/assets",
        StaticFiles(directory=FRONTEND_DIR),
        name="frontend-assets",
    )

    @api.get("/", include_in_schema=False)
    def dashboard():

        return FileResponse(
            FRONTEND_DIR / "index.html",
            media_type="text/html",
            headers={
                "Cache-Control": "no-cache"
            },
        )

    @api.get("/review", include_in_schema=False)
    def review_workspace():

        return FileResponse(
            FRONTEND_DIR / "review.html",
            media_type="text/html",
            headers={
                "Cache-Control": "no-cache"
            },
        )