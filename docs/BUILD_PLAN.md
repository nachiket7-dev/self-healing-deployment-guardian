# Build plan: fixes first, then the remaining features

**Status: every phase is done (25 December 2026). What could come next is under "Later, only if wanted".**

This is the working order for finishing the project. It comes from a review that ran the app and tried the edge cases. `ROADMAP.md` still explains why each feature matters; where the order differs, follow this file. Tick a box only when its "Done when" is true.

After phase 4 the project is ready to show. Phases 5 to 7 make it stronger.

## Phase 0. Save a starting point

- [x] `git init`, then commit the project exactly as it is. There is no version history today, so no change can be undone.
- [x] Commit after every numbered step from here on.

## Phase 1. Fix the guardian's decisions

Write a failing test first for each one, then the fix. New numbers go in `PolicyConfig` only.

- [x] **1.1 Notice a frozen version.** Today a hung v2 produces no responses, which counts as "no data", so nothing happens. Add `request_timeout_ms` (2000). The live router answers 504 after that long, and the simulator applies the same limit, so a hang becomes errors. Add a "Hung release" scenario. *Files: `policy.py`, `router_app.py`, `harness.py`, `virtual.py`, `scenarios.py`.*
- [x] **1.2 Say when it cannot see.** If several windows in a row have too few requests to judge, add a timeline entry saying so. It never triggers a rollback, because quiet traffic is not a fault. *File: `guardian.py`.*
- [x] **1.3 Catch on-and-off faults.** Keep "3 bad windows in a row" and add "or 5 bad out of the last 10". Add a "Flapping fault" scenario. This changes rule 5 in `AGENTS.md`, so update that rule in the same commit. *Files: `policy.py`, `guardian.py`, `scenarios.py`, `AGENTS.md`.*
- [x] **1.4 Verify recovery on v1 only.** Windows served by v2 stop counting towards recovery. Three existing tests verify recovery with v2 windows by mistake, so correct them to use v1. *Files: `guardian.py`, `tests/test_policy.py`.*
- [x] **1.5 Stop "rolling back" from v1 to v1.** If v1 itself is failing there is nowhere safe to go, so the incident becomes unresolved and needs a person. Add this event to the transition table first. *Files: `state_machine.py`, `guardian.py`, `tests/test_state_machine.py`.*
- [x] **1.6 Report the worst outcome.** A run with one resolved and one unresolved incident must say unresolved. *File: `runner.py`.*
- [x] **1.7 Describe unfinished runs truthfully.** A run that ends mid-recovery currently reads "the guardian took no action". *File: `frontend/src/lib/describe.ts`.*
- [x] **1.8 Small fixes.** Reject invalid seeds with a clear message instead of a crash. Stop `demo` deleting saved runs unless `--reset` is given. Add `evaluate --check`, which fails when a result is wrong, and use it in CI.
- [x] **1.9 Refresh** the mock data, the README scenario table and `PROJECT_PLAN.md`.

**Done when:** all tests pass, every scenario makes the right rollback decision over 200 seeds, and the hung and flapping scenarios also roll back in live mode.

**Result:** seven of the eight scenarios end as expected on all 200 seeds. The eighth, harmless traffic, does on 199: seed 72 has one window with 2 errors in 39 requests, which is dismissed with no rollback. In live mode the flapping fault is caught by the "3 in a row" rule, because slow answers from the bad windows arrive during the good one, so the new "5 of 10" rule is proven in the simulator and unit tests only.

**Already tried on a scratch copy** (1.1 and 1.3 to 1.5, 200 seeds per scenario):

| | Before | After |
|---|---|---|
| Hung v2, live mode | Never noticed | Rolled back and recovered |
| Two bad windows, one good, repeating | Never rolled back | Rolled back after 35 s, 100 of 100 runs |
| Hard fault detection | 15.0 s | 15.0 s |
| Slow burn detection | 24.2 s | 24.2 s |
| False rollbacks on healthy runs | 0 | 0 |

## Phase 2. Fix the screens

- [x] **2.1 Run page:** give the outcome its own line above the figures, so "Unresolved, needs a person" stops overlapping the detection time.
- [x] **2.2 Charts:** make room for the axis labels and stop the marker labels colliding. Call the harmless traffic drop "Unusual traffic", not "Fault starts".
- [x] **2.3 State strip:** show the red "Rolling back" cell, which is in the legend but never drawn. On phones, label the version only where it changes.
- [x] **2.4 Phone tables:** restack rows so Run buttons and outcomes are visible without scrolling sideways.
- [x] **2.5 Evaluation page:** compare like with like (first bad window against first anomaly alert), show the anomaly score's false alerts, and keep one primary button.
- [x] **2.6 Details:** correct the browser tab title and description (they name the other project), add a favicon, and let the seed box be cleared.
- [x] **2.7 Upgrade `react-router-dom` to 7.18.8** to clear two security advisories. Tried on a scratch copy: typecheck, tests and build pass with no code changes.
- [x] **2.8 Browser tests:** Playwright on mock mode at 1280 and 375 pixels wide. An unresolved run must never read "Resolved". The same script saves the README screenshots.

**Done when:** typecheck, tests, build and `npm run slop` pass, and every screen has been looked at in both widths.

**Result:** 34 browser tests pass at the two widths; 33 of them failed on the old screens. The fair comparison in 2.5 shows the anomaly score flagging the slow burn at 7.8 s against 14.0 s for the first bad window, tying on every other fault, and raising about one false alert per run on harmless traffic.

## Phase 3. Publish it

- [x] **3.1** Create the GitHub repository and push.
- [x] **3.2** Get CI green on GitHub, including the new browser tests, and add the badge.
- [x] **3.3** Add `python -m app.cli results`, which writes `docs/RESULTS.md`: limits first, then the evaluation table and a sensitivity table. No number typed by hand.
- [x] **3.4** README: screenshots, a Mermaid architecture diagram and a one-paragraph summary.

**Done when:** a fresh clone works by following only the README.

**Result:** CI passed on its first run on GitHub. It regenerates `docs/RESULTS.md` on Linux and gets exactly the numbers written on a Mac. Cloning from GitHub and following only the README gave a working app. The results also show that 2 bad windows in a row would do as well as 3 in this simulator, and faster, so step 4.1 below matters.

## Phase 4. Policy tuning page

- [x] **4.1 Add a harder scenario first**, such as a two-window spike. With today's scenarios, 2 bad windows beats 3: it is 5 s faster with no false rollbacks. The page would argue against the project's own default.
- [x] **4.2** `POST /api/evaluate` accepts an optional, validated `config`.
- [x] **4.3** `/tuning`: change the numbers and see your table beside the default, plus a chart of detection time against false rollbacks. Values live in the URL.
- [x] **4.4** Tests: the default config reproduces the current table exactly, and bad configs are rejected.

**Done when:** the page shows a real trade-off, and the default is either justified by it or changed.

**Result:** The default stays at 3, and is now described as a choice. A setting of N rides out blips shorter than N windows and rolls back on anything longer, so 3 costs 5 s on a hard fault and buys tolerance of a 10 s blip. No run in a simulator can say whether 10 s is the right length. `docs/RESULTS.md` has the full table.

## Phase 5. Live runs from the browser

- [x] **5.1** Add Alembic migrations, because this phase is the first to change the database tables.
- [x] **5.2** Start a live run in the background, save each window as it arrives, allow one at a time, and mark runs cut off by a restart as interrupted.
- [x] **5.3** A "Run live" button, with the strip and charts filling in as windows arrive.
- [x] **5.4** Show the advisory anomaly score in live mode, and label the sped-up clock (a live run reports 3 s where the simulator reports 15 s).

**Done when:** a hard fault can be watched from start to verified recovery without the terminal.

**Result:** A live run starts from the Scenarios page and fills in once a second. It runs in its own process, because sharing one with the API made a healthy release look five times slower while an evaluation ran beside it. Stopping the backend halfway leaves the run marked as interrupted, with the windows it had measured. Live recovery takes a window longer than simulated (20 s against 15 s at normal speed): requests already on their way to v2 finish in the first window after the rollback, and that window does not count.

## Phase 6. Test it on data the simulator did not make

Until this phase every number came from our own simulator. That was the project's biggest weakness.

- [x] **6.1** Run v1, v2 and the router as separate processes on local ports, doing real work, with a fault caused by real overload.
- [x] **6.2** Record their windows to a CSV file.
- [x] **6.3** `python -m app.cli replay <file>` feeds a recording to the same `Guardian`. Runs with no known fault time must say so.
- [x] **6.4** Report these results separately in `RESULTS.md`, including anything that goes badly.

**Done when:** at least one healthy and one failing recording are in the repo with their results.

**Result:** five recordings of a small service that really does the work, with the plans committed before the first one was made. The guardian was right in four:

- A healthy release under three times the traffic was left alone.
- An overloaded release was rolled back, and 329 requests failed. With nobody acting, 1,325 did.
- A cold cache that took two windows to fill was ridden out.
- **It was wrong once.** With twice as many prices to work out, the guardian asked for a rollback in the last bad window, just before v2 had got over it. This is the limit that the blip table in `RESULTS.md` predicts: three bad windows in a row are rolled back, whatever the cause.

It also found a fault that the simulator could not: the router did not count a request whose connection was dropped abruptly, so the guardian could not see it. That is fixed.

What it still does not show: the service, the traffic and the mistakes are our own, on one computer, recorded once each.

## Phase 7. The memorable part

- [x] **7.1** The traffic diagram on the run page: requests flowing to v1 or v2, switching at the rollback (`UI_POLISH.md`, U1). Update the motion rules in `DESIGN.md` in the same commit.
- [x] **7.2** Hovering or using the keyboard on one chart highlights the same window everywhere (U2).
- [x] **7.3** Keyboard and screen reader pass.
- [x] **7.4** Retake the screenshots and record a short demo GIF (`npm run demo`; it writes the GIF itself, so `ffmpeg` is not needed).

**Result:** the run page shows the rollback as one picture, and one window can be followed through every chart, the strip, the timeline and the table, by mouse, touch or keyboard.

The README opens with a 14 second GIF (0.9 MB) of the hard fault being replayed. Recording it showed that in windows from 1024 to 1279 pixels wide the version names above the state strip ran together. That is fixed, and the browser tests now cover those widths too.

What the keyboard and screen reader pass found and fixed:

- The focus was lost after Run, Replay, Run evaluation and Compare. A replay could not be paused.
- Nine buttons were all called "Run", every page had the same title, and there was no way past the menu.
- The reasons behind a verdict were only in a tooltip, so a keyboard, a phone and a screen reader never got them. They are a column now.
- Focus rings were cut off in the menu and in every table, and the outline of the fields was too faint.
- A chart was only a name to a screen reader. Now a sentence says what it shows, and a live run or a replay says what happens.

Not checked: a real screen reader, and any browser other than Chrome. The checks read what Chrome gives to one. Not fixed: the cells for a healthy window in the state strip are faint (1.1 against the panel, where 3 is the usual minimum for graphics), so by eye they are hard to tell from windows that are not reached yet. The text for screen readers does tell them apart.

## Later, only if wanted

Docker Compose, a light theme, canary percentages.

## Left out on purpose

Kubernetes, Prometheus and Grafana. They take a lot of setup and prove little about the guardian.

## Rules that hold throughout

- The anomaly score never decides anything.
- The router only ever switches between v1 and v2.
- A recovery that was not verified is never shown as success.
- Every number in the README comes from a script.
