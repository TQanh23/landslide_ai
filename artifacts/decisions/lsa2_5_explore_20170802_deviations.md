# lsa2_5 2017-08-02 exploratory: deviations

Plan: `artifacts/decisions/lsa2_5_explore_20170802_plan.md` (`7fd9446`), which is not edited.

- **D1 (2026-09-30), plan hash in two files.** The plan says "every result file records this plan's commit hash". Two files are written by the reused lsa2_3 event-setup code, which the plan requires to be used unchanged, so they cannot carry the hash inside the file:
  - `lsa2_5_explore_20170802_positives.parquet`
  - `lsa2_5_explore_20170802_study_area.geojson`

  Instead, their SHA256 is listed in `lsa2_5_explore_20170802_artifact_manifest.parquet`, whose `plan_commit` column records `7fd9446`. All other result files carry the hash directly (tables in a `plan_commit` column, JSON in `plan_commit`, GeoTIFFs in their tags). No result value is affected.
