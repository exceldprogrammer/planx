# planx build-along

A plain-words guide to what we built and why, one step at a time.

## Step 1: Foundations

### The big picture

planx has two halves that run as **one server**:

- **The backend** (`backend/`, Python + FastAPI) is the brain. It stores users and, later, goals, tasks and streaks
  in a database, and it answers requests from the app at addresses that start with `/api`.
- **The frontend** (`frontend/`, React) is what people see and tap. It's built into plain files that the
  backend hands out to the browser.

Serving both from one address is a deliberate money and security choice. It means one free server instead of
two, and the login cookie stays "first-party", which phones (especially iPhones) handle far more reliably than
cookies shared between two sites.

### The database

- Locally we use **SQLite**, a database that is just a file (`backend/planx.db`). No setup needed.
- In production we'll use **Postgres** on Neon's free tier. The code doesn't change; only the
  `PLANX_DATABASE_URL` setting does.
- `backend/app/models.py` describes the tables. Right now there are two: `users` and `auth_sessions`
  (one row per logged-in device).
- **Migrations** (`backend/migrations/`, run by Alembic) are the history of changes to those tables.
  When we add goals and streaks in step 2, we add a migration and run `alembic upgrade head`, and every
  database (yours and production) gets the same change safely, without losing data.
- Each user has a **time zone**, picked up from their phone at sign-up. That matters for streaks: "today"
  must end at the user's midnight in Lagos, not the server's midnight somewhere else.

### Accounts and security

What happens when someone signs up or logs in:

1. The password is turned into an **Argon2 hash**, a one-way scramble that's deliberately slow to compute.
   We never store the password itself, so even if the database leaked, passwords wouldn't.
2. The server creates a random **session token** (256 bits) and puts it in a cookie that is:
   - `HttpOnly`: JavaScript can't read it, so a malicious script can't steal it.
   - `Secure` in production: only sent over HTTPS.
   - `SameSite=Lax`: not sent when another website tries to submit a form to planx.
3. The database keeps only a **hash of the token**, so a leaked database can't be used to log in as anyone.
   Logging out deletes the session on the server too, not just in the browser.

Other protections already in place:

- **Rate limits** on login (10 tries per 15 minutes per network and email, 20 per email overall) and sign-up,
  so bots can't guess passwords.
- **The same error message** for a wrong email and a wrong password, so nobody can test which emails have accounts.
- **Origin check**: any request that changes data must come from planx's own site. This blocks
  "cross-site request forgery", where a bad website tries to act as you.
- **Security headers** on every response (no embedding planx in other sites, a strict content policy that only
  lets planx's own scripts run, and HTTPS-only in production).
- **Secrets live in environment variables**, never in code. `.env` is in `.gitignore` so it can't be pushed
  to GitHub by accident.
- The API docs page (`/api/docs`) is handy locally and switched off in production.

The tests in `backend/tests/test_auth.py` check each of these, so a later change can't quietly break them.

### The app (frontend)

- **React** builds the screens, **Vite** is the fast build tool, and **Tailwind** styles them with short class names.
- **Theme tokens**: every colour lives once in `frontend/src/index.css`, copied from the planx design, as
  variables like `--accent` and `--streak`, with a dark and a light set. Screens only use names such as
  `bg-surface` or `text-streak-text`, never raw colours. So a new palette or a tweak to light mode is a change to
  one file. The app follows the phone's light or dark setting, and the toggle on the Today screen remembers a choice.
- **Installable (PWA)**: the web manifest and icons let people "Add to Home Screen" so planx opens full-screen
  like a normal app, and a service worker keeps the app's files cached so it opens fast. Personal data from `/api`
  is never cached on the device.
- Screens so far: Welcome, Sign up, Log in, and a placeholder Today screen with your name, a streak card at 0, a
  theme toggle and Log out. Today gets real content in step 2.

### Deployment (ready, not live yet)

- The `Dockerfile` builds the app and API into one small container, run as a non-root user, which applies
  database migrations on start.
- `render.yaml` describes a free Render web service. The database URL is entered in Render's dashboard, never in GitHub.
- We'll put it live in step 4. Free tiers to expect: Render (the free server sleeps after 15 minutes idle, so the
  first visit after a break takes about 30 seconds; the $7/month plan removes this once you have users) and Neon
  Postgres (free up to 0.5 GB, plenty for thousands of users).

### Built for growth

- The server keeps no state of its own (sessions are in the database), so we can run more copies when traffic grows.
- The one exception is the rate limiter, which counts in memory. When we run more than one server, we swap it for
  Redis (Upstash has a free tier). That's a few lines in `backend/app/ratelimit.py`.

### Coming next (step 2)

Goals and the AI coach: you describe your goals, Claude turns them into daily tasks, you tick them off, and streaks
and restores (1 a month free, 5 for Pro) start working. That step needs a Claude API key.
