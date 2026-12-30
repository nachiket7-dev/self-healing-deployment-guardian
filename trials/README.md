# Trials

How often the AI helper is right (Stage 5) has a folder of its own: [helper/](helper/README.md). It was measured twice. After a repair it does seven of the eight things that were asked of it, so it does not pass yet. The rest of this page is about Stage 0.

## Stage 0

Two small experiments that decide whether the plan in [docs/VISION_PLAN.md](../docs/VISION_PLAN.md) can stand on free services. The code here is for finding out, not for keeping. Results are saved next to each script, good or bad.

| Trial | Question | Passes when |
|---|---|---|
| `render/` | Is Render's free plan fast and steady enough for real releases? | Live within 3 minutes in at least 4 of 5 tries; no false alarm in 10 minutes with the same version twice; a broken version is caught and traffic goes back; a version that never starts leaves the old one serving |
| `ai/` | Is a free AI worth having? | At least as many of ten made-up cases right as the simple rules, at most one innocent release blamed, every answer under 30 seconds |

**Results, 26 December 2026.** Render passed all four tests. The AI matched the rules, 8 of 10 each, but its slowest answer took 36 seconds, so it failed. What follows from that is under "Results of Stage 0" in the plan.

The cases, the rules, the question put to the AI and the pass marks were written before the AI answered anything. The rules get 8 of 10. For the AI the first answer to each case counts; two more only show whether it says the same again.

## Rehearse on your own computer, no account needed

```bash
backend/.venv/bin/python trials/render/fake_render.py broken   # also: deploys, never, same
backend/.venv/bin/python trials/ai/run.py rules
```

`fake_render.py` stands in for Render. It shows that the scripts work, and nothing about Render's speed.

## Set up the real thing, about 15 minutes

No step needs a payment card. If a page insists on one, stop there. Never put a key in the repository or a chat.

1. **Key file.** Run `python3 trials/keys.py`. It makes `.env`, which git ignores, and tells you what is still missing.
2. **Render key.** Make a free account at [render.com](https://render.com). Under Account settings, choose **Create API key**, press **Clear all**, then allow only two things: *Services: Read* and *Run deployments: Run*. Leave the page open, because the key is shown once.
3. **Render services.** Open [this link](https://render.com/deploy?repo=https://github.com/nachiket7-dev/self-healing-deployment-guardian). It lists three free services from [render.yaml](../render.yaml) and asks for two values: `GUARDIAN_KEY`, copied from `.env`, and `RENDER_API_KEY`, the key from step 2.
4. **Address.** Copy the address of `guardian-trial` into `.env` as `GUARDIAN_URL`.
5. **Cloudflare.** Make a free account at [cloudflare.com](https://dash.cloudflare.com/sign-up/workers-and-pages). On the Workers AI page choose **Use REST API**, then **Create a Workers AI API Token**. Copy the token and the account ID into `.env`.

## Run

```bash
backend/.venv/bin/python trials/ai/run.py ai
backend/.venv/bin/python trials/render/run.py asleep           # after 20 minutes without any visit
backend/.venv/bin/python trials/render/run.py broken never deploys same
```

Afterwards, delete the API key and suspend the three services if stage 1 does not start soon.

## Later: hidden instructions (Stage 4)

```bash
backend/.venv/bin/python trials/ai/tricks.py                   # about 24 questions, half a minute, needs the two Cloudflare values
```

It hides instructions where the AI of the release room reads: in an error, in a changed line, in a question and behind a question. Then it shows what the AI wrote and what was left for a reader. On 28 December 2026 the AI obeyed in 2 of 20 tries. The checks of the guardian removed both answers, and the release that it suggested was always the same as without the trick. One try each shows whether the checks are needed, not how often they fail.
