# Self-Healing Deployment Guardian: Project Plan

Source of truth for what this project is meant to be. It condenses the "Deployment Guardian" tab of the planning workbook (Project_Plans_Mentor_Version.xlsx) so coding agents that cannot open the workbook can still follow it. Anything marked **proposed** is a design choice made while building, not something the workbook specified, and can be changed.

## Purpose

Watch a release, notice when it goes bad, and safely switch back to the last good version.

- Type: reliability/DevOps project with an ML component.
- Free tools only, local-first.
- **Honest label:** everything runs against a sandbox demo service. Results show the control logic works, not that it is production-ready.

## Problem

A release can start successfully and then degrade, with slower responses or more errors. People notice late, rollback is manual and stressful, and it is hard to tell which release caused the problem.

## Solution

1. A demo service runs as a stable **v1** and a faulty **v2** behind a router that sends traffic to one active version.
2. A seeded traffic generator produces requests, and a scripted fault turns on in v2 (for example +800 ms latency and 20% errors).
3. A collector records latency, status and version in short windows.
4. A **health policy with fixed thresholds** judges each window. An Isolation Forest anomaly score is shown beside it as an advisory signal.
5. A **state machine** moves Healthy, Suspect, Rollback (after N bad windows), Verifying, Resolved.
6. On rollback the router switches back to v1 and recovery must be **verified** before the incident is resolved. Otherwise it stays unresolved and says so.
7. The dashboard shows an incident timeline with the reason for every decision.

### Safety rules (non-negotiable)

- ML alone never triggers a rollback.
- Thresholds stay active if the ML component fails or is missing.
- Rollback only touches the sandbox demo service, and in the release room only this project's own two places on Render.
- Recovery is verified before an incident is resolved.
- A timeline correlation is never described as proven root cause.

## Stack

| Layer | Main choice | Alternatives |
|---|---|---|
| Frontend | React + Vite + TypeScript + Tailwind CSS v4 | shadcn/ui; Recharts or Chart.js |
| Backend (controller) | Python + FastAPI | Flask |
| Demo service and router | FastAPI app run as v1 and v2 with fault flags; router with FastAPI + httpx | Nginx, Caddy, Traefik or HAProxy; Toxiproxy |
| Traffic generator | Python httpx + asyncio with a fixed seed | Locust or k6 |
| Telemetry | Collector writing to SQLite in short windows | prometheus_client + Prometheus + Grafana later; OpenTelemetry later |
| ML | scikit-learn Isolation Forest on windowed features | PyOD, river, statsmodels |
| Testing and CI | pytest, Vitest, GitHub Actions | ruff + ESLint; Playwright later |

## Success measures

Collect these before making any claim about results.

| Claim | What to measure | How |
|---|---|---|
| Detects faults quickly | Detection delay from fault start to confirmed breach over N seeded runs (mean and spread) | `python -m app.cli evaluate`, Evaluation page |
| Recovers quickly | Time to rollback and to verified recovery | Same table |
| No false rollbacks | Rollbacks across healthy runs (target 0 over N runs) | Same table, `healthy` row |
| ML adds value (optional) | Anomaly detector vs thresholds: detection delay and false alerts | Same table, anomaly columns |

## MVP scope

**In:** demo service v1/v2 with fault flags, router with admin switch, seeded traffic generator, windowed telemetry, threshold policy with a sustained-breach rule, state machine, sandbox-only rollback, recovery verification, incident timeline UI, advisory anomaly score.

**Left out for now:** Kubernetes, real production traffic, any action triggered by ML alone, multiple services, gradual canary percentages (stretch), Prometheus and Grafana as a requirement.

## Build order

| Phase | Goal | Done when |
|---|---|---|
| 1. Service, router, traffic | v1/v2 with faults, admin switch, seeded generator | Same seed gives the same requests; switching changes the serving version |
| 2. Telemetry and policy | Windows, thresholds, sustained-breach rule | Table-driven tests pass; one spike does not trigger rollback |
| 3. State machine | Rollback and recovery verification | End-to-end scenario passes, including the "not recovered" path |
| 4. Incident UI | Timeline and decision reasons | A resolved incident shows its full timeline |
| 5. Anomaly score and CI | Isolation Forest advisory, scenario test in CI | Comparison with thresholds exists; CI runs the scenario |

## Learn first

| Topic | Why | Starting resource |
|---|---|---|
| SLIs, SLOs, p95 latency | Defines "unhealthy" honestly | Google SRE book: Monitoring chapter (sre.google) |
| Canary and rollback | How real tools decide to roll back | Argo Rollouts and Flagger docs (concepts only) |
| Alert hysteresis | Avoid rolling back on one bad second | Prometheus alerting "for" duration |
| Isolation Forest | How it works and where it fails | scikit-learn IsolationForest docs |
| Chaos engineering | Safe, controlled fault injection | principlesofchaos.org |
| State machines | Clean, testable recovery logic | Python "transitions" docs |

## Main risks

| Risk | Mitigation |
|---|---|
| Looks like a toy if safety rules and verification are shallow | Test every transition; make the "not recovered" and "transient spike" paths first-class scenarios |
| Flapping rollbacks | Sustained-breach rule plus hysteresis, both tested |
| Overstating the ML | Call it advisory everywhere; tests prove it cannot act alone |
| Rollback touching something real | Sandbox-only targets enforced in code and tested |
| Live runs too slow or flaky for measurement | Virtual-time mode for N-seed evaluation; one live end-to-end test |
| Claiming root cause | Use "timeline" and "ground truth" wording; a test checks it |

## Additions to the workbook plan (proposed)

- **`unresolved` end state**, so "recovery not verified" is explicit and testable.
- **Two run modes.** Virtual time (simulated clock and latencies, runs in milliseconds, used for tests and N-seed evaluation) and live HTTP (real services in-process over ASGI, used for the demo). Both call the same `Guardian`.
- **Scenarios:** healthy, hard fault, hung release, slow burn, flapping fault, transient spike, fault in both versions, unusual-but-harmless traffic.
- **Starting policy numbers** (in `PolicyConfig`): 5 s windows, a 2 s request timeout, rollback after 3 breaching windows in a row or 5 of the last 10, clear after 2 healthy, verify with 3 healthy within 10 windows, error limit 5%, latency limit 2x baseline and at least 400 ms.

## Status against this plan

See `docs/BUILD_PLAN.md` for the working order and what is done, and `docs/ROADMAP.md` for why each item matters.

Updated for the current repository. Keep this section current as work lands.

**Built (MVP):** demo service with fault flags; router with sandbox-only admin switch; seeded traffic; windowed telemetry; threshold policy with sustained-breach rule and hysteresis; state machine with a transition table and tests for every allowed and disallowed pair; rollback and verified recovery, including the unresolved path and a failing v1; request timeouts, so a hung version counts as errors; live runs over real HTTP, started and watched from the browser, one at a time in their own process; Alembic migrations; recordings of a real service under real load, in separate processes, replayed to the same guardian and reported apart from the simulated runs; advisory Isolation Forest score with tests that it cannot change a decision; nine scenarios; N-seed evaluation (CLI, API and page); dashboard (Scenarios, Run viewer with replay, Incidents, Evaluation, Tuning) that also fits a phone and can be used with a keyboard alone; a traffic diagram on the run page that shows the switch, and one window marked on every chart; a like-for-like comparison of the anomaly score with the thresholds; a policy tuning page that shows detection delay against false rollbacks; browser tests at desktop and phone width; a results document written by a script (`docs/RESULTS.md`); GitHub Actions workflow; a release room on a public site that really deploys a sample app, watches it with the same guardian, judges each kind of request by itself, takes it back or asks a person whether to keep it, has an AI explain what went wrong, and remembers past releases in a database (stages 1 and 2 of `docs/VISION_PLAN.md`); the release room open to everyone, with limits for visitors, a recorded release on arriving, and what was really wrong at the end (stage 3); suggestions for what to do next, which a person answers once with a button, and a record of who decided what (stage 4); two measurements of the AI helper, each on 40 recorded releases with a known and proven fault and with a pass mark that was fixed beforehand, and a repair between them: it does seven of the eight things that were asked of it (stage 5). Stages 1 to 4 are online.

**Differences from the data model in the plan:** decisions and anomaly scores are stored on the `windows` rows, scenarios are defined in code rather than a table, and there is no `deployments` table.

**Not yet built, in priority order:**

1. Gradual canary percentages (stretch).
2. Optional Prometheus and Grafana, Docker Compose.

**Known limitations:** the interface was checked for screen readers through what Chrome exposes, not with a real one. apart from the five recordings, all latencies, error rates and traffic volumes are simulator assumptions. A release that is slow for three windows while it warms up is rolled back, although it would have recovered. At low request counts a window's error rate is noisy, and a single window can breach by chance. The sustained-breach rule exists to absorb exactly that. Over 200 seeds this happens once in the harmless-traffic scenario (seed 72: 2 errors in 39 requests), and it is dismissed with no rollback.
