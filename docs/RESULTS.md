<!-- Written by `python -m app.cli results`. Do not edit: CI fails if a number here is changed by hand. -->

# Results

## What these results do not show

- **Nothing here is real traffic.** Every request, latency and error comes from this project's own simulator. The results show that the control logic works, not how it would behave in production.
- **The same author chose the faults and the limits.** Most faults are large compared with the limits, so catching them is not hard. That is also why many spreads are 0.0: it is not a sign of precision.
- **Time comes in steps.** Windows last 5 s, so nothing can be noticed sooner than that.
- **This is the simulated clock.** Live mode runs the same guardian over real HTTP, but it is not measured here.

## How they were made

```bash
cd backend && python -m app.cli results
```

Each scenario ran 200 times, with seeds 0 to 199. The anomaly score table uses seeds 0 to 19, because scoring is slow. Delays are mean ± standard deviation. The same seed always gives the same run.

<details>
<summary>The policy settings used</summary>

| Setting | Value |
| --- | --- |
| `window_seconds` | 5 |
| `min_requests` | 20 |
| `no_signal_windows` | 3 |
| `error_rate_limit` | 0.05 |
| `latency_multiple` | 2 |
| `latency_floor_ms` | 400 |
| `request_timeout_ms` | 2000 |
| `breach_windows` | 3 |
| `flap_breaches` | 5 |
| `flap_span` | 10 |
| `clear_windows` | 2 |
| `verify_windows` | 3 |
| `verify_timeout_windows` | 10 |
| `baseline_windows` | 4 |
| `anomaly_high` | 0.65 |

</details>

## Every scenario with the default policy

| Scenario | Should end | Ended that way | Rollbacks | Detection delay | Time to verified recovery |
| --- | --- | --- | --- | --- | --- |
| Healthy release | No incident | 200 of 200 | 0 | n/a | n/a |
| Hard fault | Resolved | 200 of 200 | 200 | 15.0 ± 0.0 s | 15.0 ± 0.0 s |
| Hung release | Resolved | 200 of 200 | 200 | 15.0 ± 0.0 s | 15.0 ± 0.0 s |
| Slow burn | Resolved | 200 of 200 | 200 | 24.2 ± 2.0 s | 15.0 ± 0.0 s |
| Flapping fault | Resolved | 200 of 200 | 200 | 35.0 ± 0.0 s | 15.0 ± 0.0 s |
| Transient spike | Dismissed, no rollback | 200 of 200 | 0 | n/a | n/a |
| Fault in both versions | Unresolved, needs a person | 200 of 200 | 200 | 15.0 ± 0.0 s | n/a |
| Unusual traffic, healthy service | No incident | 199 of 200 | 0 | n/a | n/a |

Unusual traffic, healthy service ended differently in 1 of 200 runs: seed 72 (dismissed, no rollback).

## Is the default too slow, or too eager?

| Bad windows in a row | Hard fault detected | Slow burn detected | Flapping fault detected | False rollbacks |
| --- | --- | --- | --- | --- |
| 1 | 5.0 ± 0.0 s | 14.1 ± 2.3 s | 5.0 ± 0.0 s | 201 of 600 |
| 2 | 10.0 ± 0.0 s | 19.2 ± 2.0 s | 10.0 ± 0.0 s | 0 of 600 |
| 3 (default) | 15.0 ± 0.0 s | 24.2 ± 2.0 s | 35.0 ± 0.0 s | 0 of 600 |
| 5 | 25.0 ± 0.0 s | 34.1 ± 2.1 s | 35.0 ± 0.0 s | 0 of 600 |

False rollbacks are counted over the 3 scenarios that should never roll back. The second rule, 5 bad windows of the last 10, stays on in every row, so it caps how late a flapping fault is caught.

**These runs do not show that 3 is the best number.** Here 2 also gives no false rollback, and catches the hard fault 5 s sooner. The simulator's transient spike lasts a single window, so nothing here tests a longer blip. The default of 3 is a safety margin chosen by the author.

## The anomaly score against the thresholds

The score is advisory and never triggers an action. Both delays count from the start of the fault to the end of the first window that was flagged, so neither includes the wait for a sustained breach.

| Scenario | First bad window | First anomaly alert | False alerts per run |
| --- | --- | --- | --- |
| Healthy release | n/a | n/a | 0.05 |
| Hard fault | 5.0 ± 0.0 s | 5.0 ± 0.0 s | 0.00 |
| Hung release | 5.0 ± 0.0 s | 5.0 ± 0.0 s | 0.00 |
| Slow burn | 14.0 ± 2.0 s | 7.8 ± 3.3 s | 0.00 |
| Flapping fault | 5.0 ± 0.0 s | 5.0 ± 0.0 s | 0.30 |
| Transient spike | 5.0 ± 0.0 s | 5.0 ± 0.0 s | 0.05 |
| Fault in both versions | 5.0 ± 0.0 s | 5.0 ± 0.0 s | 0.00 |
| Unusual traffic, healthy service | n/a | n/a | 1.10 |

## What this supports

- **Detects faults quickly.** From the start of the fault to a confirmed breach: hard fault 15.0 ± 0.0 s, hung release 15.0 ± 0.0 s, slow burn 24.2 ± 2.0 s, flapping fault 35.0 ± 0.0 s and fault in both versions 15.0 ± 0.0 s.
- **Verifies recovery before saying so.** From the rollback to verified recovery: hard fault 15.0 ± 0.0 s, hung release 15.0 ± 0.0 s, slow burn 15.0 ± 0.0 s and flapping fault 15.0 ± 0.0 s. With a fault in both versions, 200 of 200 runs ended unresolved and none was reported as fixed.
- **Does not roll back a healthy release.** 0 false rollbacks in 600 runs that should not roll back. Even so, with none in 600 runs the true rate in this simulator could still be up to about 0.5% (95% confidence).
- **The anomaly score is a second opinion.** On average the score first alerts earlier than the thresholds on slow burn; at the same time as the thresholds on hard fault, hung release, flapping fault, transient spike and fault in both versions. It is noisiest on unusual traffic, healthy service, with 1.10 false alerts per run.
