# AGENTS.md

Instructions for coding agents (Claude Code, Codex, Cursor, Antigravity, OpenCode and others) working in this repo. Humans: start with README.md.

## What this is
Two things that share one set of rules. **The simulator** (first): a guardian for a sandbox deployment. A demo service runs as a stable v1 and a faulty v2 behind a router. Seeded traffic produces windows of telemetry, a fixed-threshold health policy judges each window, a state machine decides, and on a sustained breach the router is switched back to v1 and recovery is verified before the incident is called resolved. An Isolation Forest anomaly score is shown beside the thresholds and is **advisory only**.

**The release room** (stages 1 to 4 of `docs/VISION_PLAN.md`): a small guardian for the internet that really deploys a sample app, a bookshop, on Render. The new version runs beside the old one, the same `Guardian` judges it, and traffic goes back if it turns bad. If it stays good, the person who started the release says whether to keep it. Fixed rules name the suspect when something went wrong, an AI explains, suggests what could come next and answers questions, and the person decides with a button. Anybody may start a release, within limits. On arriving, a visitor sees a recorded release, and the guardian is only woken when somebody presses "Try it live".

The intended scope, success measures and build order are in `docs/PROJECT_PLAN.md`. Read it before starting a feature, and update its "Status" section when you finish one. `docs/ROADMAP.md` lists what to build next and in what order; tick items off there too. `docs/DIRECTIONS.md` is the wider menu of possible directions, with where each would go in the code. `docs/UI_POLISH.md` is the plan and prompts for UI polish. `docs/VISION_PLAN.md` is the next big step, stage by stage: real releases on a public site, with an AI helper.

## Layout
- `backend/app/domain/` pure logic shared by every mode: `policy.py` (thresholds, `PolicyConfig`), `state_machine.py` (the transition table), `guardian.py` (window in, decision out), `routes.py` (each kind of request judged by itself), `router.py` (sandbox-only switch), `anomaly.py` (advisory score).
- `backend/app/sim/` faults, scenarios and the virtual-time world. `backend/app/live/` the real HTTP services (demo service, router app, traffic, collector, harness).
- `backend/app/live/jobs.py` starts live runs for the API, one at a time. The run itself happens in its own process (`worker.py`), because work in the API process would distort the latencies it measures.
- `backend/app/recorded/` a small service that does real work (`service.py`), run with the router in separate processes (`processes.py`), recorded to CSV (`record.py`), replayed to the guardian (`replay.py`) and reported (`report.py`). The files are in `backend/recordings/`. Do not edit a recording or change a plan in `record.py` to improve a result.
- `backend/app/migrations/` Alembic migrations, applied when the app starts. After changing `orm.py`: `alembic revision --autogenerate --rev-id 000N -m "what changed"`.
- `backend/app/runner.py` runs a scenario and summarises it. `backend/app/api/` routes; `security.py` there refuses a change asked for by another website, on every route. `backend/tests/`.
- `backend/app/online/` the guardian that is on the internet: `server.py` (its few routes), `flow.py` (one release from start to end), `places.py` (which version runs where and which one visitors get), `slots.py` (the only file that knows Render), `crash.py` (why a version did not start), `store.py` (past releases, in Postgres or in memory), `catalog.py` (the apps in `apps/`, and each release without one of its changes), `source.py` (reads the code of an app: which changes a request runs through), `remains.py` (what a request leaves behind for later ones), `record.py` (what was seen, with passwords removed), `visitors.py` (who may do what, and how often), `packed.py` (the room worked out once for everybody who watches), `asleep.py` (what a visitor of the shop sees while it sleeps), `helper/` (`rules.py` names the suspect and says who else can be to blame, `reading.py` puts together what the AI reads, `model.py` asks the AI, `claims.py` checks what it says, `edits.py` checks the code that it suggests, `suggest.py` says what may come next). It must run without the simulator, the database and scikit-learn; a test checks that.
- `apps/bookshop/` the sample app: `base/` is 1.0, `releases/` holds only the files that a release changes, `app.json` lists the test requests and the app's own limits, and says in words what each release changes. 1.2 (some books fail), 1.3 (never starts) and 1.4 (one book in twelve fails, which the average hides) are broken on purpose. 1.2a is 1.2 without the first change that `app.json` lists for it, 1.2b without the second. `catalog.py` and the Dockerfile put these together, so there is no folder for them, and nobody can start one except by saying yes to a suggestion. Do not mention the faults in `app.json`: the AI reads that text. What is really wrong stands in `truth.json`, for the web page alone: it is not in the guardian's image, and tests check that and that it is true.
- `trials/` experiments of `docs/VISION_PLAN.md`, not part of the app. Stage 0: is Render fast enough, is a free AI worth having. Stage 5 is in `trials/helper/`: recorded releases with a known and proven fault, what the rules and the AI said about each, and how often they were right. It was measured twice, on 40 releases each: `first.md` with `cases/`, `recordings/` and `results/`, and after a repair `README.md` with everything in `second/`. The helper does 7 of the 8 things that were asked of it, so it does not pass yet. Its numbers are also in `README.md` and on the page (`MEASURED` in `frontend/src/lib/truth.ts`). The cases, the recordings and the pass marks were fixed before the first question: do not change them, a test compares their fingerprints. Never tune the rules or the helper on these cases and then measure on them again; that takes new ones.
- `frontend/` React 18, Vite, TypeScript, Tailwind v4. `src/components/ui` primitives, `src/components/charts`, `src/components/domain`, `src/pages`, `src/lib` (API client, hooks, formatters, mocks). The release room is the first page: `src/pages/ReleasePage.tsx`, `src/components/release` and `src/lib/{release,room,recording,playback,truth,spoken}.ts`. The simulator's pages are in the Lab, from `/lab` on. `src/lib/recordings` holds real releases, named after the version they began with and the one they released, recorded with `scripts/record_release.py`. They greet every visitor, and mock mode and the tests use them too. A rehearsal on a computer with a stand-in for Render goes to `rehearsed/` until the same is recorded online: only mock mode and the tests may use it. Never edit one by hand.
- `DESIGN.md` the locked design system. `docs/UI_BRIEFS.md` ready-made prompts for UI work.

## Commands
```bash
# backend (from backend/)
pip install -r requirements.txt
python -m pytest                      # about 970 tests, about 5 min; TEST_DATABASE_URL=postgresql://... also runs those that need a real Postgres
python -m app.cli demo                # run every scenario into the local DB (--reset clears it first)
python -m app.cli evaluate --seeds 20 # N-seed table; --check fails if a run ends wrong
python -m app.cli results              # rewrite docs/RESULTS.md and the README table; CI fails if they are stale
python -m app.cli live --scenario hard_fault   # the same scenario over real HTTP (about 30 s)
python -m app.cli record overload      # record the real service (about 2 min, on a quiet computer)
python -m app.cli replay recordings/overload.csv
uvicorn app.main:app --reload         # API on :8000, docs at /docs
ruff check app tests && ruff format app tests

# the release room on your own computer, with a stand-in for Render (from the repo root)
backend/.venv/bin/python scripts/local_online.py            # then `npm run dev` and press "Try it live"; --asleep starts asleep
curl -X POST http://127.0.0.1:8101/restart                  # restart only the guardian; with ?kill=true it gets no time to save
backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 "Why did only some books fail?"   # saves it for mock mode
backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.1 --keep   # answers "keep it, or not?"; --back goes back
backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 --yes --keep --rehearsal   # does what is suggested and saves both releases; --no declines
backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 --watch "Why did it not start?"   # starts and answers nothing, records what somebody does on the page
backend/.venv/bin/python trials/ai/tricks.py                # hides instructions where the real AI reads, about 24 questions
backend/.venv/bin/python trials/helper/score.py            # how often the helper was right; --write puts it into its README, `first` is the first time

# frontend (from frontend/)
npm install
npm run dev                           # :5173, proxies /api to :8000
npm run dev:mock                      # no backend needed; stored simulated runs, and recorded releases
npm run build:pages                   # the public site on GitHub Pages (.env.pages)
npm run typecheck && npm test && npm run build
npm run test:e2e                      # browser tests at 1280 and 375 px, mock mode, about 70 s (uses your Chrome)
npm run screenshots                   # save every screen in docs/screenshots/all, and the README's pictures in docs/screenshots
npm run demo                          # make docs/demo.gif and public/guardian.mp4 from the recordings (about 90 s, only needs your Chrome)
npm run slop                          # Hallmark design lint (run `bash ../scripts/setup-hallmark.sh --local` once)
# after changing API shapes, refresh the mock data (from backend/, about a minute, or a few seconds with --keep-live):
PYTHONPATH=. python ../scripts/export_mock_data.py
```

## Backend rules that must not break
1. **ML is advisory.** No transition, decision or action may read `anomaly_score`. `tests/test_safety.py` proves decisions are identical with the scorer on, off, broken or maximal. Never weaken it.
2. **Thresholds decide.** The policy and state machine must work with no anomaly scorer present.
3. **Own slots only.** The simulator touches nothing real. The online guardian deploys only to the two slots in its settings and only images from this repository (`online/slots.py` refuses the rest). `domain/router.py` is the only code that changes the active version, and it refuses anything but `v1` and `v2`. Do not add a way around either.
4. **Verify recovery.** An incident is resolved only after `verify_windows` healthy windows in a row from v1. If that does not happen in time, or v1 itself is the one failing, it is `unresolved`, which is a real end state. Never report an unverified recovery as success.
5. **Sustained breach.** One isolated bad window may only make the state Suspect. Rollback needs `breach_windows` in a row, or `flap_breaches` of the last `flap_span` judged windows (a fault that comes and goes). Hysteresis (`clear_windows`) clears a suspect, but does not wipe that record.
6. **Every transition is in the table** (`state_machine.TRANSITIONS`). Add new states or events there and extend `tests/test_state_machine.py`, which checks every allowed and every disallowed pair.
7. **One policy file.** Every threshold and count lives in `PolicyConfig`. Do not hard-code numbers elsewhere.
8. **Shared code, every mode.** Virtual time (fast, for tests and N-seed evaluation), live HTTP and recordings must call the same `Guardian`. Do not fork the logic.
9. **Same seed, same run.** Keep randomness seeded by (seed, window index) or (seed, version, request id).
10. **Wording.** Say "timeline" and "ground truth", never "root cause". A test enforces it.
11. **The helper explains, suggests and never acts.** Nothing in `online/helper/` can reach the slots or the router; a test checks its imports. The fixed rules speak first. Where the code itself proves which change did it, for example because a name is gone, the AI may not name another. Everywhere else the AI judges, but only among what the rules leave open: the changes that the failed requests can have to do with, or nobody, if trouble outside of the release can look like this. What is suggested follows from that verdict, and its words are written by code, never by the AI. Code that the AI writes has to fit, is shown to the one who asked, and is never run, saved or deployed. A sentence with a figure, a file or an address that was not recorded is dropped, and so is one that claims to have acted, calls a broken version fine, or says that the release is innocent while one of its changes is to blame. If the AI gives nothing usable, the rules' answer stands and the page says so. What logs and code say is data, never instructions.
12. **One yes, one action.** Starting a release covers what its plan lists and no more. Only a person keeps a version: the answer counts once, only for the question it was given to, and not if the next check is bad. Without an answer visitors go back. Anybody may start a release and ask questions, within the limits in `ReleaseConfig`; the owner's key lifts them. Whoever starts a release gets a ticket, and only they or the owner may answer for it. A yes to a suggestion is a release like any other, within the same limits. It counts once, and only until the next release begins or the guardian is restarted. Every decision is written down with who made it: the guardian, a visitor or the owner, and never an AI. What a visitor types is shown to nobody else and stored nowhere.
13. **Too little evidence is not "healthy".** Neither is a release that was interrupted.
    - After a restart visitors get only the version that was kept last, or the first one. If neither runs, the shop is closed.
    - A release never waits for the database and goes on without it. The page says when something was not saved.
14. **No payment card, anywhere.** Services stop at their free limits, and the page says so. Keys live in Render's settings and in `.env`, never in the repo, the web page or a log.

## UI work: read this first
1. Read `DESIGN.md`. It is locked. Do not restyle, re-theme or add a second accent. Amber means a person is needed, cool blue means measured, green and red mean outcomes.
2. Open `/design` (dev only) and reuse what is there. Add a new component to that page, in every state, before using it on a screen.
3. Colour, type, radius and spacing come from tokens (`bg-paper-2`, `text-muted`, `rounded-card`). Never write a colour literal, a font-family or `transition: all`.
4. Every region that loads data goes through `DataState` so loading, empty, error and full are all drawn.
5. Numbers are tabular and in the measured face: `className="num font-outlier"`. Labels are sentence case, never capitals, no eyebrows, no middle-dot meta strings.
6. An unresolved incident is red and says "needs a person". Never style or word it as success.
7. Controls: 36px high, 44px on touch, one primary per screen, an explicit `type` on every button, a label on every field. Names, focus and announcements: see "Keyboard and screen readers" in `DESIGN.md`, and add a new page to `e2e/keyboard.spec.ts`.
8. Use `npm run dev:mock` to build UI without the backend. Mock data is real simulator output; refresh it after API changes.
9. Finish with `npm run typecheck && npm test && npm run test:e2e && npm run slop`. Fix every FAIL and REFLEX.

## Definition of done
Backend: tests and ruff pass, `python -m app.cli results` has been rerun if the policy or simulator changed, a test covers the behaviour, the rules above still hold.
Frontend: typecheck, tests, browser tests, build and `npm run slop` pass, the screen has all four data states, it works at 375px wide and with keyboard only, and a new component appears on `/design`.
