# RSVP Platform

A self-hostable web app for managing event RSVPs. Admins register an account, create events, and get a shareable link to send guests via WhatsApp. Guests click the link and submit their attendance in seconds.

Anyone can clone this repo and run their own independent instance — on their PC, their own Railway account, or any other host. **Each instance is fully isolated**: its own database, its own admin accounts, its own events. There is no connection between instances.

---

## How It Works

**For admins:**
1. Register an account at `/register`
2. Create an event (give it a name, optional date, optional invitation image)
3. Copy the generated RSVP link and share it via WhatsApp
4. Watch RSVPs come in at your event's dashboard page
5. Export a CSV spreadsheet any time

**For guests:**
- Click the link, enter their name, choose attending / not attending
- If attending, enter the number of guests under their name (including themselves)
- Done

---

## Tech Stack

- **Python + FastAPI** — backend and routing
- **PostgreSQL** — stores admins, events, and RSVPs
- **Jinja2** — HTML templates served directly by FastAPI (no separate frontend)
- **Tailwind CSS** (CDN) — styling, no build step needed
- **Starlette SessionMiddleware + bcrypt** — secure admin authentication
- **Railway** — recommended free cloud hosting

---

## Project Structure

```
rsvp/
├── main.py                  # Entire backend: all routes, DB models, auth, image handling
├── templates/
│   ├── login.html           # Admin login page
│   ├── register.html        # Admin registration page
│   ├── dashboard.html       # Admin's list of events
│   ├── event_form.html      # Create / edit an event (title, date, image upload)
│   ├── event_detail.html    # RSVPs table for one event
│   ├── rsvp.html            # Guest-facing RSVP form (public)
│   └── thankyou.html        # Shown to guests after submitting
├── requirements.txt
├── Procfile                 # Tells Railway how to start the app
├── .gitignore
└── .env                     # Local dev secrets — never commit this file
```

---

## Local Setup (for development and testing)

### 1. Prerequisites

- Python 3.10 or newer
- A local PostgreSQL database — see options below

#### Local PostgreSQL options

**Option A — Docker Desktop** (default in this guide)

The quickest way to get PostgreSQL running locally. Download from [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop).

> **Windows / PowerShell note:** Docker Desktop must be open and fully started (the whale icon in the system tray must stop animating) before running any `docker` command. Do NOT use the multi-line backslash `\` syntax in PowerShell — use the single-line command shown in Step 5 below.

> **Licensing note:** Docker Desktop is free for personal use, students, and small businesses (under 250 employees **and** under $10M annual revenue). If your organisation exceeds either of those thresholds, a paid subscription is required (~$5/month per developer). This only affects the local development tool — it has no impact on the deployed app or anyone else who clones this repo.

**Option B — Install PostgreSQL directly on Windows** (free, no restrictions)

Download the Windows installer from [postgresql.org/download/windows](https://www.postgresql.org/download/windows/). It installs PostgreSQL as a background Windows service and includes **pgAdmin**, a GUI for browsing and querying your tables. No licensing concerns, ever. Use `postgresql://postgres:<your-password>@localhost:5432/rsvp_dev` as your `DATABASE_URL`.

**Option C — Podman Desktop** (free, no restrictions, Docker-compatible)

A fully open-source drop-in replacement for Docker Desktop. Available at [podman-desktop.io](https://podman-desktop.io). All `docker` commands in this guide work identically with Podman.

**Option D — WSL2 + Docker Engine** (free, no restrictions)

Docker's paid licensing covers only the Desktop GUI — the underlying Docker Engine is open-source and always free. Install WSL2 (built into Windows 11) and Docker Engine inside it. More technical setup, but zero licensing concerns.

**Option E — Free hosted database (no local install needed)**

Create a free PostgreSQL instance on [supabase.com](https://supabase.com) (500MB, free forever). Copy the connection string into your `.env` as `DATABASE_URL`. No local database software required.

---

### 2. Clone / open the project

```
cd path/to/rsvp
```

### 3. Create a Python virtual environment

```
python -m venv .venv
```

Activate it:
- **Windows:** `.venv\Scripts\activate`
- **Mac/Linux:** `source .venv/bin/activate`

### 4. Install dependencies

```
pip install -r requirements.txt
```

### 5. Start a local PostgreSQL database

**If using Docker Desktop or Podman (Options A, C, D) — run this single line in PowerShell or terminal:**

```
docker run --name rsvp-db -e POSTGRES_PASSWORD=password -e POSTGRES_DB=rsvp_dev -p 5432:5432 -d postgres:15
```

**If using a direct PostgreSQL install (Option B):** create a database named `rsvp_dev` in pgAdmin, or run:
```
psql -U postgres -c "CREATE DATABASE rsvp_dev;"
```

**If using Supabase (Option E):** skip this step — use your Supabase connection string in the next step.

### 6. Create a `.env` file

A `.env` file is a plain text file with no extension — the full filename is just `.env`. It holds secret configuration values that the app reads at startup. It must be created in the `rsvp/` project root folder (the same folder as `main.py`).

**Easiest method — VS Code terminal (recommended):**

With your terminal open inside the `rsvp` folder, run this command. It creates the file and writes both lines into it in one go:

```
[System.IO.File]::WriteAllText("$PWD/.env", "DATABASE_URL=postgresql://postgres:password@localhost:5432/rsvp_dev`nSECRET_KEY=any-random-string-for-local-dev`n")
```

> **Why this command instead of `Out-File`?** PowerShell's `Out-File -Encoding utf8` silently adds an invisible BOM character at the start of the file. This causes `python-dotenv` to misread the variable name and the app fails to start even though the file looks correct. The `.NET` method above writes UTF-8 without BOM on all PowerShell versions.

Then open `.env` in VS Code to verify it looks correct (it should appear in the file explorer on the left). The status bar at the bottom-right should show **UTF-8**, not "UTF-8 with BOM".

**Alternative — Notepad:**

1. Open Notepad
2. Paste the contents below into it
3. Click **File → Save As**
4. Navigate to the `rsvp/` folder
5. Change **Save as type** to **All Files (\*.\*)**
6. Type `.env` as the filename (with the dot, no extension)
7. Click Save

The file contents to paste:

```
DATABASE_URL=postgresql://postgres:password@localhost:5432/rsvp_dev
SECRET_KEY=any-random-string-for-local-dev
```

- `DATABASE_URL` — connection string for your local database
- `SECRET_KEY` — used to sign session cookies; can be any string locally, but must be a strong random value in production

### 7. Run the app

```
uvicorn main:app --reload --port 8000
```

The database tables are created automatically on first startup.

### 8. Test it

| URL | What it is |
|-----|------------|
| http://localhost:8000/register | Create your admin account |
| http://localhost:8000/dashboard | Your events dashboard |
| http://localhost:8000/events/new | Create a test event |
| http://localhost:8000/rsvp/{slug} | The guest RSVP form |

---

## Deploying to Railway (free cloud hosting)

Deploying makes the app available 24/7 without your PC needing to be on. Each person who wants their own independent RSVP platform should deploy their own Railway instance from their own GitHub fork.

### Step 1 — Push code to GitHub

```
git init
git add main.py requirements.txt Procfile templates/ .gitignore
git commit -m "Initial commit"
```

Create a new repository on github.com, then:

```
git remote add origin https://github.com/your-username/rsvp.git
git push -u origin main
```

Do **not** commit your `.env` file — it is already excluded by `.gitignore`.

### Step 2 — Create a Railway project

1. Go to [railway.app](https://railway.app) and sign up for a free account
2. Click **New Project** → **Deploy from GitHub repo**
3. Authorize Railway to access your GitHub and select the `rsvp` repository
4. Railway detects `requirements.txt` and `Procfile` automatically

### Step 3 — Add a PostgreSQL database

1. Inside the Railway project, click **+ New**
2. Select **Database** → **Add PostgreSQL**
3. Railway creates the database and automatically injects `DATABASE_URL` into your app — no further configuration needed

### Step 4 — Set environment variables

In the Railway dashboard, click on your **app service** (not the database), go to **Variables**, and add:

| Variable     | Value |
|--------------|-------|
| `SECRET_KEY` | A long random string — generate one with: `python -c "import secrets; print(secrets.token_hex(32))"` |

Do **not** add `DATABASE_URL` manually — Railway injects it automatically from the PostgreSQL plugin.

### Step 5 — Get your public URL

1. In your app service → **Settings** → **Networking** → click **Generate Domain**
2. You'll get a URL like `https://rsvp-production-xxxx.railway.app`

### Step 6 — Create your admin account

Visit `https://your-domain.railway.app/register` and create your first admin account.

### Step 7 — Create an event and share the link

1. Go to your dashboard → **New Event**
2. Fill in the event title, date, and optionally upload an invitation image
3. Copy the RSVP link from the dashboard → share it via WhatsApp

Every time you push to the `main` branch on GitHub, Railway redeploys automatically.

---

## Using the Admin Dashboard

### Logging in

Visit `your-url/login`. Use the username and password you created at `/register`.

### Dashboard

Shows all your events with:
- Total guests attending (sum of guest counts for all yes RSVPs)
- A copyable RSVP link for each event
- Quick links to view or edit each event

### Event detail page

- **RSVP link** — shown at the top; click Copy to copy it
- **Summary cards** — total attending, total RSVPs received, total not attending
- **RSVPs table** — name, attending status, guest count, submission time
- **Export CSV** — downloads a spreadsheet you can open in Excel or Google Sheets

### Creating and editing events

On the **New Event** / **Edit Event** page you can set:
- **Event title** (required) — displayed at the top of the guest RSVP form
- **Event date** (optional) — shown under the title
- **Invitation image** (optional) — upload a JPEG, PNG, or WebP file up to 2 MB; displayed at the top of the RSVP form above the title. The image is stored directly in the database — no external hosting needed.

The event's RSVP link slug is auto-generated when the event is created and cannot be changed afterwards (changing it would break links already shared with guests).

### Deleting an event

Go to **Edit Event** → scroll to the **Danger zone** section. Deleting an event permanently removes it and all its RSVPs.

---

## Customising the Guest RSVP Page

### Translating to Hebrew (or any language)

The guest-facing templates (`templates/rsvp.html` and `templates/thankyou.html`) already have `<html lang="he" dir="rtl">` set — Hebrew text will render and align correctly right away. All user-facing strings have `<!-- HEBREW: ... -->` comments marking exactly where to make replacements. Search for `HEBREW:` in those files to find every string.

### Changing the visual style

All styling uses [Tailwind CSS](https://tailwindcss.com) utility classes inline in the HTML. The primary colour is rose — search for `rose` in the template files to find and replace it.

---

## Notes

- The database tables are created automatically on first startup — no manual SQL needed
- Image data is stored as binary in PostgreSQL — no external storage service required
- Guests who RSVP "No" are stored with a `NULL` guest count
- If a guest submits the form twice, both entries are saved — you can deduplicate manually in the CSV
- The session cookie is signed with `SECRET_KEY` — keep this value secret and consistent (changing it logs everyone out)
