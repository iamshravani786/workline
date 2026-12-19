import os
import shutil
import sys
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# On Vercel's read-only serverless filesystem, copy the pre-seeded SQLite DB to /tmp
if not os.getenv("DATABASE_URL"):
    source_db = BACKEND_DIR / "workline_clean.db"
    if not source_db.exists():
        source_db = BACKEND_DIR / "workline.db"
    tmp_db = Path("/tmp/workline.db")
    if source_db.exists() and not tmp_db.exists():
        shutil.copy2(source_db, tmp_db)
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp_db.as_posix()}"

os.environ.setdefault("MOCK_TOOLS_MODE", "local_log")
os.environ.setdefault("MOCK_TOOLS_LOG_PATH", "/tmp/tools_log.jsonl")
os.environ.setdefault("CORS_ORIGINS", "*")

from app.main import app  # noqa: E402

DIST_DIR = ROOT_DIR / "frontend" / "dist"
NO_CACHE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
}
IMMUTABLE_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",
}

if DIST_DIR.exists():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/", include_in_schema=False)
    def serve_root():
        return FileResponse(str(DIST_DIR / "index.html"), headers=NO_CACHE_HEADERS)

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        # Never return index.html for missing API routes or hashed asset files
        if full_path.startswith("api/") or full_path.startswith("assets/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (DIST_DIR / full_path).resolve()
        if str(candidate).startswith(str(DIST_DIR.resolve())) and candidate.is_file():
            return FileResponse(str(candidate), headers=IMMUTABLE_HEADERS if full_path.endswith((".js", ".css", ".woff2", ".png", ".svg")) else NO_CACHE_HEADERS)
        return FileResponse(str(DIST_DIR / "index.html"), headers=NO_CACHE_HEADERS)
