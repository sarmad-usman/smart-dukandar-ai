"""Single-origin entry point for Hugging Face Spaces (and any one-container host).

    uvicorn app.serve:app --host 0.0.0.0 --port 7860

The existing API is mounted under /api, and the built frontend (frontend/dist) is served at /
with an index.html fallback so client-side routes such as /login or /counter work on refresh.
Set DUKANDAR_STATIC to point at another build folder.
"""
import os
import warnings
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles

from .db import connect, database_url, init_db
from .main import app as api

warnings.filterwarnings("ignore", category=DeprecationWarning)

HERE = Path(__file__).resolve().parent
_candidates = [os.environ.get("DUKANDAR_STATIC", ""), str(HERE.parent / "static"), str(HERE.parent.parent / "frontend" / "dist")]
STATIC = next((Path(p) for p in _candidates if p and (Path(p) / "index.html").is_file()), None)


def _init() -> None:
    # Starlette does not run startup handlers of a mounted sub-app, so create the tables here.
    from .main import _startup
    _startup()    # tables, model warm-up, worker-thread limit
    if not database_url():
        print("WARNING: DATABASE_URL is not set. Using SQLite; on Hugging Face free hardware the disk is wiped on every restart, "
              "so all shop data will be lost. Set DATABASE_URL (Supabase) in the Space secrets.", flush=True)


app = FastAPI(title="Smart Dukandar AI (single origin)", docs_url=None, redoc_url=None, openapi_url=None, on_startup=[_init])
app.mount("/api", api)

NO_CACHE = {"Cache-Control": "no-cache"}


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True, "frontend": STATIC is not None}


if STATIC is not None:
    index = STATIC / "index.html"

    @app.get("/sw.js", include_in_schema=False)
    def sw():
        return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={**NO_CACHE, "Service-Worker-Allowed": "/"})

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        target = (STATIC / path).resolve()
        if path and target.is_file() and STATIC.resolve() in target.parents:
            immutable = path.startswith("assets/")
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if immutable else NO_CACHE
            return FileResponse(target, headers=headers)
        if path.startswith("api/") or path.startswith("assets/") or "." in path.rsplit("/", 1)[-1]:
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(index, media_type="text/html", headers=NO_CACHE)
else:
    @app.get("/", include_in_schema=False)
    def no_frontend():
        return JSONResponse({"detail": "Frontend build not found. Run `npm run build` in frontend/ or set DUKANDAR_STATIC."}, status_code=503)
