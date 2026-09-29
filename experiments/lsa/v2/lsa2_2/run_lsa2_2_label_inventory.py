"""lsa2_2: Planet label inventory and pre-registered gate evaluation.

Implements artifacts/decisions/lsa2_2_gate_preregistration.md (commit cec4235)
exactly as written. Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_2/run_lsa2_2_label_inventory.py

Thresholds below are quoted from the record; they are not tuned here.
Provenance of all label records: HISTORICAL_EVENT (invariant 4).
"""
import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyproj
import shapely
from shapely.geometry import MultiPoint, mapping, shape
from shapely.ops import transform as shp_transform

sys.path.insert(0, str(Path.cwd()))
from src.lsa.evaluation.spatial_cv import UTM_CRS, assign_spatial_blocks  # noqa: E402

# ---------------------------------------------------------------- inputs
RECORD_PATH = Path('artifacts/decisions/lsa2_2_gate_preregistration.md')
RECORD_COMMIT = 'cec4235'
COOLR_PATH = Path('satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv')
DOMAIN_PATH = Path('data/lsa2_2/northwest_domain_gaul2015.geojson')
DOMAIN_SHA256 = '0a105df4320fd2538e6f1febce9a698199829e487eda874a4dce18f69b5dd864'
V1_CROSSWALK_PATH = Path('results/m2/event_sample_crosswalk.csv')

PLANET_SOURCE = 'Rainfall-induced landslide inventories for Lower Mekong'
EXPECTED_PLANET_COUNT = 4717
DATE_REGEX = r'\d{4}-\d{2}-\d{2}'

BLOCK_5KM = 5000
BLOCK_2KM = 2000
STUDY_BUFFER_M = 5000
SENSITIVITY_MERGE_DAYS = 7

# Thresholds quoted from the record, section 3.
G_LABEL_MIN_POINTS = 300
G_LABEL_PASS_NEFF = 15
G_LABEL_LIMITATION_NEFF = 10
G_EVENTS_MIN_EVENTS = 3
G_EVENTS_MIN_POINTS = 50
G_EVENTS_MIN_NEFF = 3

OUT_DIR = Path('results/lsa2_2')
REPORTS_DIR = Path('reports')
ARTIFACT_GATES_DIR = Path('artifacts/gates')
P = 'lsa2_2_'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_head():
    return subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()


def block_metrics(df, block_size_m):
    """Raw block count, N_eff = (sum n_b)^2 / sum n_b^2, largest block share."""
    blocks = assign_spatial_blocks(df, lon_col='event_lon', lat_col='event_lat', block_size_m=block_size_m)
    n_b = blocks.value_counts().to_numpy(dtype=float)
    return {
        'n_blocks': int(len(n_b)),
        'n_eff': float(n_b.sum() ** 2 / (n_b ** 2).sum()),
        'largest_block_share': float(n_b.max() / n_b.sum()),
    }


def study_area_utm(df, to_utm):
    """Convex hull of the event's in-domain points + 5 km buffer, in EPSG:32648."""
    pts = MultiPoint(list(zip(df['event_lon'], df['event_lat'])))
    return shp_transform(to_utm, pts.convex_hull).buffer(STUDY_BUFFER_M)


def summarise(groups, all_utm, to_utm, v1_pos_ids):
    rows, areas = [], {}
    for key, g in groups:
        m5 = block_metrics(g, BLOCK_5KM)
        m2 = block_metrics(g, BLOCK_2KM)
        area = study_area_utm(g, to_utm)
        areas[key] = area
        inside = all_utm[all_utm.within(area)]
        rows.append({
            'event_key': key,
            'date_min': g['event_date'].min(),
            'date_max': g['event_date'].max(),
            'n_dates': int(g['event_date'].nunique()),
            'n_points': int(len(g)),
            'n_blocks_5km': m5['n_blocks'],
            'n_eff_5km': m5['n_eff'],
            'largest_block_share_5km': m5['largest_block_share'],
            'n_blocks_2km': m2['n_blocks'],
            'n_eff_2km': m2['n_eff'],
            'largest_block_share_2km': m2['largest_block_share'],
            'study_area_km2': float(area.area / 1e6),
            'n_coolr_all_in_study_area': int(len(inside)),
            'n_coolr_planet_in_study_area': int((inside['source_name'] == PLANET_SOURCE).sum()),
            'n_coolr_other_source_in_study_area': int((inside['source_name'] != PLANET_SOURCE).sum()),
            'n_v1_positives_in_event': int(g['event_id'].isin(v1_pos_ids).sum()),
        })
    out = pd.DataFrame(rows).sort_values(['n_eff_5km', 'n_points', 'event_key'],
                                         ascending=[False, False, True]).reset_index(drop=True)
    return out, areas


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    deviations = []

    # ---- integrity of pre-registered inputs
    assert RECORD_PATH.exists(), RECORD_PATH
    domain_hash = sha256(DOMAIN_PATH)
    if domain_hash != DOMAIN_SHA256:
        sys.exit(f'STOP: domain SHA256 {domain_hash} != pre-registered {DOMAIN_SHA256}')

    coolr = pd.read_csv(COOLR_PATH, low_memory=False, dtype={'event_date': str})

    # ---- O1: Planet source string
    planet = coolr[coolr['source_name'] == PLANET_SOURCE].copy()
    citations = sorted(planet['citation'].dropna().unique().tolist())
    if len(planet) != EXPECTED_PLANET_COUNT or not all('Amatya' in c and 'Planet' in c for c in citations):
        sys.exit(f'STOP O1: n={len(planet)} citations={citations}')

    # ---- O3: date strings
    bad_dates = ~coolr['event_date'].fillna('').str.fullmatch(DATE_REGEX)
    if bad_dates.any():
        sys.exit(f'STOP O3: {int(bad_dates.sum())} non-matching, e.g. {coolr.loc[bad_dates, "event_date"].head().tolist()}')

    # ---- domain filter (point within polygon, no bounding box)
    domain_fc = json.loads(DOMAIN_PATH.read_text(encoding='utf-8'))
    domain = shape(domain_fc['features'][0]['geometry'])
    shapely.prepare(domain)
    pts = shapely.points(planet['event_lon'].to_numpy(), planet['event_lat'].to_numpy())
    planet['in_domain'] = shapely.within(pts, domain)
    planet_dom = planet[planet['in_domain']].copy()

    to_utm = pyproj.Transformer.from_crs('EPSG:4326', UTM_CRS, always_xy=True).transform
    all_utm = gpd.GeoDataFrame(
        coolr[['event_id', 'source_name', 'event_date']],
        geometry=gpd.points_from_xy(coolr['event_lon'], coolr['event_lat']), crs='EPSG:4326',
    ).to_crs(UTM_CRS)

    # ---- v1 positives (context only), matched by COOLR event_id
    xw = pd.read_csv(V1_CROSSWALK_PATH)
    v1_pos_ids = set(xw.loc[xw['label'] == 1, 'coolr_event_id'].dropna().astype(int))

    # ---- primary: exact event_date
    inv, areas = summarise(planet_dom.groupby('event_date', sort=True), all_utm, to_utm, v1_pos_ids)
    inv = inv.drop(columns=['date_min', 'date_max', 'n_dates']).rename(columns={'event_key': 'event_date'})
    inv.to_csv(OUT_DIR / f'{P}label_inventory.csv', index=False)

    # ---- sensitivity: single-linkage merge of sorted dates within 7 days
    udates = pd.Series(sorted(planet_dom['event_date'].unique()))
    gaps = pd.to_datetime(udates).diff().dt.days
    cluster = (gaps.isna() | (gaps > SENSITIVITY_MERGE_DAYS)).cumsum()
    date_to_cluster = dict(zip(udates, cluster))
    planet_dom['merge7_cluster'] = planet_dom['event_date'].map(date_to_cluster)
    sens, _ = summarise(planet_dom.groupby('merge7_cluster'), all_utm, to_utm, v1_pos_ids)
    sens = sens.rename(columns={'event_key': 'merge7_cluster'})
    sens.to_csv(OUT_DIR / f'{P}label_inventory_7day_sensitivity.csv', index=False)

    # ---- G-label on the event with the highest 5 km N_eff
    top_neff = inv['n_eff_5km'].max()
    tied = inv.loc[inv['n_eff_5km'] == top_neff, 'event_date'].tolist()
    best = inv.iloc[0]
    n, neff = int(best['n_points']), float(best['n_eff_5km'])
    if n >= G_LABEL_MIN_POINTS and neff >= G_LABEL_PASS_NEFF:
        g_label = 'PASS'
    elif n >= G_LABEL_MIN_POINTS and G_LABEL_LIMITATION_NEFF <= neff < G_LABEL_PASS_NEFF:
        g_label = 'PASS_WITH_LIMITATION'
    else:
        g_label = 'FAIL'
    if len(tied) > 1:
        deviations.append(f'G-label: {len(tied)} events tie on max N_eff ({tied}); record gives no tie-break; '
                          f'script picked {best["event_date"]} by n_points desc, then date asc.')
    # Context only: would a different event have met the G-label conditions?
    other_label_ok = inv[(inv['n_points'] >= G_LABEL_MIN_POINTS)
                         & (inv['n_eff_5km'] >= G_LABEL_LIMITATION_NEFF)
                         & (inv['event_date'] != best['event_date'])]['event_date'].tolist()

    # ---- G-events
    q = inv[(inv['n_points'] >= G_EVENTS_MIN_POINTS) & (inv['n_eff_5km'] >= G_EVENTS_MIN_NEFF)]
    g_events = 'PASS' if len(q) >= G_EVENTS_MIN_EVENTS else 'FAIL'

    # ---- study area of the G-label event
    area_wgs = shp_transform(pyproj.Transformer.from_crs(UTM_CRS, 'EPSG:4326', always_xy=True).transform,
                             areas[best['event_date']])
    (OUT_DIR / f'{P}study_area.geojson').write_text(json.dumps({
        'type': 'FeatureCollection',
        'features': [{'type': 'Feature', 'geometry': mapping(area_wgs), 'properties': {
            'event_date': best['event_date'], 'g_label': g_label,
            'construction': 'convex hull of in-domain Planet points + 5 km buffer (EPSG:32648), reprojected to EPSG:4326',
            'area_km2': float(best['study_area_km2']), 'official_planet_aoi_used': False}}],
    }), encoding='utf-8')

    # ---- gate result
    gate = {
        'milestone': 'lsa2_2',
        'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'preregistration': {'path': RECORD_PATH.as_posix(), 'commit': RECORD_COMMIT, 'sha256': sha256(RECORD_PATH)},
        'inputs': {
            'coolr': {'path': COOLR_PATH.as_posix(), 'sha256': sha256(COOLR_PATH), 'n_records': int(len(coolr))},
            'domain': {'path': DOMAIN_PATH.as_posix(), 'sha256': domain_hash},
            'v1_crosswalk_context_only': {'path': V1_CROSSWALK_PATH.as_posix(), 'sha256': sha256(V1_CROSSWALK_PATH)},
        },
        'open_items': {
            'O1': {'source_name': PLANET_SOURCE, 'n_records': int(len(planet)), 'citations': citations,
                   'resolved': True},
            'O2': {'note': 'GAUL 2015 used as specified; re-export SHA256 matched pre-registered hash'},
            'O3': {'regex': DATE_REGEX, 'n_non_matching': int(bad_dates.sum()), 'resolved': True},
        },
        'counts': {'planet_total': int(len(planet)), 'planet_in_domain': int(len(planet_dom)),
                   'n_events_exact_date': int(len(inv)), 'n_clusters_7day_sensitivity': int(len(sens))},
        'thresholds_quoted_from_record': {
            'G_label': {
                'PASS': 'points >= 300 and N_eff >= 15',
                'PASS_WITH_LIMITATION': 'points >= 300 and 10 <= N_eff < 15',
                'FAIL': 'N_eff < 10 or points < 300',
                'evaluated_on': 'best event by N_eff (5 km blocks)',
            },
            'G_events': 'PASS if >= 3 distinct events each have >= 50 in-domain points AND N_eff >= 3 (5 km)',
            'reported_only': '2 km metrics and 7-day merge sensitivity cannot change any gate outcome',
        },
        'G_label': {
            'outcome': g_label,
            'event_date': best['event_date'],
            'n_points': n,
            'n_eff_5km': neff,
            'n_blocks_5km': int(best['n_blocks_5km']),
            'largest_block_share_5km': float(best['largest_block_share_5km']),
            'n_eff_2km_reported_only': float(best['n_eff_2km']),
            'tied_on_max_n_eff': tied,
            'context_other_events_meeting_label_conditions': other_label_ok,
        },
        'G_events': {
            'outcome': g_events,
            'n_qualifying': int(len(q)),
            'qualifying_events': q[['event_date', 'n_points', 'n_eff_5km']].to_dict('records'),
        },
        'n_deviations': len(deviations),
    }
    for path in (OUT_DIR / f'{P}gate_result.json', ARTIFACT_GATES_DIR / f'{P}gate_result.json'):
        path.write_text(json.dumps(gate, indent=2, ensure_ascii=False), encoding='utf-8')

    # ---- deviations
    dev_md = ['# lsa2_2 deviation log', '',
              f'Pre-registration: `{RECORD_PATH.as_posix()}` (commit {RECORD_COMMIT}). Entries are dated; the record is not edited.', '']
    stamp = datetime.now(timezone.utc).date().isoformat()
    dev_md += [f'- {stamp}: {d}' for d in deviations] or ['No deviations.']
    (OUT_DIR / f'{P}deviations.md').write_text('\n'.join(dev_md) + '\n', encoding='utf-8')

    # ---- environment
    env = {
        'python': sys.version, 'platform': platform.platform(), 'git_head': git_head(),
        'packages': {'pandas': pd.__version__, 'numpy': np.__version__, 'geopandas': gpd.__version__,
                     'shapely': shapely.__version__, 'pyproj': pyproj.__version__},
        'crs_blocks': UTM_CRS, 'block_sizes_m': [BLOCK_5KM, BLOCK_2KM], 'study_buffer_m': STUDY_BUFFER_M,
        'script': 'experiments/lsa/v2/lsa2_2/run_lsa2_2_label_inventory.py',
    }
    (OUT_DIR / f'{P}environment.json').write_text(json.dumps(env, indent=2), encoding='utf-8')

    print(json.dumps({k: gate[k] for k in ('counts', 'G_label', 'G_events', 'n_deviations')}, indent=2, default=str))
    print(inv.head(10).to_string())
    print('--- 7-day sensitivity (top 5)')
    print(sens.head(5).to_string())


if __name__ == '__main__':
    main()
