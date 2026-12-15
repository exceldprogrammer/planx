# planx

Yearly goals, broken into daily tasks. You tell planx what you want from the year, AI turns it into a
small plan for each day, and a streak keeps you going. Web app plus an installable phone app (PWA).

## Run it on your computer

You need Python 3.11+ and Node 20+.

```bash
# 1. The API (terminal 1)
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head               # creates the local database (planx.db)
uvicorn app.main:app --reload      # http://localhost:8000

# 2. The app (terminal 2)
cd frontend
npm install
npm run dev                        # open http://localhost:5173
```

Run the tests with `cd backend && pytest`. To run them on Postgres too, set `PLANX_TEST_DATABASE_URL`.

## Layout

```
backend/    FastAPI API, database models, migrations, tests
frontend/   React + Vite + Tailwind app, installable as a PWA
Dockerfile  builds both into one small server for deployment
render.yaml free hosting setup on Render
```

See [BUILD_ALONG.md](BUILD_ALONG.md) for what each piece does and why, and [GO_LIVE.md](GO_LIVE.md) to put it online.
