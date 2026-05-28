# RSVP Platform — Project Context

This file exists to give a Claude instance in a fresh session full context about this project without needing to re-explore everything from scratch.

---

## What This Project Is

A self-hostable web application for managing event RSVPs. The original use case is a wedding — the admin creates an event, gets a shareable link, sends it via WhatsApp, and guests click it to RSVP. The system is designed to be generic enough for any event type.

**Key design principle:** Anyone can clone the repo from GitHub and run their own completely independent instance. Each instance has its own database, its own admin accounts, its own events. There is zero connection between instances running on different machines.

---

## Goals

1. Simple for guests — one URL, one form, done on mobile in under a minute
2. Simple for admins — register, create event, copy link, watch RSVPs arrive
3. Self-contained — no external services required (image stored in DB, no S3/Cloudinary)
4. Free to run — Railway free tier for hosting, Railway PostgreSQL for the database
5. Publishable on GitHub — anyone can fork and run their own copy

---

## Architecture

| Layer | Choice | Why |
|-------|--------|-----|
| Backend | Python + FastAPI | Simple, readable, fast enough |
| Database | PostgreSQL | Via Railway plugin (auto-injects DATABASE_URL) |
| ORM | SQLAlchemy (sync) | Straightforward, no async complexity needed |
| Templates | Jinja2 served by FastAPI | No separate frontend, no build step |
| Styling | Tailwind CSS CDN | No build step, mobile-first, easy to customise |
| Auth | Starlette SessionMiddleware + bcrypt | Cookie-based sessions, passwords hashed with bcrypt |
| Image storage | BYTEA column in PostgreSQL | Self-contained, no external storage service |
| Hosting | Railway | Free tier, no cold starts (unlike Render free tier) |

---

## Current Implementation State

**Fully implemented and working:**
- Admin registration and login (bcrypt passwords, session cookies)
- Multi-event management per admin (create, edit, delete)
- Per-event invitation image upload (JPEG/PNG/WebP, max 2MB, stored in DB as BYTEA)
- Auto-generated URL slug for each event (e.g. `/rsvp/xK9mP2`)
- Guest RSVP form with Hebrew validation error message
- Admin event detail page (RSVPs table, summary cards, RSVP link, CSV export)
- Admin dashboard (all events list with copyable RSVP links)
- Ownership enforcement (admins can only see/edit their own events)

**Deliberately left as placeholders (for later UI design session):**
- All guest-facing UI text is in English with `<!-- HEBREW: ... -->` comments marking where Hebrew goes
- `<html lang="he" dir="rtl">` is already set on guest pages — Hebrew will render correctly once text is swapped
- The invitation image slot is implemented and working; the admin just needs to upload an image via the event edit page

**Not yet built:**
- Nothing critical is missing for the core use case

---

## File Structure

```
rsvp/
├── main.py                  # The entire backend — all routes, DB models, auth, image handling
├── templates/
│   ├── login.html           # Admin login (English, no RTL needed)
│   ├── register.html        # Admin registration
│   ├── dashboard.html       # Admin's list of all their events
│   ├── event_form.html      # Create / edit event (title, date, image upload, delete danger zone)
│   ├── event_detail.html    # RSVPs table for one event + summary cards + CSV export
│   ├── rsvp.html            # Public guest RSVP form (RTL, Hebrew placeholders)
│   └── thankyou.html        # Post-submission confirmation (RTL, Hebrew placeholders)
├── requirements.txt
├── Procfile                 # Railway: web: uvicorn main:app --host 0.0.0.0 --port $PORT
├── .gitignore               # Excludes .env, .venv/, __pycache__/
├── .env                     # Local dev only — never committed
├── README.md                # Full setup, deployment, and usage guide
└── CONTEXT.md               # This file
```

---

## Database Schema

Three tables. All created automatically by SQLAlchemy on first startup.

```sql
admins (
  id            SERIAL PRIMARY KEY,
  username      VARCHAR(100) UNIQUE NOT NULL,
  password_hash VARCHAR      NOT NULL,       -- bcrypt hash
  created_at    TIMESTAMP    DEFAULT NOW()
)

events (
  id                   SERIAL  PRIMARY KEY,
  admin_id             INTEGER REFERENCES admins(id)  ON DELETE CASCADE,
  slug                 VARCHAR(20) UNIQUE NOT NULL,    -- auto-generated, used in RSVP URL
  title                VARCHAR(255) NOT NULL,           -- shown on guest form
  event_date           VARCHAR(100),                   -- free-form string, optional
  image_data           BYTEA,                           -- NULL if no image uploaded
  image_content_type   VARCHAR(50),                    -- e.g. "image/jpeg"
  created_at           TIMESTAMP DEFAULT NOW()
)

rsvps (
  id           SERIAL  PRIMARY KEY,
  event_id     INTEGER REFERENCES events(id) ON DELETE CASCADE,
  name         VARCHAR NOT NULL,
  attending    BOOLEAN NOT NULL,
  guest_count  INTEGER,     -- NULL when attending=False; >=1 when attending=True
                             -- represents total guests under this name (including the respondent)
  submitted_at TIMESTAMP DEFAULT NOW()
)
```

---

## Route Table

| Method | Path                            | Auth    | Description |
|--------|---------------------------------|---------|-------------|
| GET    | `/`                             | —       | Redirect → `/dashboard` or `/login` |
| GET    | `/login`                        | —       | Login form |
| POST   | `/login`                        | —       | Authenticate, set session |
| GET    | `/register`                     | —       | Registration form |
| POST   | `/register`                     | —       | Create account, auto-login |
| GET    | `/logout`                       | Session | Clear session |
| GET    | `/dashboard`                    | Session | Admin's events list |
| GET    | `/events/new`                   | Session | Create-event form |
| POST   | `/events/new`                   | Session | Save new event + image |
| GET    | `/events/{id}`                  | Session | RSVPs for this event (must own it) |
| GET    | `/events/{id}/edit`             | Session | Edit event form |
| POST   | `/events/{id}/edit`             | Session | Save changes + optional new image |
| POST   | `/events/{id}/delete`           | Session | Delete event + all its RSVPs |
| GET    | `/events/{id}/export.csv`       | Session | Download CSV of RSVPs |
| GET    | `/events/{id}/image`            | Public  | Serve the event's uploaded image |
| GET    | `/rsvp/{slug}`                  | Public  | Guest RSVP form |
| POST   | `/rsvp/{slug}`                  | Public  | Submit RSVP |

---

## Environment Variables

| Variable       | Where | Description |
|----------------|-------|-------------|
| `DATABASE_URL` | Auto-injected by Railway PostgreSQL plugin | PostgreSQL connection string |
| `SECRET_KEY`   | Set manually in Railway Variables | Signs session cookies — must be a long random hex string |

Local `.env` example:
```
DATABASE_URL=postgresql://postgres:password@localhost:5432/rsvp_dev
SECRET_KEY=any-string-is-fine-locally
```

Generate a production SECRET_KEY: `python -c "import secrets; print(secrets.token_hex(32))"`

**Note:** Railway injects `DATABASE_URL` starting with `postgres://`. SQLAlchemy 1.4+ requires `postgresql://`. `main.py` already handles this with a string prefix replacement at startup.

---

## Key Implementation Details

### Auth pattern
Session-based (not JWT, not HTTP Basic). `request.session["admin_id"]` is set on login. Every protected route calls `get_current_admin(request, db)` inline and does `return _redirect("/login")` if it returns None. No FastAPI `Depends` magic for auth — intentionally kept explicit.

### Ownership enforcement
Every admin route that touches an event calls `_get_owned_event(event_id, admin, db)` which returns 404 (not 403) if the event doesn't exist or belongs to a different admin. 404 is intentional — it doesn't reveal whether the event exists.

### Image handling
- Uploaded in the `POST /events/new` and `POST /events/{id}/edit` handlers via `UploadFile`
- Validated for content-type (`image/jpeg`, `image/png`, `image/webp`) and size (max 2MB)
- Stored as `BYTEA` in the `events` table
- Served by `GET /events/{id}/image` with the stored `image_content_type` as the response media type
- On edit: if no new file is uploaded and "remove image" is not checked, the existing image is preserved untouched
- Templates check `{% if event.image_data %}` before rendering the `<img>` tag

### Guest count semantics
`guest_count` = total people arriving under this name, **including the respondent**. So someone coming alone submits `1`, someone bringing 3 others submits `4`. This is different from the original "extra guests" design which excluded the respondent. The validation enforces `guest_count >= 1` when `attending=True`. Stored as `NULL` (not 0) when `attending=False`.

### RSVP validation (two layers)
1. **Client-side JS** in `rsvp.html` — intercepts form submit, shows the Hebrew error span, prevents submission if guest_count is missing or < 1
2. **Server-side** in `POST /rsvp/{slug}` — same check, returns the form with `error=` context variable and prefills name/attending on failure

### Slug generation
`secrets.token_urlsafe(6)` produces ~8 URL-safe characters. Collision is checked against the DB in a while loop (practically never collides at small scale).

### Environment variable validation
`_require_env(name)` is a helper defined near the top of `main.py` (just after `load_dotenv()`). It replaces bare `os.environ["KEY"]` calls. If a variable is missing it raises a `RuntimeError` with a human-readable message explaining what file to create, what it should contain, and how to fix the UTF-8 BOM issue if the file exists but isn't being read. Used for both `DATABASE_URL` and `SECRET_KEY`.

---

## UI / Design Conventions

### Admin pages (`dashboard.html`, `event_form.html`, `event_detail.html`, `login.html`, `register.html`)
- English only, left-to-right
- Rose colour scheme for primary actions (`bg-rose-600`, `text-rose-700`)
- Gray/neutral for secondary actions
- Tailwind CSS, no custom classes
- Top nav bar with "RSVP Platform" logo and sign-out link

### Guest pages (`rsvp.html`, `thankyou.html`)
- `<html lang="he" dir="rtl">` — RTL layout already active
- Rose/cream palette matching admin pages
- All static strings currently in English with `<!-- HEBREW: ... -->` comments
- Searching for `HEBREW:` in these two files finds every string that needs translating
- Invitation image renders above the event title if `event.image_data` is truthy

---

## Local Dev Workflow

1. Open Docker Desktop, wait for it to start (whale icon stops animating)
2. Start the DB: `docker start rsvp-db` (first time: use the `docker run` command from README)
3. Activate venv: `.venv\Scripts\activate`
4. Run server: `uvicorn main:app --reload --port 8000`
5. When done: `Ctrl+C` → `docker stop rsvp-db` → close Docker Desktop

---

## Deployment (Railway)

1. Push to GitHub (`main` branch)
2. Railway auto-redeploys on every push
3. Environment variables set in Railway dashboard: only `SECRET_KEY` (DATABASE_URL is auto-injected)
4. First-time setup: visit `/register` on the live URL to create the first admin account

---

## Known Gotchas

- **`postgres://` vs `postgresql://`**: Railway provides the former; SQLAlchemy requires the latter. Already handled in `main.py` startup.
- **`python-multipart` is required** for FastAPI to parse any `Form()` or `UploadFile` field. It's in `requirements.txt` — removing it breaks all form submissions silently with a 422 error.
- **`itsdangerous` must be in `requirements.txt`**: Used internally by `SessionMiddleware`. Missing it causes a startup crash.
- **Jinja2 must stay pinned to `==3.1.2`**: Jinja2 3.1.4+ introduced a bug where the template globals dict is included directly in the LRU cache key tuple, making it unhashable. This causes a 500 Internal Server Error on every page load. Python 3.14 surfaces this with a clear `TypeError: cannot use 'tuple' as a dict key (unhashable type: 'dict')`; earlier Python versions crash the same way with a less obvious message. `requirements.txt` already pins `jinja2==3.1.2`. Do not upgrade Jinja2 without verifying the cache key bug is fixed upstream.
- **UTF-8 BOM in `.env` files**: PowerShell's `Out-File -Encoding utf8` silently adds a BOM character, causing `python-dotenv` to read the first variable as `<BOM>DATABASE_URL` instead of `DATABASE_URL`. The README's creation command was updated to use `[System.IO.File]::WriteAllText()` which writes without BOM. If the app fails with `KeyError: 'DATABASE_URL'` despite the file existing, open it in VS Code and check the bottom-right status bar — "UTF-8 with BOM" means the file is corrupted; click it → "Save with Encoding" → "UTF-8".
- **PowerShell line continuation**: The `\` bash syntax for multi-line commands doesn't work in PowerShell. Always use single-line `docker` commands on Windows.
- **Changing `SECRET_KEY`** in production logs out all current sessions immediately.
- **Duplicate RSVPs**: The system does not prevent a guest from submitting twice. Deduplication is manual (via the CSV export).
