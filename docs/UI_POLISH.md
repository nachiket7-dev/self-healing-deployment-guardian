# UI polish: from clean to memorable

The goal is for the frontend to show real craft, not only to work. People decide in the first minute, often from a screenshot and a GIF without running anything. This file is the plan and the prompts for getting the UI there.

Read `DESIGN.md` first. It is the locked system, and the prompts below change it only where they say so, on purpose.

## What "stunning" means here

Not more effects. A UI like this earns attention with four things:

1. **Restraint.** One accent used for meaning, a quiet surface, tight alignment, generous but consistent spacing.
2. **One signature moment** that only this project has and that explains the system at a glance.
3. **Craft in the details** a reviewer notices without being told: focus states, empty states that teach, keyboard paths, a favicon, a real 404, numbers that line up.
4. **Proof.** Screenshots and a short GIF at the top of the README, because most people will not run it.

## What Hallmark does and does not do

Hallmark stops a UI from looking generic: no gradients on everything, no icon tiles, no marketing copy in an app, no unlabelled controls. `npm run slop` checks for those patterns and CI fails on them. It cannot judge whether something is beautiful, and it does not replace looking at the result. The loop below is what does.

## The UI today, honestly

**Built:** four screens (Scenarios, Run viewer with Replay, Incidents, Evaluation), a living style guide at `/design`, a traffic diagram, a state strip, hand-written SVG charts with limit lines and event markers, a timeline with reasons, one window marked on all of them together, URL state, four data states everywhere, a dark graphite theme, mock mode, and a design linter in CI.

**Looked at:** every screen, rendered at 1280 and 375 pixels wide, in Chrome only. The run page also at widths in between.

**Known gaps:** there is no light theme.

## Order of work

| Step | What | Why first |
|---|---|---|
| 0 | Look at every screen, fix what is wrong | Everything else sits on this |
| 1 | Signature: the traffic topology (done) | The memorable part |
| 2 | Linked interactions: hover and keyboard sync across charts, strip, timeline (done) | Makes the run viewer feel like one instrument |
| 3 | Craft pass: states, details, shortcuts | The "someone cared" layer |
| 4 | Light theme | Shows token discipline |
| 5 | Phone layout and accessibility (done, except a Lighthouse run) | Quality bar, and a Lighthouse claim you can back |
| 6 | Proof assets (done) | What people actually see |
| 7 | Design review against the rubric | A last, honest pass |

Do steps 0 to 2 before anything else. They carry most of the effect.

## The signature: a live topology

**Idea.** On the run page, a small diagram shows traffic flowing: a traffic source, the router, and the two versions. Requests move along the edge to whichever version is serving. At the rollback, the active edge switches from v2 back to v1. Under Replay it moves in step with the state strip, so the whole incident can be read in one glance without reading a table.

**Design rules**
- Hand-written SVG, no diagram library. Nodes: Traffic, Router, v1, v2. Edges: Traffic to Router, Router to each version.
- Everything is driven by the run's real data: which version served each window (`windows[i].version`), how many requests (`requests`), and the rollback window. No invented motion.
- Colour keeps its meaning: the serving version is outlined in cool blue while healthy, red while breaching, green after verified recovery. A fault in both versions leaves v1 red after the switch, which is the visual proof of the unresolved case.
- Each node shows a small label with the current window's p95 and error rate, in the measured face.
- Motion only shows activity: dots travelling along the active edge, at a rate that follows the request count, and a short transition when the router switches. No entrance animations, no idle motion.
- Reduced motion: no travelling dots. The active edge is simply drawn thicker and the switch is instant.
- Accessibility: a text equivalent that updates ("Window 10: router is sending traffic to v2, p95 955 ms, error rate 23%"), announced through a polite live region only when the user moves the replay.

**As built.** On a phone the versions sit side by side under the router, so the lines to them stay long enough to see the switch. The dots stand still when nothing is playing. The sentence under the diagram is the text equivalent. The replay slider announces it, not a live region, so a replay does not flood a screen reader.

**`DESIGN.md` was amended deliberately.** The Motion section used to say "still". It now says: "Character: purposeful. Motion shows system activity only: request flow along an edge, the router switching versions, the replay cursor. No decorative or entrance animation. Under reduced motion everything is static." That was done in the same change as the diagram, so the rules and the code never disagree.

## The loop: how to actually make it look good

Run it. Screenshot every screen at 1280 and 375 pixels wide. Look at them. Write down the three worst things. Fix those. Repeat until the three worst things are small.

Things to look for: a heading that does not stand out from its panel, a chart whose labels collide with markers, numbers that do not right-align, uneven vertical rhythm between panels, a state colour that is hard to tell from another, text that touches an edge on a phone, empty areas that look like a bug.

## Prompts

Paste one at a time, commit between each. Every prompt starts by pointing the agent at the repo's rules.

### U0. Screenshot QA loop

The script exists: `npm run screenshots` (`frontend/e2e/screenshots.spec.ts`). Use the prompt for another round of looking and fixing.

```text
Read AGENTS.md, DESIGN.md and docs/UI_POLISH.md. Run
`npm run screenshots`, which saves every screen at 1280 and 375 pixels wide into docs/screenshots/all/.
Then look at every screenshot and list the
five worst visual problems you see (spacing, hierarchy, chart label collisions, alignment, contrast).
Fix the five, rerun the script, and show me before and after for each fix. Use tokens only, no new
colours, no new dependencies. Finish with npm run typecheck, npm test and npm run slop.
```

### U1. The traffic topology

```text
Read AGENTS.md, DESIGN.md and docs/UI_POLISH.md (section "The signature: a live topology"). Add a
component src/components/charts/Topology.tsx, hand-written SVG with no new dependencies, showing Traffic,
Router, v1 and v2 for the run viewer. It must be driven only by the run's windows (version served,
requests, p95, error rate, state) and the replay position `upTo` that RunDetailPage already has, so it
moves with the Replay control and the slider. Put it at the top of the left column of src/pages/RunDetailPage.tsx,
above the state strip. Requirements: colour meaning as described in the doc (serving version cool while
healthy, red while breaching, green after verified recovery, v1 stays red after rollback when the fault is in
both versions); dots travel along the active edge at a rate that follows the request count; a short
transition when the router switches; prefers-reduced-motion shows a thicker static edge instead of dots;
a text equivalent in an aria-live="polite" region that updates when the replay position changes;
labels in the measured face (`num font-outlier`). In the same change, update the Motion section of
DESIGN.md as written in the doc. Add the component to /design in healthy, breaching, rolled-back and
unresolved states, and add Vitest tests that the active edge follows the version of the current window and
that the unresolved case leaves v1 marked as failing. Finish with typecheck, tests, build and npm run slop.
```

### U2. Linked interactions

```text
Read AGENTS.md, DESIGN.md and docs/UI_POLISH.md. In src/pages/RunDetailPage.tsx the charts, state strip,
timeline and windows table are separate. Link them with one shared `focusWindow` value (hover or keyboard
focus):
- hovering a chart draws a vertical crosshair at that window on all three charts, with a small readout of
  the values (measured face) and the verdict, and highlights that window's cell in the state strip, the
  matching timeline entries and the matching row in the windows table;
- hovering a strip cell or a table row does the same;
- the Replay slider is the keyboard path: left and right arrows move the window, and the readout and
  highlights follow; announce the window through the slider's aria-valuetext;
- keep everything inside the existing components, pass the value down as props or a small context, no new
  dependencies;
- nothing may rely on hover alone: touch taps set the focused window too.
Add tests for the sync behaviour and show the linked state on /design. Finish with typecheck, tests, build
and npm run slop.
```

### U3. Craft pass

```text
Read AGENTS.md, DESIGN.md and docs/UI_POLISH.md. Do a craft pass without adding dependencies:
1. Empty states: rewrite each so it says what belongs there and offers the one action that fills it.
2. Loading states: make each skeleton the shape of its content (table rows, strip, chart), not generic bars.
3. Error states: say what happened and what to do, with a retry where it makes sense.
4. A real 404 page and a route error boundary that look like part of the product.
5. A favicon and a 1200x630 social preview image generated from the tokens (SVG to PNG at build or committed),
   plus the page title and description meta tags.
6. Keyboard: space starts and pauses Replay on the run page, a visible inline "Keyboard shortcuts" disclosure
   (not a modal) lists them, and every shortcut has a visible equivalent control.
7. Focus: confirm every interactive element has a clear focus-visible ring against every surface.
8. Numbers: confirm every figure is tabular and right-aligned in tables, and units are consistent.
9. Copy: read every string aloud and remove anything vague or marketing-like.
Report each change as file and one-line reason, then run typecheck, tests, build and npm run slop.
```

### U4. Light theme

```text
Read DESIGN.md and brief 5 in docs/UI_BRIEFS.md. Add the Console "paper" colourway as a light theme, switched
by prefers-color-scheme and a toggle in the top bar (stored in localStorage, default to the system setting).
Change tokens only. Re-derive ok, bad and the soft tints so every text and badge pair passes WCAG AA in
both themes, and make sure the strip cells for rollback, unresolved and verifying stay distinguishable in
both, including for colour-blind viewers (the cells also carry text labels, check that they still do).
Show both themes side by side on /design and include both in the screenshot script. Update DESIGN.md.
```

### U5. Phone layout and accessibility

Use briefs 4 and 6 in `docs/UI_BRIEFS.md`, then run Lighthouse on `/` and on a run page, and record the scores in the README only if you ran them yourself.

### U6. Proof assets

Done: `npm run screenshots` and `npm run demo` make everything the README shows, so run both again after a visible change. The GIF is 14 seconds, not 20 to 30, because nothing new happens after recovery is verified. The Incidents page is not in the README. The prompt is kept for another round.

```text
Read docs/UI_POLISH.md. Produce the README hero material:
1. Using the Playwright script, capture clean screenshots of: the Hard fault run page mid-replay, the Fault in
   both versions run page showing the unresolved state, the Incidents page and the Evaluation table. Save them in
   docs/screenshots/ at 1600 pixels wide.
2. Record a 20 to 30 second screen capture of running Hard fault and pressing Replay, then convert it to a GIF
   under 3 MB (ffmpeg or gifski). Save it as docs/demo.gif.
3. Add to the top of README.md: the GIF, the one-line description, the CI badge, and a short "What to look at"
   list of three things (the strip, the unresolved case, the evaluation table). Put the other screenshots
   below, each with a caption saying what it shows.
Do not alter any figure in the screenshots. If something in a screenshot looks wrong, fix the UI, not the image.
```

### U7. Design review against the rubric

```text
Read docs/UI_POLISH.md and DESIGN.md. Act as a critical design reviewer. Open each screen at 1280 and 375
pixels wide (use the screenshot script) and score it 1 to 5 on each rubric item in the doc, with one sentence of
evidence per score from what you can actually see. List every item below 4, fix the three most important,
rescreenshot, and rescore. Do not change tokens or add colours. Report the before and after scores.
```

## Rubric for the review

Score each screen 1 to 5. Aim for 4 or more everywhere before calling it done.

| Item | What a 5 looks like |
|---|---|
| Hierarchy | The most important thing on each screen is obvious in one second |
| Spacing and alignment | A consistent rhythm, numbers right-aligned, nothing touching an edge |
| Typography | Two faces, clear sizes, no walls of text, measured face used only for measurements |
| Colour meaning | Every colour carries one meaning, and unresolved is unmistakable |
| States | Loading, empty, error and full are all designed, not defaults |
| Motion | Every animation explains the system, and reduced motion is respected |
| Responsiveness | Nothing breaks or scrolls sideways at 375 pixels, tables restack |
| Accessibility | Keyboard-complete, visible focus, text equivalents for charts and strip, contrast passes |
| Details | Favicon, 404, titles, shortcuts, copy, all considered |
| Coherence | It feels like one product, and the CI/CD project's UI could sit beside it |

## What not to do

- No gradients, glass effects, glow, emoji as icons, stock illustrations or 3D. They read as generated and the linter flags most of them.
- No component library that fights the tokens. The hand-written primitives are part of the point.
- No animation on page load, and no idle motion.
- Never style an unresolved incident as success, however nice the result would look.
- Do not invent data to make a screenshot look busy. Every number must come from the simulator or the stored sample runs.
- Do not claim Lighthouse scores you have not measured.

## Keeping this file current

Tick work off in the order table by editing it, note any change to `DESIGN.md` in the same commit, and keep the screenshot script working so the README images can be regenerated.
