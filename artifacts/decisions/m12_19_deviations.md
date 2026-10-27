# m12_19 deviations

- D1 (G1, before any node was generated): on this Linux container the noise ranges estimated from the Pukrongta TRAIN half differ from `m12_7_sim_check.json` in the last float digits (e.g. `phi_tilt` -0.0442668513105385 vs -0.04426685131053846), so the bitwise check in the plan fails while the input SHA256 checks pass. G1 now accepts equality up to 1e-12 relative and records the bitwise result. G2 (reproduction of m12_8 / m12_10 events and false alarms at k = 1) is unchanged and decides whether the regenerated nodes match.
