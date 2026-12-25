# Self-Healing Deployment Guardian

Watch a release, notice when it goes bad, and safely switch back to the last good version.

A demo service runs as a stable **v1** and a faulty **v2** behind a router. Seeded traffic produces short windows of telemetry. A fixed-threshold health policy judges each window, a state machine decides, and after a **sustained** breach the router is switched back to v1. The incident is called resolved only once recovery is **verified**. If recovery does not happen, it stays unresolved and says so.

An Isolation Forest anomaly score is shown beside the thresholds, but it is advisory: tests prove it cannot change a decision.

> **Sandbox only.** The guardian can only ever route between the two demo versions, and everything runs on simulated traffic. Results show the control logic works, not that it is production-ready.

Free tools only and local-first: Python, FastAPI, SQLite, scikit-learn, React.

## Quick start

You need Python 3.11+ and Node 22+.

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m app.cli demo            # run every scenario and save the results
uvicorn app.main:app --reload     # API on http://localhost:8000 (docs at /docs)

# 2. Frontend, in a second terminal
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

No backend yet? `npm run dev:mock` runs the whole UI on stored simulated runs.

Try it: open **Scenarios**, run **Hard fault**, and use **Replay** to watch the state strip fill in. Then run **Fault in both versions** and notice that the incident ends **unresolved**, never "fixed". Open **Evaluation** and run 20 seeds.

## Scenarios

| Scenario | What happens | Right outcome |
|---|---|---|
| Healthy release | v2 ships with no fault | No incident |
| Hard fault | v2 adds 800 ms latency and 20% errors | Rolled back, recovery verified |
| Hung release | v2 stops answering, so requests time out | Rolled back, recovery verified |
| Slow burn | v2 degrades gradually over eight windows | Rolled back later, recovery verified |
| Flapping fault | v2 is bad for two windows, fine for one, and repeats | Rolled back later, recovery verified |
| Transient spike | One bad window, then v2 recovers by itself | Dismissed, **no rollback** |
| Fault in both versions | Rolling back cannot help | Rolled back, **unresolved** |
| Unusual traffic, healthy service | Request volume drops sharply | No action, even if the anomaly score rises |

Over 20 seeds with the default policy (`python -m app.cli evaluate`), all eight end as expected and the healthy release never rolls back. The hard fault and the hung release are detected 15 s after they start (three 5 s windows), the slow burn after about 24 s and the flapping fault after 35 s. Recovery is verified 15 s after each rollback. These are simulated runs. The hard-fault numbers do not vary because the fault is large compared with the thresholds.

## How it works

| Piece | What it does | Where |
|---|---|---|
| Health policy | Judges a window: error rate over 5%, or p95 above both 2x the baseline and 400 ms. A request with no answer after 2 s counts as an error. Windows with too few requests are "no data", never healthy. | `backend/app/domain/policy.py` |
| State machine | An explicit table: Healthy, Suspect, Rollback, Verifying, Resolved, Unresolved. Anything not in the table is rejected and logged. | `backend/app/domain/state_machine.py` |
| Guardian | Window in, decision out. Rolls back after 3 breaching windows in a row, or 5 of the last 10 for a fault that comes and goes. Needs 2 healthy to clear a suspect, and 3 healthy in a row from v1 to verify recovery, within 10 windows. If v1 itself is failing, it asks for a person. | `backend/app/domain/guardian.py` |
| Router | The only code that changes the active version. Refuses anything but `v1` and `v2`. | `backend/app/domain/router.py` |
| Virtual-time mode | The same logic on a simulated clock, so a whole incident takes milliseconds. Used for tests and N-seed evaluation. | `backend/app/sim/` |
| Live mode | Real HTTP between a seeded traffic generator, a router and two demo services (in one process, over ASGI). | `backend/app/live/` |
| Anomaly score | Isolation Forest on healthy windows. Recorded, shown, never acted on. | `backend/app/domain/anomaly.py` |

Every number the policy uses is in one place: `PolicyConfig`.

## Commands

| Task | Command |
|---|---|
| Backend tests (about 160) | `cd backend && python -m pytest` |
| N-seed table | `python -m app.cli evaluate --seeds 20` (add `--check` to fail on a wrong result) |
| A real-HTTP incident | `python -m app.cli live --scenario hard_fault` (about 30 s, then open the run in the UI) |
| Lint and format | `ruff check app tests && ruff format app tests` |
| Frontend checks | `cd frontend && npm run typecheck && npm test && npm run build` |
| Browser tests, desktop and phone width | `cd frontend && npm run test:e2e` (about 25 s, uses your installed Chrome) |
| Screenshots of every screen | `cd frontend && npm run screenshots` (saved in `docs/screenshots`) |
| Design lint (Hallmark) | `bash scripts/setup-hallmark.sh --local && cd frontend && npm run slop` |
| Refresh mock data after API changes | `cd backend && PYTHONPATH=. python ../scripts/export_mock_data.py` |

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/scenarios`, `GET /api/config` | Scenarios and the policy numbers |
| `POST /api/runs` | Run a scenario with a seed (virtual time) and save it |
| `GET /api/runs`, `GET /api/runs/{id}` | Runs, and one run with its windows, timeline and incidents |
| `GET /api/incidents` | Every incident across runs |
| `POST /api/evaluate` | Run chosen scenarios over N seeds, return mean and spread (not stored) |
| `POST /api/reset` | Clear saved runs |

## Building the UI further with other coding tools

The UI follows [Hallmark](https://github.com/Nutlope/hallmark), a design skill for AI coding assistants, and shares its design system with the CI/CD Intelligence Platform.

- `DESIGN.md` is the locked design system (Console theme, graphite).
- `AGENTS.md` and `CLAUDE.md` are the rules and commands agents read automatically.
- `/design` is a living style guide of every component in every state (development only).
- `npm run dev:mock` builds UI with no backend running.
- `npm run slop` runs Hallmark's design linter.
- `docs/UI_BRIEFS.md` has ready-to-paste prompts for common next steps.
- `docs/PROJECT_PLAN.md` is the plan from the planning workbook, with a status section.
- `docs/ROADMAP.md` lists what is left to make this a finished project, in priority order.
- `docs/UI_POLISH.md` is the plan and prompts for taking the interface from clean to memorable (topology view, linked charts, light theme, screenshots).
- `docs/DIRECTIONS.md` is the wider menu of directions the project could take, with where each would go in the code.

## Layout

```text
backend/    FastAPI, SQLAlchemy, scikit-learn. Tests in backend/tests.
frontend/   React 18, Vite, TypeScript, Tailwind v4.
docs/       Project plan and UI briefs.
scripts/    Hallmark setup, the design-lint runner and the mock-data exporter.
DESIGN.md   Locked design system.      AGENTS.md   Rules for coding agents.
```

## Honest limits and next steps

- All latencies, error rates and traffic volumes are simulator assumptions, and the default policy numbers are starting values.
- Live mode runs services in one process over ASGI, starts from the CLI rather than the UI, and shows thresholds only (no anomaly score).
- Tables are created on start. Add Alembic migrations before the schema changes.
- Not built yet: a policy tuning view, canary percentages, Prometheus and Grafana, Docker Compose. See the status section of `docs/PROJECT_PLAN.md`.
- At low request counts one window can breach by chance. That is why a single bad window only makes the state Suspect.
