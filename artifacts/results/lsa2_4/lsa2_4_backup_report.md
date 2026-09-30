# lsa2_4 model backup report

Date: 2026-09-30. Backup path: `D:\lsa_v2_model_backup` (relative paths under `models/lsa/v2/` preserved). Record: `models/lsa/v2/lsa_v2_backup_record.json` (mirrored to `artifacts/models/lsa_v2_backup_record.json`). **Verified against manifest: true**.

| File | Bytes | SHA256 (first 12) | Manifest | Verified |
|---|---|---|---|---|
| lsa_v2_et_2017-10-10.joblib | 50,021,753 | `48b5b06be138` | lsa_v2_manifest.json | True |
| lsa_v2_et_2018-06-23.joblib | 19,005,113 | `140eedf5614d` | lsa_v2_manifest.json | True |
| sensitivity/lsa_v2_sens_et_aspect_sincos_2017-10-10.joblib | 43,333,145 | `7d759704616e` | lsa_v2_sens_aspect_sincos_manifest.json | True |
| sensitivity/lsa_v2_sens_et_aspect_sincos_2018-06-23.joblib | 16,292,825 | `5286f1065043` | lsa_v2_sens_aspect_sincos_manifest.json | True |
| sensitivity/lsa_v2_sens_et_noroad_2017-10-10.joblib | 54,654,377 | `7f645fc8a69f` | lsa_v2_sens_noroad_manifest.json | True |

Unlisted .joblib files: none. Backup on the same physical disk as the repo (D:); protects against repo/git mistakes, not against a D: disk failure. Manifests were not edited.
