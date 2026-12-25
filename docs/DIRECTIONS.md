# Directions: everything this project could become

`docs/ROADMAP.md` says what to do next, in order. This file is the wider menu: every sensible direction the project could take, what each one would involve in this codebase, and what it would let you say about the project. Nothing here is a commitment. Pick by goal, not by length of list.

Effort: **S** is an evening, **M** a weekend, **L** a week or more of evenings.

## How to choose

| If your goal is... | Look at |
|---|---|
| A finished, presentable project soon | Directions 3, 9, 10, plus the Tier 1 items in `ROADMAP.md` |
| To show reliability engineering depth | Directions 2, 5, 6 |
| To show ML and statistics depth | Directions 1, 7 |
| To show full-stack and product sense | Directions 8, 9 |
| To connect your three projects into one story | Direction 11 |

A project with two or three well-finished directions reads better than one with ten half-built ones.

## Where things live today

Pure logic: `backend/app/domain/` (`policy.py`, `state_machine.py`, `guardian.py`, `router.py`, `anomaly.py`). Faults and scenarios: `backend/app/sim/`. Live HTTP services: `backend/app/live/`. Run and summary logic: `backend/app/runner.py`. API: `backend/app/api/`. UI: `frontend/src/pages/` and `frontend/src/components/`.

---

## 1. Smarter detection and decisions

The policy today is deliberately simple: fixed thresholds, a sustained-breach count, hysteresis. These directions make it more principled while keeping decisions explainable.

| Idea | What it is | Where it would go | Effort |
|---|---|---|---|
| Uncertainty-aware error rates | At low request counts a window's error rate is noisy. Judge with a confidence interval (for example Wilson) instead of the raw rate, so a window breaches only when the evidence is strong | `domain/policy.py`, new tests in `tests/test_policy.py` | S |
| Sequential testing | Replace "3 windows in a row" with a statistical test (SPRT or CUSUM) that decides as soon as there is enough evidence. Compare detection delay and false rollbacks against the count rule | new `domain/sequential.py`, option in `PolicyConfig`, evaluation columns | M |
| Adaptive baselines | Baseline from a rolling window or an exponentially weighted average, so slow legitimate drift (a busier day) does not look like a fault. Add a daily-pattern scenario to test it | `domain/policy.py`, `sim/faults.py`, `sim/scenarios.py` | M |
| SLO burn-rate rules | The standard SRE approach: alert when the error budget is being consumed too fast over a long and a short window together | new `domain/slo.py`, a scenario for budget burn | M |
| More signals | Throughput, saturation (queue depth), per-endpoint latency, not just p95 and errors | `Window` in `policy.py`, `sim/virtual.py`, `live/collector.py` | M |
| Per-endpoint policies | Different limits for different routes, so one slow report endpoint does not trigger a rollback of a checkout service | policy config, router app, collector | M |
| Change-point detection | Find the moment behaviour changed (for example PELT from the `ruptures` library) and report it as an estimate of when the fault started, compared with ground truth | `domain/`, runner summary | M |
| Learned thresholds | Derive limits from historical healthy data per service instead of fixed numbers, and show how they differ | new module plus a tuning view | M |

Claim it supports: "evaluated N detection rules on the same seeded scenarios and measured the detection-delay versus false-rollback trade-off."

Risk: more rules mean more knobs. Keep one comparison table and one default.

## 2. Rollout strategies

The project switches all traffic from v1 to v2 at once, then back. Real systems are gentler.

| Idea | What it is | Where | Effort |
|---|---|---|---|
| Canary percentages | Send 10%, then 50%, then 100% to v2, judging each step and rolling back from any of them | `domain/router.py` (weights), `state_machine.py` (new states), `guardian.py`, `live/router_app.py` | L |
| Blast radius metric | Count requests served by the bad version before rollback, compare all-at-once with canary | `runner.py` summary | S, after canary |
| Blue/green | Two full environments, switch the pointer, keep the old one warm for instant rollback | router and scenarios | M |
| Pause versus rollback | A softer action: halt the rollout and hold at the current percentage, ask a person | state machine | M |
| Feature-flag kill switch | Treat a flag as the thing being rolled out, with the same guardian | router abstraction | M |
| Roll forward | Sometimes the right fix is a patched v3, not v1. Model the choice and when rolling back is unsafe (for example a schema change) | scenarios, state machine | L |

Rule if you do any of these: extend `TRANSITIONS` and `tests/test_state_machine.py` first. The table of every allowed and disallowed pair is the project's safety net.

## 3. Realism and integration

Apart from the recordings in `backend/recordings/`, everything so far runs on a simulator the author wrote. These directions test the guardian against things the author did not control.

| Idea | What it is | Where | Effort |
|---|---|---|---|
| Separate processes | Docker Compose with v1, v2, router, traffic and controller as separate containers. A test that points the router at a non-sandbox address and gets a 403 | `docker-compose.yml`, `live/` | M |
| Replay of recorded telemetry (done) | A CSV of windows (version, requests, errors, p50, p95) fed to the same `Guardian`. Run it on real recordings, reported separately from simulated results | `recorded/replay.py`, CLI command | M |
| A real service under load | Run a small open-source web app, add a fault with a proxy, load it with k6 or Locust, collect real latencies | scripts, a second collector | L |
| Network fault injection | Use Toxiproxy to add latency and resets between router and service instead of a flag inside the service | compose file, scenarios | M |
| Prometheus and Grafana | Export windows as metrics, import a dashboard, optionally read windows from Prometheus instead of an in-process collector | collector, compose file | M |
| OpenTelemetry | Emit traces and metrics from the demo service and router | live services | M |
| Notifications | Post incident events to Slack or a webhook | new notifier module, config | S |
| ChatOps approval | A rollback proposal that a person approves with a button or command | API, UI | M |
| CI/CD hook | After a GitHub Actions deploy to a local target, start a guardian watch automatically | workflow, CLI | M |
| Kubernetes study | Run Argo Rollouts or Flagger on `kind` once and write a comparison with this design. Study, not part of the project | a docs page | M |

Replay is the single most valuable item here. It is the only way to show the guardian works on telemetry it did not generate.

## 4. A richer fault and scenario library

More faults mean more of the system is exercised and more honest edge cases appear.

| Idea | What it is | Where | Effort |
|---|---|---|---|
| New fault types | Memory leak (steady degradation then crash), dependency timeout, retry storm, cold-start latency, partial outage of one endpoint, flapping fault that comes and goes, noisy neighbour | `sim/faults.py`, `sim/scenarios.py` | S each |
| Scenario files | Define scenarios in YAML instead of Python, so a person can add one without code | `sim/scenarios.py`, a loader | M |
| Scenario builder UI | Compose a fault from latency, error rate, start, ramp and duration in the browser and run it | new page, API | M |
| Generated scenarios | Use Hypothesis to generate random fault shapes and check properties, such as "a healthy run never rolls back" | `tests/` | M |
| Adversarial scenarios | Search for the fault that is hardest for the policy (for example errors just under the limit, or an alternating pattern that resets the streak) and show what happens | script, results doc | M |
| Metamorphic tests | Doubling the window length should not change the outcome class; adding irrelevant healthy windows before the fault should not change detection delay | `tests/` | S |

## 5. Safety and governance

The project's identity is "safe rollback". These directions make that identity stronger.

| Idea | What it is | Where | Effort |
|---|---|---|---|
| Shadow mode | The guardian observes and logs what it would have done, but does not act. This is how real teams adopt automation. Compare its proposed actions with what people did | `guardian.py` flag, router guard, UI label | S |
| No ping-pong rule | Prevent rolling back, redeploying and rolling back again in a loop. Limit rollbacks per time span and require a person after the limit | state machine, config | M |
| Audit log | An append-only record of every decision and action, optionally hash-chained so tampering is detectable | `orm.py`, `services.py` | M |
| Guardian kill switch | A way to disable the guardian itself, and a test that the system then leaves traffic untouched | API, config | S |
| Approval gates | Some rollbacks need a person: high-traffic hours, large blast radius | state machine, UI | M |
| Change freeze windows | The guardian does not deploy or switch during a freeze, only alerts | policy config | S |
| Authentication and roles | Viewer, operator, admin, so only operators can trigger runs or approve actions | API | M |
| Formal checking of the state machine | Model the transition table in TLA+ or with a small model checker and prove "no rollback without N breaches" and "resolved only after verification" for all sequences | a `formal/` folder | L |
| Property-based safety tests | The cheaper cousin: Hypothesis generates window sequences and checks the same invariants against `Guardian` | `tests/test_properties.py` | S to M |

If you pick one from this section, shadow mode and property-based tests give the most for the effort.

## 6. Reliability of the guardian itself

A safety system must be safer than the thing it protects.

- **Observe the observer.** Export the guardian's own metrics (windows judged, decisions, rejected transitions, scorer failures) and add a self-health page.
- **Fail safe.** Define what happens if the collector stalls, the database is unavailable, or the router admin endpoint does not answer. Default to "take no action and alert", and test each case.
- **Idempotent actions.** A rollback request sent twice must not double-act.
- **Restart safety.** Persist the state machine so a controller restart in the middle of an incident does not lose it.
- **Load and soak tests.** How many windows per second can the collector handle, and what happens at ten times the traffic.

## 7. ML and statistics directions

The anomaly score is advisory today. These directions study it properly without changing the rule that ML never acts alone.

| Idea | What it is | Where | Effort |
|---|---|---|---|
| Detector bake-off | Compare Isolation Forest with a robust z-score, an exponentially weighted average, a change-point method, and a small autoencoder on the same labelled fault windows. Report precision, recall and detection delay | `domain/anomaly.py`, evaluation table | M |
| Proper labels and metrics | You know the ground-truth fault windows. Compute precision, recall, and the false-alert rate per scenario, with spread over seeds | `runner.py`, results doc | S |
| Streaming models | Update the detector online (for example with `river`) instead of training once on healthy windows | `domain/anomaly.py` | M |
| Calibrated scores | Turn the raw score into a probability-like value and check calibration, as in the CI/CD project | anomaly module | M |
| Explanations | Say which feature (errors, latency, request rate) moved the score, shown in the timeline | anomaly module, UI | M |
| Forecasting | Predict expected latency for the next window and flag large residuals | new module | M |
| Recommendation, not action | The model proposes an action and a person approves. The tests that it cannot act alone must stay | approval gate, UI | M |
| LLM incident summaries | Generate a plain-language summary from the timeline's facts only. Mark it advisory and test that it adds no facts that are not in the timeline | new module, UI | M |
| Learned policy tuning | Search for policy numbers that minimise detection delay under a zero-false-rollback constraint, using the simulator. A study, not a production feature | script, results doc | M |

Honesty rule: report where the score helps (unusual but harmless traffic) and where it does not (it raises some false alerts on healthy windows). That mixed result is a better story than a clean win.

## 8. Product and interface

| Idea | What it is | Where | Effort |
|---|---|---|---|
| Live view | Stream windows to the browser as they arrive (server-sent events or WebSocket) | API, run page | M |
| Run live from the UI | Start a live run, show progress | API background task, Scenarios page | M |
| Policy tuning page | Change the numbers, see the trade-off table next to the default | new page, `POST /api/evaluate` config | M |
| Compare runs | Two runs side by side: strips, charts, timelines | new page | M |
| Incident report export | Generate a postmortem (summary, timeline, impact, what the guardian decided and why) as Markdown or PDF | API, UI | M |
| Shareable links and filters | Filters and selected run in the URL | `useUrlState` already exists | S |
| Light colourway | The Console "paper" theme (see `docs/UI_BRIEFS.md`) | `tokens.css` | S |
| Traffic topology view | An SVG diagram of traffic, router, v1 and v2 that moves with Replay (see `docs/UI_POLISH.md`) | new chart component, run page | M |
| Linked charts (built) | One hover or keyboard focus shared by charts, strip, timeline and table (see `docs/UI_POLISH.md`) | run page | M |
| Phone layout and accessibility (built) | Table restack, keyboard and screen reader pass | `Table.tsx`, pages | M |
| Onboarding | A first-run explainer that walks through Hard fault | UI | S |
| Internationalisation | Strings through a catalogue. Marathi is a natural second language for you | UI | M |

## 9. Engineering quality

| Idea | What it is | Effort |
|---|---|---|
| Alembic migrations | Replace `create_all`, add an upgrade test | S |
| Generated API client | Use `npm run gen:api` so frontend types come from the OpenAPI schema | S |
| Playwright end-to-end tests | Against mock mode, run in CI | M |
| Mutation testing | Run `mutmut` on `policy.py` and `guardian.py` to check the tests really catch changes. Report the mutation score | S |
| Coverage report in CI | With a floor | S |
| Security scanning | `pip-audit`, `npm audit`, CodeQL | S |
| Packaging | A `guardian` command installable with pip, a Docker image, a tagged release with a changelog | M |
| Architecture decision records | A short note per decision: fixed thresholds over ML, the unresolved state, two modes | S |
| Performance benchmarks | Windows per second, evaluation time for N seeds | S |

## 10. Presentation and career

| Idea | What it is | Effort |
|---|---|---|
| README polish | Screenshots, a GIF, a Mermaid architecture diagram, the headline result, a CI badge | S |
| Results document | `python -m app.cli results` writes `docs/RESULTS.md` from real runs | S |
| A write-up | A post on "why rollback needs a sustained breach" with your sensitivity table and a real example of a one-window false alarm | M |
| A short demo video | Two minutes, ending with the unresolved case, which is the memorable one | S |
| A talk or lightning talk | For a college or meetup audience | M |
| Comparison note | How this differs from Argo Rollouts, Flagger and Spinnaker analysis, honestly | S |
| Contribute upstream | Fix a docs issue or small bug in a related open-source project you used | M |

## 11. Connect it to your other projects

You planned three projects. Two of them fit together naturally, and a joined story reads stronger than two separate repos.

**A release-safety pipeline.** The CI/CD Intelligence Platform estimates, before a build finishes, how likely it is to fail. The Guardian protects a release after it ships. Together:

1. A pre-deploy gate reads the CI/CD risk score for the change.
2. A high score starts the release as a small canary with stricter thresholds. A low score uses the default.
3. The Guardian watches the rollout and rolls back on a sustained breach, with verified recovery.
4. Outcomes feed back: compare release outcomes with the predicted risk, as the Tracker page in the CI/CD project does.

What it would involve: a small shared API contract (risk score in, policy profile out), a `policy_profile` option in `PolicyConfig`, a scenario that sets the profile from a risk score, and an evaluation comparing "fixed policy" with "risk-aware policy" on the same seeds. It needs canary percentages (Direction 2) to be meaningful. Both projects stay independent repos; the link is a documented interface.

Claim it supports: "combined a pre-deploy failure-risk model with a post-deploy rollback guardian and measured the effect on blast radius in simulation." Keep the words "in simulation".

The Build Coach project could later generate the project scaffolding for either of these, but that is a separate idea.

## 12. Traps to avoid

- **Claiming production readiness.** It ran on simulated traffic. Say so everywhere.
- **Letting ML act.** The rule that ML is advisory is the project's central safety claim. Any direction that weakens it needs a deliberate redesign and new tests, not a quiet change.
- **Hiding the unresolved case.** A recovery that was not verified must never look like success, in the UI, the API or the docs.
- **Adding Kubernetes to feel serious.** It adds setup time and little evidence. Study it; do not build on it unless you have a reason.
- **Numbers typed by hand.** Every figure in the README should come from a script you can rerun.
- **Too many half-finished directions.** Finish two or three, tick them off in `ROADMAP.md`, and stop.
- **Scope creep inside the state machine.** Every new state or event goes in the table with its tests before any other code.

## Keeping this file useful

When you start a direction, move it into `docs/ROADMAP.md` with a priority. When you finish one, record it in the "Status against this plan" section of `docs/PROJECT_PLAN.md`. Add new ideas here as you think of them, with where they would go in the code and an honest effort estimate.
