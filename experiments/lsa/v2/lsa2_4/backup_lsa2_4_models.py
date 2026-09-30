"""lsa2_4 closure: back up every .joblib under models/lsa/v2/ and verify each copy against its manifest.

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/backup_lsa2_4_models.py

Copies to BACKUP_DIR (relative paths under models/lsa/v2/ preserved), checks SHA256 of source and copy
against the manifest entry that lists the file, and writes models/lsa/v2/lsa_v2_backup_record.json
(mirrored to artifacts/models/) plus a short report. Manifests are read only.
"""
import os

TMP_DIR = r'D:\claude_tmp\lsa2_5'
os.makedirs(TMP_DIR, exist_ok=True)
for _k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER'):
    os.environ[_k] = TMP_DIR

import hashlib  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

MODEL_ROOT = Path('models/lsa/v2')
BACKUP_DIR = Path(r'D:\lsa_v2_model_backup')
MANIFESTS = [MODEL_ROOT / 'lsa_v2_manifest.json', MODEL_ROOT / 'sensitivity/lsa_v2_sens_aspect_sincos_manifest.json',
             MODEL_ROOT / 'sensitivity/lsa_v2_sens_noroad_manifest.json']
RECORD = MODEL_ROOT / 'lsa_v2_backup_record.json'
ART_RECORD = Path('artifacts/models/lsa_v2_backup_record.json')
REPORT = 'lsa2_4_backup_report.md'
REPORT_DIRS = [Path('results/lsa2_4'), Path('reports'), Path('artifacts/results/lsa2_4')]


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def main():
    expected = {}
    for m in MANIFESTS:
        for name, e in json.loads(m.read_text(encoding='utf-8'))['models'].items():
            expected[Path(e['path']).as_posix()] = {'sha256': e['sha256'], 'manifest': m.as_posix(), 'entry': name}
    files = sorted(p for p in MODEL_ROOT.rglob('*.joblib'))
    unlisted = [p.as_posix() for p in files if p.as_posix() not in expected]
    rows, ok_all = [], not unlisted
    for p in files:
        rel = p.relative_to(MODEL_ROOT)
        dst = BACKUP_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        src_h, dst_h = sha256(p), sha256(dst)
        exp = expected.get(p.as_posix(), {})
        ok = bool(exp) and src_h == dst_h == exp['sha256']
        ok_all &= ok
        rows.append({'source': p.as_posix(), 'backup': str(dst), 'relative_path': rel.as_posix(),
                     'bytes': dst.stat().st_size, 'sha256_source': src_h, 'sha256_copy': dst_h,
                     'sha256_manifest': exp.get('sha256'), 'manifest': exp.get('manifest'),
                     'manifest_entry': exp.get('entry'), 'verified_against_manifest': ok})
    rec = {'purpose': 'lsa2_4 closure: backup of all LSA v2 model files', 'backup_path': str(BACKUP_DIR),
           'copy_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'n_files': len(rows),
           'files': rows, 'manifests': [m.as_posix() for m in MANIFESTS], 'unlisted_joblib_files': unlisted,
           'verified_against_manifest': ok_all,
           'note': 'Backup on the same physical disk as the repo (D:); protects against repo/git mistakes, '
                   'not against a D: disk failure. Manifests were not edited.'}
    txt = json.dumps(rec, indent=2) + '\n'
    write_text(RECORD, txt)
    write_text(ART_RECORD, txt)
    L = ['# lsa2_4 model backup report', '', f'Date: {rec["copy_utc"][:10]}. Backup path: `{BACKUP_DIR}` '
         f'(relative paths under `models/lsa/v2/` preserved). Record: `{RECORD.as_posix()}` (mirrored to '
         f'`{ART_RECORD.as_posix()}`). **Verified against manifest: {str(ok_all).lower()}**.', '',
         '| File | Bytes | SHA256 (first 12) | Manifest | Verified |', '|---|---|---|---|---|']
    for r in rows:
        L.append(f'| {r["relative_path"]} | {r["bytes"]:,} | `{r["sha256_copy"][:12]}` | {Path(r["manifest"] or "-").name} | '
                 f'{r["verified_against_manifest"]} |')
    L += ['', f'Unlisted .joblib files: {unlisted or "none"}. {rec["note"]}', '']
    for d in REPORT_DIRS:
        write_text(d / REPORT, '\n'.join(L))
    print('\n'.join(L))
    sys.exit(0 if ok_all else 1)


if __name__ == '__main__':
    main()
