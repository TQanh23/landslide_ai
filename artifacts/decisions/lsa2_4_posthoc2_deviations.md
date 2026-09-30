# lsa2_4 post-hoc 2 deviations

Plan: `artifacts/decisions/lsa2_4_posthoc2_plan.md` (`e3b6fd0`), which is not edited. Each deviation is committed before the affected analysis continues.

- **D1 (2026-09-30), B reproduction check reference.** The plan requires the point captures to "equal `lsa2_4_part2_capture_rates.csv` exactly". This is infeasible as written: pandas writes CSV floats with 16 significant digits, so the CSV is not an exact record. Recomputed (a) top 20% = 0.9355961705831157 (1075/1149); the CSV holds 0.9355961705831156, while `lsa2_4_part2_result.json` (`capture_rates`, full float repr) holds 0.9355961705831157. The other three values match both files exactly. Change: the exact-equality check is made against `lsa2_4_part2_result.json`. The CSV is also checked, with |diff| ≤ 1e-15. The first run stopped at this check (no output written); nothing else changes.
