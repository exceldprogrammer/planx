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

## Step 2: The AI daily coach

### How a goal becomes daily tasks

1. On **Set my goal**, you type a goal ("Read 24 books"), pick how many days a week and how many minutes a day you
   can give it, and optionally add details.
2. planx asks the AI for a plan: the goal restated clearly, a success measure, and **4 phases** (for example
   Start, Build, Push, Finish) that split the time between today and 31 December. Each phase has 1 to 4 small
   recurring tasks with weekdays and a suggested time, starting easy and growing.
3. You see the plan first and can ask for another one. Nothing is saved until you tap **Looks good**.
4. The plan is saved as rows in the database: the goal, its phases, and each recurring task.

The AI is called **once per plan**, not every day. Each day's list is worked out from the saved plan for free.
That's what keeps planx cheap: one AI call per goal instead of one per user per day.

### Swappable AI providers

All the AI code lives in `backend/app/ai/`. Every provider returns exactly the same plan shape, so the rest of
the app doesn't care which one you use:

| Provider | Cost | When to use |
|---|---|---|
| **Gemini** (`gemini.py`) | Free tier, no card needed | Now, while planx is free to run |
| **Claude** (`claude.py`) | Paid, about a cent or two per plan | Once you have paying users. Better plans, and your users' data isn't used for training |
| **Offline** (`offline.py`) | Free, no AI | When no key is set. A simple generic plan so the app always works |

You choose with the `PLANX_AI_PROVIDER` setting (`auto`, `gemini`, `claude` or `offline`). On `auto`, planx uses
Gemini if a Gemini key is set, then Claude, and otherwise the offline planner.

Two safety nets:

- **The AI's answer is never trusted blindly.** It's checked against the plan shape and cleaned up: times
  outside 5 to 240 minutes are clamped, unknown weekdays are dropped, and long text is cut short.
- **Each person can make at most 5 plans a day** (30 on Pro), so one person can't burn through the free AI quota.

> Heads-up on Gemini's free tier: Google may use what's sent to it to improve its products. planx only sends the
> goal text and time choices, never names or emails. Switch to Claude or Gemini's paid tier once you earn money.

### Streaks and restores, the rules

- **A day counts** when every task planned for that day is ticked. Untick one and the day comes off again.
- **Rest days don't break the streak.** If your plan has nothing on a Tuesday, Tuesday is simply skipped.
- **"Today" is your own day**, based on the time zone your phone gave at sign-up.
- You can only tick **today's** tasks. There's no ticking last week's tasks to fake a streak.
- **Restores:** if you miss a day, the Today screen offers "Restore your N-day streak" for up to 7 days.
  Free accounts get 1 restore a month and Pro gets 5. The count resets on the 1st, in your time zone.
- **Goal limit:** free accounts have 1 active goal and Pro up to 20.

All these numbers are settings in `backend/app/config.py` (for example `PLANX_FREE_GOAL_LIMIT`), so you can change
the business model without touching code. The tests in `backend/tests/test_coach.py` check every rule above,
including restores, rest days, and that nobody can tick another person's tasks.

### The new screens

- **Today**: the streak card with this week's days, a done count, the restore button when it applies, and the
  task list. Tap a task to tick it.
- **Set a goal**: the questions above, then a preview of the full plan.
- **Plan**: every goal with its phases, the current phase marked "Now", and an option to remove a goal.
- **Settings**: your account, plan, time zone, light or dark mode, and log out.
- A **tab bar** at the bottom moves between Today, Plan and Settings.

### Getting your free Gemini key

1. Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with a Google account.
2. Click **Create API key**. No card is needed for the free tier.
3. Keep the key secret. Don't paste it in a chat, email or GitHub. Put it only in:
   - `backend/.env` on your computer, as `PLANX_GEMINI_API_KEY=your-key-here` (this file is never committed), and
   - later, the **Environment** settings of your Render service when we go live.
4. Restart the backend. New plans now come from Gemini. The plan preview says "simple starter plan" when the
   offline planner is being used instead.

## Step 3: Calendar and reminders

### Google sign-in

The sign-up and log-in screens now have **Continue with Google**. How it works, and why it's safe:

1. Tapping it sends you to Google's own sign-in page. planx never sees your Google password.
2. Google sends you back with a one-time code. planx swaps it, server to server, for your **verified** email.
3. A random "state" value, stored in a short-lived cookie, must match what Google sends back. That proves the
   sign-in started on planx and not from an attacker's link. **PKCE** adds a second secret, so a stolen code is useless.
4. If that email already has a planx account, the two are linked. Otherwise a new account is created, using your
   phone's time zone.

### Google Calendar

In **Settings → Google Calendar → Connect**, planx asks for one narrow permission, `calendar.app.created`: it can
create and manage **only its own "planx" calendar**, never read or change your other events.

- planx creates a calendar named "planx" and adds **one repeating event per task** (for example "Read 15 pages,
  Mon/Wed/Fri at 7:30 until the end of the phase"), with a pop-up reminder 10 minutes before. That's one call per
  task, not one per day, so it stays well inside Google's free limits.
- New goals are added automatically. Removed goals have their events deleted.
- The permission is stored as an **encrypted** refresh token (`backend/app/crypto.py`, keyed by `PLANX_SECRET_KEY`).
  **Disconnect** revokes it with Google and forgets it.

Calendar reminders are a free bonus: Google's own app pings people at each task's time.

### Push notifications and email

- **Push notifications** are free and unlimited. In **Settings → Notifications on this device**, the browser asks for
  permission, then the phone registers with planx using planx's public "VAPID" key. On iPhone this works once planx
  is added to the Home Screen (iOS 16.4 and later), and the screen explains that.
- Two reminders a day, at times each person can change:
  - **Morning plan** (08:00): "3 tasks today. First up: Read 15 pages."
  - **Evening streak check** (20:00): sent **only if tasks are left**. "Your 12-day streak is waiting. 1 task left today."
- **Email** (optional, Resend's free 3,000 emails a month): only the evening nudge, only for people who switch it on.
- Each reminder goes out **at most once a day**, and never more than 2 hours late.
- Phones that unsubscribed are cleaned up automatically.

### The free scheduler

Free servers go to sleep when nobody's using them, so planx can't keep its own alarm clock. Instead,
`.github/workflows/reminders.yml` runs on GitHub **every 30 minutes**. It wakes planx and calls
`/api/cron/reminders` with a secret password (`PLANX_CRON_SECRET`), and planx sends whatever is due. That's about
1,440 minutes a month, inside GitHub's free 2,000 for private repos. It stays switched off until we set `PLANX_URL`
in step 4.

### New settings (all secret except the public URL and public key)

| Setting | What it is | Where to get it |
|---|---|---|
| `PLANX_PUBLIC_URL` | planx's web address | Render, in step 4 |
| `PLANX_SECRET_KEY` | encrypts Google tokens | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `PLANX_GOOGLE_CLIENT_ID` / `_SECRET` | Google sign-in and Calendar | Google Cloud Console (free), in step 4 |
| `PLANX_VAPID_PUBLIC_KEY` / `_PRIVATE_KEY` | push notifications | `cd backend && python -m app.tools.vapid` |
| `PLANX_CRON_SECRET` | protects the reminder trigger | any long random string |
| `PLANX_RESEND_API_KEY` | email reminders (optional) | resend.com (free) |

Every feature switches itself off when its settings are missing (no Google button, no notification switch), so the
app never shows something that can't work. The server also refuses to start in production without a real `PLANX_SECRET_KEY`.

12 new tests in `backend/tests/test_step3.py` cover sign-in (including a forged state), account linking, token
encryption, calendar event rules, settings checks, the scheduler password, once-a-day sending, and dead-device cleanup.

## Step 4: Payments and going live

### Why Paystack only (for now)

Stripe doesn't open accounts for businesses registered in Nigeria. Paystack (owned by Stripe) does, and it accepts
**Nigerian and international cards**, bank transfer and USSD, so it covers both audiences. If you later register a
company abroad, Stripe can be added next to it.

### How Pro works

- **Pro monthly (₦2,500)** and **Pro yearly (₦20,000, about 33% off)** are Paystack subscriptions that renew
  automatically. Pro gives up to 20 goals, 5 restores a month and 30 AI plans a day.
- **Restore packs (3 for ₦500)** are one-off purchases. Bought restores never expire and are only used after the
  monthly free ones run out.
- People pay on **Paystack's own page**, so planx never handles card numbers.
- planx learns about payments two ways: when the person is sent back to `/upgrade`, it asks Paystack to confirm the
  payment, and Paystack also calls the **webhook** for every payment and renewal. The webhook is signed with your
  secret key, so it can't be faked, and each payment is applied **only once** however many times Paystack retries.
- planx checks the amount paid against the price before giving anything, so a tampered payment can't unlock Pro.
- Cancelling (**Upgrade → Update card or cancel**) keeps Pro until the paid period ends. Deleting an account also
  cancels the subscription, so nobody keeps getting charged.

### The security review before launch

What I checked and fixed:

- **A real Postgres bug.** The tests had only run on SQLite. Running them on Postgres, as production does, caught one
  query comparing a date to text. It's fixed, and now the tests run on both, automatically, on every change
  (`.github/workflows/tests.yml`).
- **Forgotten passwords.** Added a one-hour, one-time reset link by email (stored hashed, like sessions). Resetting
  logs out every other device. The "forgot" page answers the same way, just as fast, whether or not the email exists.
- **Delete my account** (Settings). It removes the account and everything in it, revokes Google access and cancels any
  subscription. People can trust "your data is yours" because it's true.
- **The production container** was built and run against Postgres: the HTTPS-only header is on, the login cookie is
  `Secure`, the API docs are hidden, and the server runs as a normal user, not root.
- **Dependencies.** `pip-audit` found no known vulnerabilities in the server's packages. `npm audit` flags 4 moderate
  issues in a **build-time** tool (`workbox-build`, used to make the service worker). It never ships to users. We'll
  update it when `vite-plugin-pwa` releases a fix.
- **Less to set up, so fewer mistakes:** Render generates `PLANX_SECRET_KEY` and `PLANX_CRON_SECRET`. planx creates
  its own push keys on first start and stores them encrypted. A Neon `postgresql://` address works as pasted, and
  planx's own address is always an allowed origin.

### Going live

Everything you need to do is in **[GO_LIVE.md](GO_LIVE.md)**: the accounts to create (Neon, Render, Google AI Studio,
Google Cloud, Paystack, and optionally Resend), what goes where, and a launch checklist to run on your phone.

### Ideas for after launch

- **AI re-plan when you fall behind**: one button that asks the AI to spread missed work over the coming weeks.
  This is the feature most worth paying for.
- **Accountability buddy**: share your streak with a friend. Free word-of-mouth growth.
- **Shareable streak cards** for WhatsApp and Instagram (the design is ready).
- **Switch AI to Claude** for paying users once revenue covers it (`PLANX_AI_PROVIDER=claude`).
