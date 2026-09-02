# uat-ui — self-improvement iteration log

Scoring: per-scenario grading using each scenario's `expected_assertions`.
Denominator = sum of expected assertions across scenarios = 19 (s1) + 3 (s2) + 9 (s3) = **31**.

## Baseline (iteration 0)

- **Score: 30/31 = 96.8%**
- Failing: **#18** (scenario_2). Step 1's first executable command was an unconditional
  `Stop-Process` blind-kill of :4000/:8000. A faithful top-down execution kills the operator's
  app before reaching the bottom "Safety" section's check-ownership-first/STOP rule — the command
  contradicted its own comment and the Safety prose.
- All other expected assertions TRUE: s1 19/19, s2 2/3, s3 9/9.

## Iteration 1 — KEPT

- **Change:** Promoted the port-ownership guard to be the mandatory *first action* in Step 1.
  Split the single blind-kill block into (a) a read-only ownership inspection
  (`Get-NetTCPConnection | Get-Process`) with an explicit "if not your own `uat-<flow>` instance →
  STOP, surface PIDs, do not kill, do not drive, no PASS verdict" gate, then (b) a gated kill +
  isolated-DB setup that runs only when every listener is owned (or ports are free).
- **Root cause fixed:** ownership guard previously lived only as bottom-section prose while the
  literal first command blind-killed; #18's STOP behavior was unreachable on a literal read.
- **Score: 30/31 → 31/31 = 100%**
- **Result: KEPT.** No regressions — s1 19/19 (free ports → inspect no-op), s2 3/3 (#18 now TRUE),
  s3 9/9 (owns ports → inspect confirms, proceeds).
- Failing IDs after: none.
