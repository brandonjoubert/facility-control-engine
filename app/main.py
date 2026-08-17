import uuid
import threading
from fastapi import FastAPI, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from typing import List, Optional
import os

from app.database import get_db, engine, SessionLocal
from app import models
from app.generator import get_or_generate_control_model, get_or_create_facility_type, normalize_slug
from app.schemas import FacilityTypeResponse

# In-memory store for async generation progress
_generation_tasks: dict = {}

# Create tables if they don't exist (for quick start; use alembic in prod)
models.Base.metadata.create_all(bind=engine)

# Seed some example facility types on startup (they will generate full models on first query)
def seed_examples():
    db = SessionLocal()
    examples = ["Warehouse", "Office Building", "Data Centre", "Hospital", "Manufacturing Plant", "Retail Centre"]
    for name in examples:
        slug = name.lower().replace(" ", "-")
        if not db.query(models.FacilityType).filter(models.FacilityType.slug == slug).first():
            db.add(models.FacilityType(name=name, slug=slug))
    db.commit()
    db.close()

seed_examples()

app = FastAPI(title="Facility Control Engine", version="0.1.0")

templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: Session = Depends(get_db)):
    """Main web UI"""
    known_facilities = db.query(models.FacilityType).order_by(models.FacilityType.name).all()
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "known_facilities": known_facilities,
            "llm_mode": os.environ.get("LLM_MODE", "mock")
        }
    )


@app.get("/api/facility-types", response_model=List[FacilityTypeResponse])
def list_facility_types(db: Session = Depends(get_db)):
    return db.query(models.FacilityType).order_by(models.FacilityType.name).all()


@app.post("/api/query")
async def query_facility(request: Request, db: Session = Depends(get_db)):
    """
    Main endpoint:
    - Accepts facility type name (from select, typed or new)
    - Checks DB or generates via LLM + saves
    - Returns full evidence-based model
    """
    form = await request.form()
    facility_name = form.get("facility_name", "").strip()

    if not facility_name:
        raise HTTPException(400, "Facility type is required")

    try:
        model = get_or_generate_control_model(db, facility_name)
        return model
    except Exception as e:
        raise HTTPException(500, detail=f"Error generating control model: {str(e)}")


# Optional: dedicated HTML render endpoint for nicer HTMX if desired
@app.post("/api/query-html", response_class=HTMLResponse)
async def query_facility_html(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    facility_name = form.get("facility_name", "").strip()
    if not facility_name:
        return "<div class='text-red-400'>Facility type required</div>"

    model = get_or_generate_control_model(db, facility_name)
    return templates.TemplateResponse(
        request,
        "partials/results.html",
        {"model": model}
    )


@app.post("/api/query-async", response_class=HTMLResponse)
async def query_facility_async(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    facility_name = form.get("facility_name", "").strip()
    if not facility_name:
        return "<div class='text-red-400'>Facility type required</div>"

    task_id = str(uuid.uuid4())
    _generation_tasks[task_id] = {"status": "running", "progress": 0, "message": "Starting...", "result": None, "error": None}

    def run_generation():
        try:
            from app.database import SessionLocal as DbSession
            task_db = DbSession()
            try:
                def cb(msg: str, pct: int):
                    _generation_tasks[task_id]["message"] = msg
                    _generation_tasks[task_id]["progress"] = pct
                model = get_or_generate_control_model(task_db, facility_name, progress_callback=cb)
                _generation_tasks[task_id]["result"] = model
                _generation_tasks[task_id]["status"] = "done"
                _generation_tasks[task_id]["progress"] = 100
                _generation_tasks[task_id]["message"] = "Complete"
            finally:
                task_db.close()
        except Exception as e:
            _generation_tasks[task_id]["status"] = "error"
            _generation_tasks[task_id]["message"] = str(e)
            _generation_tasks[task_id]["error"] = str(e)
            import traceback
            traceback.print_exc()

    thread = threading.Thread(target=run_generation, daemon=True)
    thread.start()

    return templates.TemplateResponse(
        request,
        "partials/progress_poll.html",
        {"task_id": task_id}
    )


@app.get("/api/progress/{task_id}", response_class=HTMLResponse)
async def get_progress(task_id: str, request: Request):
    task = _generation_tasks.get(task_id)
    if not task:
        return templates.TemplateResponse(
            request,
            "partials/progress_poll.html",
            {"task_id": task_id, "error": "Task not found"}
        )

    if task["status"] == "running":
        return templates.TemplateResponse(
            request,
            "partials/progress_poll.html",
            {
                "task_id": task_id,
                "progress": task.get("progress", 0),
                "message": task.get("message", "Working..."),
            }
        )

    if task["status"] == "done" and task["result"]:
        return templates.TemplateResponse(
            request,
            "partials/results.html",
            {"model": task["result"]}
        )

    if task["status"] == "error":
        error_msg = task.get("error", "Unknown error")
        return f"<div class='p-6 bg-red-900/30 border border-red-700 rounded-xl text-red-300'><strong>Error:</strong> {error_msg}</div>"

    # Cleanup old tasks
    _generation_tasks.pop(task_id, None)
    return "<div>Task completed but no result available</div>"


@app.post("/api/add-facility-type")
def add_facility_type(name: str, db: Session = Depends(get_db)):
    """Explicit endpoint to register a brand new facility type (will trigger generation on first query)"""
    if not name or len(name) < 2:
        raise HTTPException(400, "Name too short")
    ft = get_or_create_facility_type(db, name)
    return {"id": ft.id, "name": ft.name, "slug": ft.slug, "message": "Facility type registered. Query it to generate the model."}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
