from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import files, monitors, servers
from app.database import init_db

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        from app.services import scheduler as sched

        sched.start_scheduler()
    except Exception:
        pass
    yield
    try:
        from app.services import scheduler as sched

        sched.shutdown_scheduler()
    except Exception:
        pass


app = FastAPI(title="XML Viewer", lifespan=lifespan)

app.include_router(servers.router)
app.include_router(files.router)
app.include_router(monitors.router)
app.include_router(monitors.server_series_router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


_PAGES = {
    "/": "index.html",
    "/viewer.html": "viewer.html",
    "/ftp-settings.html": "ftp-settings.html",
    "/charts.html": "charts.html",
}


if FRONTEND_DIR.exists():
    assets = FRONTEND_DIR / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    js_dir = FRONTEND_DIR / "js"
    if js_dir.exists():
        app.mount("/js", StaticFiles(directory=js_dir), name="js")

    for route, filename in _PAGES.items():
        page_path = FRONTEND_DIR / filename
        if not page_path.exists():
            continue

        def _serve(path: Path = page_path):
            return FileResponse(path)

        app.get(route, include_in_schema=False)(_serve)
