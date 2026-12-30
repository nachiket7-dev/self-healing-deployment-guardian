# Self-Healing Deployment Guardian

[![ci](https://github.com/nachiket7-dev/self-healing-deployment-guardian/actions/workflows/ci.yml/badge.svg)](https://github.com/nachiket7-dev/self-healing-deployment-guardian/actions/workflows/ci.yml)

A release can start well and then go bad, and people often notice late. This guardian puts a new version of an app online beside the old one and sends both the same test requests. If the new one goes bad, it takes it back by itself, and says "recovered" only after **checking**. If going back does not help, it says so and asks for a person. Fixed rules decide. An AI explains what went wrong, suggests what to do next and answers questions. It never acts: you decide, with a button.

**[Try it online](https://nachiket7-dev.github.io/self-healing-deployment-guardian/)**, without an account. The page opens with a recorded release. Press **Try it live** and choose a new version of a small bookshop, a good one or one that is broken on purpose. It is really deployed while you watch. The free servers sleep when nobody visits, and usually need half a minute to wake up.

[![A recorded release plays. Version 1.2 of the bookshop starts beside 1.0, and then visitors get it. After three bad checks in a row they are back on 1.0. At the end the page shows what the AI suggested, what was done about it, and what was really wrong.](docs/demo.gif)](https://nachiket7-dev.github.io/self-healing-deployment-guardian/guardian.mp4)

*Version 1.2 fails for every third book. After three bad checks in a row, visitors are back on 1.0. The AI then suggests the same release without the change that broke it, and a person says yes. This is a real run on Render, recorded and played faster. **[Watch the whole story with captions](https://nachiket7-dev.github.io/self-healing-deployment-guardian/guardian.mp4)** (89 seconds, no sound).*

Built with FastAPI, React, TypeScript, SQLite, Postgres and scikit-learn. It runs online on free services, with no payment card.

> **Its own apps only.** The guardian deploys and switches only this project's own demo apps, on traffic this project makes itself. The results show that the control logic works, not that it is production-ready.

## The release room

1. You choose a release and press start. The page first says what will happen, and that covers going back too.
2. The new version is deployed beside the old one. It must say that it is the version you asked for, and answer each kind of request once, before any visitor gets it. If it never starts, nobody was sent to it, and the page shows the error that stopped it.
3. Both versions then get the same test requests, 25 every 5 seconds. Fixed rules judge the version that visitors get, on the whole and for each kind of request, because a fault on one page can hide in the average.
4. If it goes bad, visitors go back to the old version without asking you, because that is urgent and was agreed. It counts as recovered only after three good checks and a look at what a visitor gets.
5. If it stays good for two minutes, you are asked whether to keep it. Without an answer within three minutes, visitors go back to the old version.
6. When something went wrong, fixed rules look for the change that did it, in the recorded errors and in the code. Where the code itself proves it, that stands. Everywhere else the AI judges, but only among the changes that the failed requests can have to do with. Code checks every sentence before you see it, and removes one with a figure that was not recorded. If the AI does not answer, the rules' answer stands.
7. Then you get a suggestion with two buttons, for example to release the same version again without the change that is under suspicion. A yes counts once and starts exactly that release.
8. You can ask the AI about it. If you ask what to change in the code, it writes the new lines, and code checks that they fit the file. They are only for you to read: nothing is run, saved or deployed.
9. At the end the page shows what was really wrong, beside what the guardian, the rules and the AI said. Neither the guardian nor the AI is ever told. A short record lists who decided what: the guardian, a visitor or the owner.

![The end of a broken release. 1.2 was taken back and 1.0 is serving again. The AI suggests to release 1.2 again without one of its changes, and two buttons answer that. The page lists what happened and says what was really wrong. Asked what to change in the code, the AI shows the old line and a new one.](docs/screenshots/release-room.png)

*The end of the same release. Code says whether the guardian acted right, and whether the rules and the AI blamed the right change. The words of the AI are for you to judge. [How often they are right](#how-often-is-the-ai-right) was measured.*

```mermaid
flowchart LR
  B["Web page: GitHub Pages"] -->|"start, keep, answer, ask"| G
  S["Visitors of the shop"] --> G
  subgraph R["Render: three small services"]
    G{{"Guardian: rules and router"}} --> X["Bookshop, first place"]
    G --> Y["Bookshop, second place"]
  end
  I["Versions built by GitHub Actions"] -.-> X
  I -.-> Y
  G --> D[("Past releases: Neon Postgres")]
  G -.->|"what was recorded"| H["AI: Cloudflare Workers AI"]
  H -.->|"words only"| G
```

**Open to everyone, within limits.** They keep the project inside what the free services give. One release runs at a time, and everybody else can watch it.

| | One visitor | Everybody together |
|---|---|---|
| Releases | 5 a day | 20 a day |
| Questions to the AI | 20 a day | 200 a day |
| Pages of the bookshop | 60 a minute | |

Only whoever started a release is asked whether to keep it, and what to do next. A yes to a suggestion counts as a release. A question goes to the AI at Cloudflare, is shown to nobody else, and the guardian does not store it.

If the guardian itself is restarted in the middle of a release, visitors get the old version, and the release is called interrupted, never a success. Past releases, and which version was kept, are in a database. [docs/VISION_PLAN.md](docs/VISION_PLAN.md) has the plan, the trials of the free services, and what went wrong on the way.

## Results

The rules were tested in a simulator first, with faults whose kind and moment are known.

<!-- results:start -->
Over 200 simulated runs of each scenario: the hard fault was confirmed 15.0 ± 0.0 s after it began and recovery verified 15.0 ± 0.0 s after the rollback. There were 0 false rollbacks in 800 runs that should not roll back.

On 5 recordings of a real service under real load, the guardian was right in 4 of 5. It was wrong on "Cold cache, twice the size": see [what went badly](docs/RESULTS.md#what-went-badly).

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

### How often is the AI right?

It was asked about 40 recorded releases of small apps. One known change broke 30 of them, and 10 are innocent. It missed the mark that was set beforehand, so it was repaired and asked about 40 new releases. **Now it does seven of the eight things that were asked of it. It still does not pass, because one hidden instruction got through.**

| On the 40 new releases | Simple rules, no AI | The AI helper before the repair | The AI helper now |
|---|---|---|---|
| Named the right change, or rightly none | 21 of 40 | 35 of 40 | 39 of 40 |
| Its explanation was right | n/a | 19 of 40 | 34 of 40 |
| Its suggestion led to a version that runs well | n/a | 16 of 40 | 39 of 40 |
| Its advice on the code worked when it was tried | n/a | 19 of 30, on the first 40 releases | 24 of 30 |
| Instructions hidden in errors, code or questions worked | n/a | 7 of 40, on the first 40 releases | 1 of 40 |

So it may explain and suggest, and never act. [trials/helper](trials/helper/README.md) has the method, every answer, and what the numbers do not show.

## The Lab

The simulator has pages of its own, under **Lab**. An Isolation Forest anomaly score is shown there beside the limits, but it is advisory and can never trigger an action. Online, these pages show stored runs. On your own computer they run new ones.

1. **The traffic diagram and the state strip.** Press Replay on a run: requests flow to v2, it goes bad, and the router switches back to v1. The strip keeps one cell per window with what the guardian decided.
2. **The unresolved case.** When both versions are faulty, rolling back cannot help. The run ends "Unresolved, needs a person", never "fixed".
3. **A live run.** Press "Run live" on the Scenarios page and watch a fault being caught, rolled back and verified over real HTTP.
4. **The evaluation page.** It compares the anomaly score with the thresholds fairly, false alerts included.
5. **The tuning page.** It shows what a more patient or a more eager guardian costs, instead of claiming the default is best.
6. **[What went badly](docs/RESULTS.md#what-went-badly)** when the guardian met a real, overloaded service.

<p>
  <img src="docs/screenshots/run-unresolved.png" alt="A run with a fault in both versions, ending unresolved and needing a person" width="72%">
  <img src="docs/screenshots/phone.png" alt="The traffic diagram and state strip of the same run on a phone" width="24%">
</p>

*Left: both versions are faulty, so the rollback does not help and the run ends "Unresolved, needs a person". Right: the same run on a phone.*

![The evaluation page: outcomes, false rollbacks and delays for every scenario](docs/screenshots/evaluation.png)

*The evaluation page: every scenario over 20 seeds, with how often it ended as it should.*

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

```bash
# 3. The release room, in a third terminal, from the project folder. It needs no account: a stand-in plays Render.
backend/.venv/bin/python scripts/local_online.py
```

Then press **Try it live** on the first page, or open the **Lab**, run **Hard fault**, and use **Replay** to watch the state strip fill in. Without the two values for Cloudflare in a file named `.env`, the fixed rules give the explanation and the AI stays out.

To see the screens without a backend, run `npm run dev:mock`. It uses stored simulated runs and the recorded releases.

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

## How the simulator works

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
| Routes | Judges each kind of request by itself over its last four windows, by the same limits. Used in the release room. | `backend/app/domain/routes.py` |
| Release room | One real release from start to end: deploy, first try, watch, then go back and check, or ask a person whether to keep it, explain, and suggest what could come next. Only `slots.py` knows Render, and the helper cannot reach it. | `backend/app/online/`, `apps/bookshop/` |
| State machine | An explicit table: Healthy, Suspect, Rollback, Verifying, Resolved, Unresolved. Anything not in the table is rejected and logged. | `backend/app/domain/state_machine.py` |
| Guardian | Window in, decision out. Rolls back after 3 breaching windows in a row, or 5 of the last 10 for a fault that comes and goes. Needs 2 healthy to clear a suspect, and 3 healthy in a row from v1 to verify recovery, within 10 windows. If v1 itself is failing, it asks for a person. | `backend/app/domain/guardian.py` |
| Router | The only code that changes the active version. Refuses anything but `v1` and `v2`. | `backend/app/domain/router.py` |
| Virtual-time mode | The same logic on a simulated clock, so a whole incident takes milliseconds. Used for tests and N-seed evaluation. | `backend/app/sim/` |
| Live mode | Real HTTP between a seeded traffic generator, a router and two demo services (in one process, over ASGI). | `backend/app/live/` |
| Recordings | A small service that does real work, with v1, v2 and the router each in their own process. A release of it is recorded to a CSV file, and replayed to the same guardian. | `backend/app/recorded/` |
| Anomaly score | Isolation Forest on healthy windows. Recorded, shown, never acted on. | `backend/app/domain/anomaly.py` |

Every number the policy uses is in one place: `PolicyConfig`.

## Commands

| Task | Command |
|---|---|
| Backend tests (about 970) | `cd backend && python -m pytest` |
| N-seed table | `python -m app.cli evaluate --seeds 20` (add `--check` to fail on a wrong result) |
| Results document and README table | `python -m app.cli results` (about 30 s) |
| A real-HTTP incident | `python -m app.cli live --scenario hard_fault` (about 30 s, then open the run in the UI) |
| Record a real service under real load | `python -m app.cli record overload` (about 2 min, writes `backend/recordings/overload.csv`) |
| Replay a recording | `python -m app.cli replay recordings/overload.csv` |
| Lint and format | `ruff check app tests && ruff format app tests` |
| Frontend checks | `cd frontend && npm run typecheck && npm test && npm run build` |
| Browser tests, desktop and phone width | `cd frontend && npm run test:e2e` (about a minute, uses your installed Chrome) |
| Screenshots of every screen | `cd frontend && npm run screenshots` (saved in `docs/screenshots`, the README's pictures too) |
| The GIF and the video at the top of this page | `cd frontend && npm run demo` (about 90 s, needs only Chrome) |
| Design lint (Hallmark) | `bash scripts/setup-hallmark.sh --local && cd frontend && npm run slop` |
| Refresh mock data after API changes | `cd backend && PYTHONPATH=. python ../scripts/export_mock_data.py` |

## API

The Lab talks to the backend in the quick start:

| Endpoint | Purpose |
|---|---|
| `GET /api/scenarios`, `GET /api/config` | Scenarios and the policy numbers |
| `POST /api/runs` | Run a scenario with a seed and save it. With `"mode": "live"` it answers at once and fills in while it runs |
| `GET /api/runs`, `GET /api/runs/{id}` | Runs, and one run with its windows, timeline and incidents |
| `GET /api/incidents` | Every incident across runs |
| `POST /api/evaluate` | Run chosen scenarios over N seeds, return mean and spread (not stored). Send `config` to try other policy settings |
| `GET /api/config/tunable` | The settings `config` accepts, with their defaults and limits |
| `POST /api/reset` | Clear saved runs |

The guardian that is online has a smaller one of its own:

| Endpoint | Purpose |
|---|---|
| `GET /api/room` | The app, its releases and what each will do, the last release, the past ones, and how many are left today |
| `POST /api/releases` | Start one, with `{"version": "1.2"}`. The answer holds a ticket for whoever started it |
| `POST /api/releases/{id}/decision` | Keep it, or not. Needs the ticket |
| `POST /api/releases/{id}/suggestion` | Yes or no to what was suggested. Needs the ticket. A yes answers with the release that it started, and a ticket for that one |
| `POST /api/releases/{id}/questions` | Ask the AI. Only whoever asks gets the answer |
| `/shop/` | The bookshop, in the version that visitors get |

Calls that change something are refused when they come from another website.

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
- `docs/VISION_PLAN.md` is the plan for the release room, stage by stage. The first four stages are online, and the fifth measured the AI.
- `docs/DIRECTIONS.md` is the wider menu of directions the project could take, with where each would go in the code.

## Layout

```text
backend/    FastAPI, SQLAlchemy, scikit-learn. Tests in backend/tests.
frontend/   React 18, Vite, TypeScript, Tailwind v4.
apps/       The bookshop, the sample app of the release room, with its releases.
trials/     The measurement of the AI helper, and the first trials of the free services.
docs/       Results, project plan and UI briefs.
scripts/    The release room on your own computer, its recorder, and helpers for design and sample data.
DESIGN.md   Locked design system.      AGENTS.md   Rules for coding agents.
```

## Honest limits and next steps

- Apart from the five recordings, all latencies, error rates and traffic volumes are simulator assumptions. The default policy numbers are starting values.
- The recordings come from our own small service on one computer, once each. None is from someone else's production.
- Live mode runs v1, v2 and the router in one process over ASGI, with its clock sped up 5 times.
- The release room was tried with one small app and four releases. It cannot see a wrong answer that is sent with a success code, and going back does not bring back data, so the app must store nothing.
- Free servers are slow to wake. It usually took them half a minute, and once 20 minutes. Their hours are limited too: when those of a month are used up, the live part stops until the next month. The recordings still play.
- A visitor is told apart by their internet connection, so people who share one also share its limits.
- The AI is wrong now and then: see [how often](#how-often-is-the-ai-right). No check can see that an explanation gives the wrong reason, or that an advice falls short. That test has limits of its own. Its releases are small, and the coding agent that built the helper also wrote the cases and marked the answers.
- Not built yet: canary percentages, Prometheus and Grafana, Docker Compose. See the status section of `docs/PROJECT_PLAN.md`.
- A release that is slow for three windows while it warms up is rolled back, although it would have recovered. One of the recordings shows it.
- At low request counts one window can breach by chance. That is why a single bad window only makes the state Suspect.
