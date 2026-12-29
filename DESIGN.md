# Design: Self-Healing Deployment Guardian

The locked system. Every Hallmark run reads this first and screens share it. Change it on purpose; the file is the rule. `frontend/src/tokens.css` is the source of truth for values. It is the same system as the CI/CD Intelligence Platform, so the two projects look related.

## System
- Genre: modern-minimal
- Shape of the first page: app screen (the release room, where a recorded release plays)
- Theme: Console, graphite colourway (from Hallmark, `references/themes/console.md`)
- Axes: dark / grotesk-sans / chromatic-amber, posture restrained
- Signature: the traffic diagram and the state strip, read together. The diagram shows where requests go in one window and how that version is doing. The strip has one cell per window, showing which version served it and what state the guardian was in. The health charts and the timeline follow

## What colour means
Colour carries meaning here. Do not use it for decoration.
- **Amber (`accent`)**: a person is needed or acting. The primary button, a selected filter, a Suspect window, an incident still open.
- **Cool blue (`cool`)**: something was measured. The chart series, detection and recovery times, the Verifying state.
- **Green (`ok`)**: healthy, resolved, as expected. **Red (`bad`)**: breach, rollback, unresolved, a false rollback.
- **Greys (`paper`, `ink`, `muted`, `rule`)**: everything else. Three surface steps and no shadows.

An unresolved incident is red with an outline and the words "needs a person". It is never green and never worded as success.

## Tokens
`tokens.css` is the source of truth. The roles:
```css
:root {
  --color-paper: oklch(17% 0.008 250);  --color-paper-2: oklch(21% 0.009 250);  --color-paper-3: oklch(13.5% 0.007 250);
  --color-ink: oklch(95% 0.005 250);  --color-ink-2: oklch(83% 0.008 250);  --color-muted: oklch(71% 0.01 250);
  --color-rule: oklch(31% 0.01 250);  --color-rule-2: oklch(42% 0.012 250);  --color-field: oklch(54% 0.012 250);
  --color-accent: oklch(82% 0.15 80);  --color-accent-ink: oklch(18% 0.04 75);  --color-accent-soft: oklch(29% 0.05 80);  --color-focus: oklch(82% 0.15 80);
  --color-cool: oklch(77% 0.12 245);  --color-cool-soft: oklch(29% 0.05 245);
  --color-ok: oklch(76% 0.15 150);  --color-ok-soft: oklch(24.5% 0.03 150);  --color-bad: oklch(70% 0.17 25);  --color-bad-soft: oklch(24.5% 0.035 25);
  --font-display: "Host Grotesk Variable", system-ui, sans-serif;  --font-body: var(--font-display);  --font-outlier: "Atkinson Hyperlegible Mono", ui-monospace, monospace;
  --radius-card: 10px;  --radius-pill: 6px;  --rule-hair: 1px;  --shadow-card: none;
}
```
The spacing scale, the type scale (a fixed 1.2 ratio for app screens), the easings and the durations live in `tokens.css`. In Tailwind they are utilities: `bg-paper-2`, `text-muted`, `border-rule`, `font-outlier`, `rounded-card`.

Colourways: graphite (shipped). `paper` (light) is defined in Hallmark's Console theme and not built yet; see `docs/UI_BRIEFS.md`.

## Type
- Host Grotesk for everything a person reads. Weight 500 for headings, never 700. Sentence case everywhere.
- Atkinson Hyperlegible Mono (`font-outlier`) only for what was measured: seconds, milliseconds, percentages, counts, window numbers. Always with `num` (tabular numerals). Also for lines of code and logs that are shown as evidence. Never for labels, heads or buttons.
- Labels, captions and table heads: the body face, one step smaller, `text-muted`, not capitals, not tracked.

## Controls
- Primary: amber fill, 6px radius, 36px high (44px on touch). One per screen.
- Secondary: outlined, same radius and height. Quiet: text only.
- Every control has hover, focus-visible, active, disabled and busy states.

## Layout and data
- Shell: a top bar with two destinations, Release room and Lab. The Lab has a row of its own under it, with Scenarios, Incidents, Evaluation and Tuning, and that row goes along with the page. The bar stays. A banner under it says whether what is on the page is real or simulated.
- Tables before cards. Horizontal rules only, no outer border. Panels are one hairline surface and are never nested.
- Every region that loads data draws four states through `DataState`: loading (a skeleton in the shape of the content), empty (what belongs here and the one action that fills it), error (what broke and what to do), full.
- Filters and values that change a view live in the URL (`useUrlState`).
- Charts are hand-written SVG: one series per chart, one y-axis, zero baseline, a dashed limit line with a label, vertical markers for events. Breaching windows get a red dot. The trade-off chart joins its dots in order and names the default and the chosen one. The traffic diagram outlines the serving version: cool while healthy, red while breaching or unresolved, green only after recovery is verified. One window can be marked on the whole run page: a line on every chart with its value above the plot, an ink outline on the strip, a darker ground (`paper-3`) under the timeline entries and the table row. The mark is ink, never amber, because amber is for focus and for people. The slider moves the same mark, so nothing needs a pointer. Colour is never the only signal: the strip cells, the diagram and table rows carry text.

## The release room
- On arriving, a recorded release plays by itself, so there is something to see before any server is awake. It has the badge "Recorded", its date, and controls to stop it, move in it and choose another. "Try it live" is the primary. Only that button wakes the guardian, and the recording goes on until it is awake.
- At the top, or on the left when there is room: one sentence that says how it stands, the traffic picture, the strip with one cell per check. Beside it the thread of Guardian, Helper and You. Under the picture, once the release is over, what was really wrong, and then the box for questions.
- What was really wrong is one paragraph and three rows: what the guardian, the fixed rules and the helper said. The first two get "Right" or "Wrong", because code can check them. The helper's words get none, because only a reader can. It is never shown before the end.
- The picture is the traffic diagram with real versions. Both get test requests, so both lines can be in use, but colour is only for the version that visitors get. A version that was not asked shows no figures, never "0 failed".
- The guardian's entries have a solid line. The helper's have a dashed one, the name "Helper, an AI", and a badge that says how sure it is: direct evidence, indirect evidence, not sure, its reading of the record, a guess.
- What a sentence rests on opens under it. A changed line is red or green with its minus or plus sign.
- One visitor starts a release, and others watch. The thread says "You" to the one who started it and "A person" to the rest, who see that an answer is awaited but get no buttons for it.
- "Keep it, or not?" stands right under the sentence that says how it stands, because it is the one thing left to a person. The badge is amber, "Keep 1.1" is the primary, "Go back to 1.0" is secondary, and the page says what happens without an answer, and when.
- What was suggested stands in the same place once a release is over: one sentence, two buttons, and what will happen after a yes. Only the one who started the release gets it, and only while nothing newer was released. What was suggested is the primary and the other way is secondary, so nobody has to follow the AI. "New release" is secondary until it is answered. If it can no longer be answered, one muted sentence in its place says why. Everybody else reads the suggestion in the thread. In a recording the same place says what was suggested and what was done about it, with a link to the release that followed.
- "Who decided what" is the short record of a release: one row for each decision, with who, when, what and why. An AI is never in it, and a line says so. The reader is "You", others are "A visitor" or "The owner". The release that a yes started is one press away from there, and so is the one before.
- If one kind of request went wrong although all of them together look fine, the check names it: "Bad, GET /books/{id}".
- Questions are private, and stand with their answers in a panel of their own, not in the thread. A question that got no answer goes back into the field.
- Past releases are a table under the last one. Each opens in the same view, from the top of the page. The one that is open stays open when the next one starts, and a button leads to that one. Its sentence is in the past tense, because visitors may have another version by now. Times are on the reader's own clock.
- Waiting is a normal state. The page says what is waking up and counts the seconds. If the guardian cannot be reached, the page says that what it shows is old. A release that was cut short is "interrupted" and has no result.
- Everybody has the same limits, and the form says how many releases are left today. The field for the owner's key only comes once a limit is reached, and then stays.

## Keyboard and screen readers
`frontend/e2e/keyboard.spec.ts` walks every page with the Tab key and checks most of this.
- Every stop has a name of its own and a whole amber ring. A button that repeats in a table names its row ("Run Hard fault"). In a box that scrolls, draw the ring inside or leave room for it.
- Focus is never lost. A busy button keeps it (`busy`, not `disabled`). A button that goes away hands it over (`handOver`). A new page starts at its top, with the focus on the content.
- `PageHeader` names every page: one h1, the browser tab, and what is said on arriving. No heading level is skipped.
- What only shows as pixels is also said, through `announce()`: a job that starts or ends, the events of a replay. Never every window. A recording that plays by itself says nothing until somebody presses play.
- Every chart has a sentence that says what it shows. Nothing is only in a tooltip.
- Text has a contrast of 4.5 or more on its own ground. The line round a field is `field`, not `rule-2`, because it is what shows that there is a field.

## Motion
- Character: purposeful. Motion shows system activity only: request flow along an edge, the router switching versions, the replay cursor. No decorative or entrance animation. Under reduced motion everything is static.
- The dots in the traffic diagram move only while a replay or a live run is going. At rest they stand still, and under reduced motion the line is drawn thicker instead.
- The recorded release is the only thing that plays by itself. It plays once, for about 15 seconds, and can be stopped. Under reduced motion it stands at its end.
- State changes use `--dur-micro` and `--dur-short`.

## Writing
- Name things by what people do: "Run all scenarios", not "Execute batch".
- Say "timeline" and "ground truth", never "root cause". A timeline is what happened in what order, not why the system failed.
- An unverified recovery is "Unresolved, needs a person". Never imply a fix that was not verified.
- Errors say what happened and what to do, and do not apologise.
- Never invent a figure. Mock mode shows stored simulated runs and says so. The "sandbox demo service" banner is always on screen.

## Exports
`tokens.css` in this project. Tailwind v4 is already wired through `@theme static`. DTCG or shadcn blocks on request, per Hallmark's `export-formats.md`.
