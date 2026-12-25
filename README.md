# Self-Healing Deployment Guardian

[![ci](https://github.com/nachiket7-dev/self-healing-deployment-guardian/actions/workflows/ci.yml/badge.svg)](https://github.com/nachiket7-dev/self-healing-deployment-guardian/actions/workflows/ci.yml)

A release can start well and then go bad, and people often notice late. This project watches a new release, rolls it back after a **sustained** breach of fixed health limits, and calls the incident resolved only once recovery is **verified**. If rolling back does not help, it says so and asks for a person. An Isolation Forest anomaly score is shown beside the limits, but it is advisory and can never trigger an action. Built with FastAPI, React, SQLite and scikit-learn.

> **Sandbox only.** The guardian routes between two versions of a demo service, on simulated traffic. The results show that the control logic works, not that it is production-ready.

![A resolved run: the outcome, the state of each window, and the timeline of decisions](docs/screenshots/run-resolved.png)

## Results

<!-- results:start -->
Over 200 simulated runs of each scenario: the hard fault was confirmed 15.0 ± 0.0 s after it began and recovery verified 15.0 ± 0.0 s after the rollback. There were 0 false rollbacks in 800 runs that should not roll back.

| Scenario | Should end | Ended that way | Rollbacks | Detection delay | Time to verified recovery |
| --- | --- | --- | --- | --- | --- |
| Healthy release | No incident | 200 of 200 | 0 | n/a | n/a |
| Hard fault | Resolved | 200 of 200 | 200 | 15.0 ± 0.0 s | 15.0 ± 0.0 s |
| Hung release | Resolved | 200 of 200 | 200 | 15.0 ± 0.0 s | 15.0 ± 0.0 s |
| Slow burn | Resolved | 200 of 200 | 200 | 24.2 ± 2.0 s | 15.0 ± 0.0 s |
| Flapping fault | Resolved | 200 of 200 | 200 | 35.0 ± 0.0 s | 15.0 ± 0.0 s |
| Transient spike | Dismissed, no rollback | 200 of 200 | 0 | n/a | n/a |
| Longer blip | Dismissed, no rollback | 200 of 200 | 0 | n/a | n/a |
| Fault in both versions | Unresolved, needs a person | 200 of 200 | 200 | 15.0 ± 0.0 s | n/a |
| Unusual traffic, healthy service | No incident | 199 of 200 | 0 | n/a | n/a |
<!-- results:end -->

The full tables, the limits, and what the runs do **not** prove are in [docs/RESULTS.md](docs/RESULTS.md). `python -m app.cli results` writes that file and the table above, and CI fails if they stop matching the code.

## What to look at

1. **The state strip.** One cell per window shows which version served it and what the guardian decided.
2. **The unresolved case.** When both versions are faulty, rolling back cannot help. The run ends "Unresolved, needs a person", never "fixed".
3. **The evaluation page.** It compares the anomaly score with the thresholds fairly, false alerts included.

<p>
  <img src="docs/screenshots/run-unresolved.png" alt="A run with a fault in both versions, ending unresolved and needing a person" width="72%">
  <img src="docs/screenshots/phone.png" alt="The same run on a phone" width="24%">
</p>

![The evaluation page: outcomes, false rollbacks and delays for every scenario](docs/screenshots/evaluation.png)

## Quick start

You need Python 3.11+ and Node 22+.

```bash
git clone https://github.com/nachiket7-dev/self-healing-deployment-guardian.git
cd self-healing-deployment-guardian

# 1. Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate    # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.cli demo            # run every scenario and save the results
uvicorn app.main:app --reload     # API on http://localhost:8000 (docs at /docs)
```

```bash
# 2. Frontend, in a second terminal, from the project folder
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

To see the screens without a backend, run `npm run dev:mock`. It uses stored simulated runs.

Try it: open **Scenarios**, run **Hard fault**, and use **Replay** to watch the state strip fill in. Then run **Fault in both versions**.

## Scenarios

| Scenario | What happens | Right outcome |
|---|---|---|
| Healthy release | v2 ships with no fault | No incident |
| Hard fault | v2 adds 800 ms latency and 20% errors | Rolled back, recovery verified |
| Hung release | v2 stops answering, so requests time out | Rolled back, recovery verified |
| Slow burn | v2 degrades gradually over eight windows | Rolled back later, recovery verified |
| Flapping fault | v2 is bad for two windows, fine for one, and repeats | Rolled back later, recovery verified |
| Transient spike | One bad window, then v2 recovers by itself | Dismissed, **no rollback** |
| Longer blip | Two bad windows in a row, then v2 recovers by itself | Dismissed, **no rollback** |
| Fault in both versions | Rolling back cannot help | Rolled back, **unresolved** |
| Unusual traffic, healthy service | Request volume drops sharply | No action, even if the anomaly score rises |

## How it works

```mermaid
flowchart TB
  T["Traffic generator (seeded)"] --> R{{"Router"}}
  R --> V1["v1, stable"]
  R --> V2["v2, faulty"]
  V1 --> C["Collector: short windows"]
  V2 --> C
  C --> P
  C --> A["Anomaly score: Isolation Forest"]
  subgraph G["Guardian"]
    P["Health policy: fixed thresholds"] --> S["State machine"]
  end
  S ==>|"roll back to v1"| R
  S --> D[("SQLite")]
  A -.->|"advisory, never acts"| D
  D --> UI["FastAPI and React dashboard"]
```

The thick arrow is the only path that can change which version serves traffic, and the router refuses anything except `v1` and `v2`. The anomaly score has no arrow into the guardian: tests prove its decisions are identical with the scorer on, off or broken.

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
| Results document and README table | `python -m app.cli results` (about 30 s) |
| A real-HTTP incident | `python -m app.cli live --scenario hard_fault` (about 30 s, then open the run in the UI) |
| Lint and format | `ruff check app tests && ruff format app tests` |
| Frontend checks | `cd frontend && npm run typecheck && npm test && npm run build` |
| Browser tests, desktop and phone width | `cd frontend && npm run test:e2e` (about 25 s, uses your installed Chrome) |
| Screenshots of every screen | `cd frontend && npm run screenshots` (saved in `docs/screenshots`, the README's pictures too) |
| Design lint (Hallmark) | `bash scripts/setup-hallmark.sh --local && cd frontend && npm run slop` |
| Refresh mock data after API changes | `cd backend && PYTHONPATH=. python ../scripts/export_mock_data.py` |

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/scenarios`, `GET /api/config` | Scenarios and the policy numbers |
| `POST /api/runs` | Run a scenario with a seed (virtual time) and save it |
| `GET /api/runs`, `GET /api/runs/{id}` | Runs, and one run with its windows, timeline and incidents |
| `GET /api/incidents` | Every incident across runs |
| `POST /api/evaluate` | Run chosen scenarios over N seeds, return mean and spread (not stored). Send `config` to try other policy settings |
| `GET /api/config/tunable` | The settings `config` accepts, with their defaults and limits |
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
docs/       Results, project plan and UI briefs.
scripts/    Hallmark setup, the design-lint runner and the mock-data exporter.
DESIGN.md   Locked design system.      AGENTS.md   Rules for coding agents.
```

## Honest limits and next steps

- All latencies, error rates and traffic volumes are simulator assumptions, and the default policy numbers are starting values.
- Live mode runs services in one process over ASGI, starts from the CLI rather than the UI, and shows thresholds only (no anomaly score).
- Tables are created on start. Add Alembic migrations before the schema changes.
- Not built yet: canary percentages, Prometheus and Grafana, Docker Compose. See the status section of `docs/PROJECT_PLAN.md`.
- At low request counts one window can breach by chance. That is why a single bad window only makes the state Suspect.
