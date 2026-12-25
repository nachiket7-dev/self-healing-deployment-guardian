# UI briefs for coding tools

Ready-to-paste prompts for Claude Code, Codex, Cursor, Antigravity, OpenCode or any agent that reads `AGENTS.md`. Each one names the files to touch, the constraints that keep the UI consistent, and how to know it is done. Paste one, then add anything specific you want.

## One-time setup

```bash
bash scripts/setup-hallmark.sh           # installs the Hallmark design skill for your agents
bash scripts/setup-hallmark.sh --local   # or: clone it into .hallmark-skill for `npm run slop`
cd frontend && npm install && npm run dev:mock
```

Open `http://localhost:5173/design` to see every component in every state. That page is the reference for the look.

For the bigger visual work (the traffic topology, linked charts, screenshot loop, light theme, README hero assets), use `docs/UI_POLISH.md` instead.

## How to brief an agent well

```text
Read AGENTS.md, DESIGN.md and docs/PROJECT_PLAN.md first. This is an app screen in the locked Console system.

Goal: <what the person using it can do now, in one sentence>
Screen or component: <path, or "new">
Data: <endpoint(s), or "use mocks and refresh src/lib/mock-data.json">
States to draw: loading, empty, error, full (via DataState)
Constraints: tokens only, no new colours, no new dependencies, an unresolved incident is never styled as success
Done when: npm run typecheck, npm test and npm run slop pass; it works at 375px and by keyboard; new components appear on /design
```

## Briefs

### 1. Start a live run from the UI (done)
```text
Today live mode runs from the CLI (`python -m app.cli live`). Add a way to start it from the Scenarios page.
Backend: POST /api/runs with mode "live" returns a run id immediately and runs in a background task;
GET /api/runs/{id} returns the windows seen so far plus a `status` of running or finished. Do not change
the Guardian or the state machine. Frontend: a "Run live" button per scenario (secondary), and on the run
page poll every second while status is running, drawing the strip and charts as windows arrive, with the
same four data states. Keep the replay control working for finished runs. Add backend tests for the status
transitions and a mock for the running state.
```

### 2. Policy tuning view (done)
```text
Add /tuning: a person changes the policy numbers and sees the trade-off. Backend: POST /api/evaluate accepts
an optional `config` object (validated against PolicyConfig, with sane bounds) and returns the same table.
Frontend: labelled number fields for breaching windows, clearing windows, verification windows, error limit
and latency multiple, with the current defaults shown; a Run button; and the result table next to the
default table so the effect on detection delay and false rollbacks is visible. Keep the values in the URL.
Add a short plain-language note on what each lever trades off. Tests: invalid configs are rejected, and
the default config reproduces the current table exactly.
```

### 3. Anomaly score against thresholds
```text
Make the optional "does ML add value" measure its own view at /evaluation/anomaly. Using the existing
anomaly columns from POST /api/evaluate, show per fault scenario: first alert from thresholds versus first
alert from the anomaly score, and false alert windows on healthy and harmless-traffic runs. Add a chart
of detection delay for both with one loud series and one neutral. State in the page copy that the score is
advisory and never acts. Do not change how decisions are made.
```

### 4. Restack the tables on phones
```text
Read AGENTS.md and DESIGN.md. Tables in src/components/ui/Table.tsx currently scroll sideways under 40rem.
Make the runs and incidents tables restack each row into a labelled block on narrow screens, keeping the
outcome badge visible without scrolling. Keep real <table> semantics on wide screens. Add a Table example to
/design at both widths. Done when it reads well at 375px and slop passes.
```

### 5. A light colourway
```text
Read DESIGN.md. Add the Console "paper" colourway (light ground) as an alternative to graphite. Hallmark's
Console theme defines the values: ground oklch(98% 0.006 85), ink oklch(19% 0.010 60), amber oklch(54% 0.14 70),
cool oklch(52% 0.14 250). Re-derive ok, bad and the soft tints for contrast. Switch with prefers-color-scheme
and a toggle in the top bar, stored in localStorage. Change tokens only. Show both colourways on /design.
The strip cells must stay distinguishable in both, including unresolved versus rollback.
```

### 6. Keyboard and screen reader pass
Done once: see `frontend/e2e/keyboard.spec.ts` and the section in `DESIGN.md`. Use it again for a new screen.
```text
Audit every page for keyboard-only use and screen readers. Check focus order, visible focus on every
interactive element, button and link names, table captions, live regions for loading and errors, the replay
slider's announcements, and colour contrast of text on each surface. Check that the state strip and charts
have text equivalents. Fix what fails with token and markup changes only. Report what you changed as file and
one-line reason.
```

### 7. Browser tests and visual QA
Done: see `frontend/e2e/`. Extend those tests when you add a screen.
```text
Add Playwright end-to-end tests against `npm run dev:mock`: run Hard fault and see Resolved with its
timeline; run Fault in both versions and see "Unresolved, needs a person" and no "Resolved"; open Evaluation
and run it. Add screenshot checks at 1280 and 375 pixels wide for Scenarios, Run viewer, Incidents and
Evaluation, add the job to .github/workflows/ci.yml, then look at the screenshots and fix anything that
looks broken.
```

## When something looks off

- If an agent invents a colour, font or card style: point it at `DESIGN.md` and `/design` and ask for the change with tokens only.
- If it adds a modal, hero, gradient or icon tile: this is an app screen. Ask for inline editing or disclosure instead.
- If a number looks made up: it must come from the API or the stored mock data, and mock mode must say so.
- If it makes an unresolved incident look like success: reject the change. That is the point of the project.
