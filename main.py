import os
import csv
import io
import secrets
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Form, Depends, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, Response, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, LargeBinary, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from starlette.middleware.sessions import SessionMiddleware
from passlib.context import CryptContext

load_dotenv()


def _require_env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise RuntimeError(
            f"\n\n  Missing required environment variable: {name}\n\n"
            f"  The app needs a '.env' file in the project root folder\n"
            f"  (same folder as main.py) containing:\n\n"
            f"    DATABASE_URL=postgresql://postgres:password@localhost:5432/rsvp_dev\n"
            f"    SECRET_KEY=any-random-string\n\n"
            f"  If the file exists but this error still appears, open it in VS Code\n"
            f"  and check the bottom-right status bar. If it shows 'UTF-8 with BOM',\n"
            f"  click it, choose 'Save with Encoding', and select 'UTF-8' (no BOM).\n"
        )
    return val


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

DATABASE_URL = _require_env("DATABASE_URL")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class Admin(Base):
    __tablename__ = "admins"
    id            = Column(Integer, primary_key=True, index=True)
    username      = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at    = Column(DateTime, default=datetime.utcnow)


class Event(Base):
    __tablename__ = "events"
    id                 = Column(Integer, primary_key=True, index=True)
    admin_id           = Column(Integer, ForeignKey("admins.id", ondelete="CASCADE"), nullable=False)
    slug               = Column(String(20), unique=True, nullable=False)
    title              = Column(String(255), nullable=False)
    event_date         = Column(String(100))
    image_data         = Column(LargeBinary)
    image_content_type = Column(String(50))
    created_at         = Column(DateTime, default=datetime.utcnow)


class RSVP(Base):
    __tablename__ = "rsvps"
    id           = Column(Integer, primary_key=True, index=True)
    event_id     = Column(Integer, ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    name         = Column(String, nullable=False)
    attending    = Column(Boolean, nullable=False)
    guest_count  = Column(Integer)   # NULL when attending=False; >=1 when attending=True
    submitted_at = Column(DateTime, default=datetime.utcnow)


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key=_require_env("SECRET_KEY"))
templates = Jinja2Templates(directory="templates")

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def get_current_admin(request: Request, db: Session) -> Optional[Admin]:
    admin_id = request.session.get("admin_id")
    if not admin_id:
        return None
    return db.query(Admin).filter(Admin.id == admin_id).first()


def _redirect(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def _ctx(request: Request, **kwargs) -> dict:
    return {"request": request, **kwargs}


def _make_slug(db: Session) -> str:
    while True:
        slug = secrets.token_urlsafe(6)
        if not db.query(Event).filter(Event.slug == slug).first():
            return slug


# ---------------------------------------------------------------------------
# Root
# ---------------------------------------------------------------------------

@app.get("/")
def index(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    return _redirect("/dashboard" if admin else "/login")


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", _ctx(request))


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    admin = db.query(Admin).filter(Admin.username == username.strip()).first()
    if not admin or not pwd_context.verify(password, admin.password_hash):
        return templates.TemplateResponse(
            "login.html",
            _ctx(request, error="Invalid username or password", prefill_username=username),
        )
    request.session["admin_id"] = admin.id
    return _redirect("/dashboard")


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse("register.html", _ctx(request))


@app.post("/register", response_class=HTMLResponse)
def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    username = username.strip()
    if len(username) < 3:
        return templates.TemplateResponse(
            "register.html",
            _ctx(request, error="Username must be at least 3 characters", prefill_username=username),
        )
    if len(password) < 6:
        return templates.TemplateResponse(
            "register.html",
            _ctx(request, error="Password must be at least 6 characters", prefill_username=username),
        )
    if db.query(Admin).filter(Admin.username == username).first():
        return templates.TemplateResponse(
            "register.html",
            _ctx(request, error="Username already taken", prefill_username=username),
        )
    admin = Admin(username=username, password_hash=pwd_context.hash(password))
    db.add(admin)
    db.commit()
    db.refresh(admin)
    request.session["admin_id"] = admin.id
    return _redirect("/dashboard")


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return _redirect("/login")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")
    events = db.query(Event).filter(Event.admin_id == admin.id).order_by(Event.created_at.desc()).all()
    event_data = []
    for event in events:
        attending_rsvps = db.query(RSVP).filter(RSVP.event_id == event.id, RSVP.attending == True).all()
        total_guests = sum(r.guest_count for r in attending_rsvps if r.guest_count)
        event_data.append({"event": event, "total_guests": total_guests})
    base_url = str(request.base_url).rstrip("/")
    return templates.TemplateResponse("dashboard.html", _ctx(request, admin=admin, event_data=event_data, base_url=base_url))


# ---------------------------------------------------------------------------
# Event create / edit
# ---------------------------------------------------------------------------

@app.get("/events/new", response_class=HTMLResponse)
def new_event_page(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")
    return templates.TemplateResponse("event_form.html", _ctx(request, admin=admin, event=None))


@app.post("/events/new", response_class=HTMLResponse)
async def create_event(
    request: Request,
    title: str = Form(...),
    event_date: str = Form(default=""),
    image: UploadFile = File(default=None),
    db: Session = Depends(get_db),
):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")

    if not title.strip():
        return templates.TemplateResponse(
            "event_form.html",
            _ctx(request, admin=admin, event=None, error="Event title is required",
                 prefill_title=title, prefill_date=event_date),
        )

    image_data, image_content_type = await _process_image(image)
    if isinstance(image_data, str):  # error message returned
        return templates.TemplateResponse(
            "event_form.html",
            _ctx(request, admin=admin, event=None, error=image_data,
                 prefill_title=title, prefill_date=event_date),
        )

    event = Event(
        admin_id=admin.id,
        slug=_make_slug(db),
        title=title.strip(),
        event_date=event_date.strip() or None,
        image_data=image_data,
        image_content_type=image_content_type,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return _redirect(f"/events/{event.id}")


@app.get("/events/{event_id}/edit", response_class=HTMLResponse)
def edit_event_page(event_id: int, request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")
    event = _get_owned_event(event_id, admin, db)
    return templates.TemplateResponse("event_form.html", _ctx(request, admin=admin, event=event))


@app.post("/events/{event_id}/edit", response_class=HTMLResponse)
async def edit_event(
    event_id: int,
    request: Request,
    title: str = Form(...),
    event_date: str = Form(default=""),
    image: UploadFile = File(default=None),
    remove_image: str = Form(default=""),
    db: Session = Depends(get_db),
):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")
    event = _get_owned_event(event_id, admin, db)

    if not title.strip():
        return templates.TemplateResponse(
            "event_form.html",
            _ctx(request, admin=admin, event=event, error="Event title is required"),
        )

    event.title = title.strip()
    event.event_date = event_date.strip() or None

    if remove_image == "1":
        event.image_data = None
        event.image_content_type = None
    elif image and image.filename:
        image_data, image_content_type = await _process_image(image)
        if isinstance(image_data, str):  # error message
            return templates.TemplateResponse(
                "event_form.html",
                _ctx(request, admin=admin, event=event, error=image_data),
            )
        event.image_data = image_data
        event.image_content_type = image_content_type
    # No new image and not removing → keep existing image unchanged

    db.commit()
    return _redirect(f"/events/{event_id}")


# ---------------------------------------------------------------------------
# Event detail + actions
# ---------------------------------------------------------------------------

@app.get("/events/{event_id}", response_class=HTMLResponse)
def event_detail(event_id: int, request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")
    event = _get_owned_event(event_id, admin, db)
    rsvps = db.query(RSVP).filter(RSVP.event_id == event.id).order_by(RSVP.submitted_at.desc()).all()
    total_guests = sum(r.guest_count for r in rsvps if r.attending and r.guest_count)
    base_url = str(request.base_url).rstrip("/")
    return templates.TemplateResponse(
        "event_detail.html",
        _ctx(request, admin=admin, event=event, rsvps=rsvps, total_guests=total_guests, base_url=base_url),
    )


@app.post("/events/{event_id}/delete")
def delete_event(event_id: int, request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")
    event = _get_owned_event(event_id, admin, db)
    db.delete(event)
    db.commit()
    return _redirect("/dashboard")


@app.get("/events/{event_id}/export.csv")
def export_csv(event_id: int, request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request, db)
    if not admin:
        return _redirect("/login")
    event = _get_owned_event(event_id, admin, db)
    rsvps = db.query(RSVP).filter(RSVP.event_id == event.id).order_by(RSVP.submitted_at.asc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Name", "Attending", "Guest Count", "Submitted At (UTC)"])
    for r in rsvps:
        writer.writerow([
            r.id,
            r.name,
            "Yes" if r.attending else "No",
            r.guest_count if r.attending else "",
            r.submitted_at.strftime("%Y-%m-%d %H:%M:%S"),
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=rsvps-{event.slug}.csv"},
    )


@app.get("/events/{event_id}/image")
def serve_image(event_id: int, db: Session = Depends(get_db)):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event or not event.image_data:
        raise HTTPException(status_code=404)
    return Response(content=event.image_data, media_type=event.image_content_type)


# ---------------------------------------------------------------------------
# Guest RSVP routes
# ---------------------------------------------------------------------------

@app.get("/rsvp/{slug}", response_class=HTMLResponse)
def rsvp_form(slug: str, request: Request, db: Session = Depends(get_db)):
    event = db.query(Event).filter(Event.slug == slug).first()
    if not event:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse("rsvp.html", _ctx(request, event=event))


@app.post("/rsvp/{slug}", response_class=HTMLResponse)
def submit_rsvp(
    slug: str,
    request: Request,
    name: str = Form(...),
    attending: str = Form(...),
    guest_count: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
):
    event = db.query(Event).filter(Event.slug == slug).first()
    if not event:
        raise HTTPException(status_code=404)

    is_attending = attending.lower() == "yes"

    if is_attending and (guest_count is None or guest_count < 1):
        return templates.TemplateResponse(
            "rsvp.html",
            _ctx(request, event=event,
                 error="בבקשה הכנס מספר אורחים תקין",
                 prefill_name=name.strip(),
                 prefill_attending="yes"),
        )

    rsvp = RSVP(
        event_id=event.id,
        name=name.strip(),
        attending=is_attending,
        guest_count=guest_count if is_attending else None,
    )
    db.add(rsvp)
    db.commit()
    return templates.TemplateResponse("thankyou.html", _ctx(request, event=event, name=name.strip(), attending=is_attending))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_owned_event(event_id: int, admin: Admin, db: Session) -> Event:
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event or event.admin_id != admin.id:
        raise HTTPException(status_code=404)
    return event


async def _process_image(upload: UploadFile) -> tuple:
    """Read and validate an uploaded image. Returns (bytes, content_type) or (error_str, None)."""
    if not upload or not upload.filename:
        return None, None
    if upload.content_type not in ALLOWED_IMAGE_TYPES:
        return "Only JPEG, PNG, or WebP images are accepted", None
    content = await upload.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        return "Image must be under 2 MB", None
    return content, upload.content_type
