"""lsa2_3: positives and study area for one event (D3 procedure, lsa2_2 deviation log).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_3/run_lsa2_3_event_setup.py --event 2018-06-23

Positives: Amatya points whose District is dated to the event in manuscript Table 1, inside a
footprint of their own District, not inside a footprint of a different-event District, and inside
the GAUL 2015 domain. Study area: (convex hull of positives + 5 km) ∩ event footprints ∩ domain.
For 2018-06-23 the rebuilt study area must equal results/lsa2_2/lsa2_2_study_area_amatya.geojson.
Also runs the pre-registered OSM completeness check (ohsome highway length).
Labels: HISTORICAL_EVENT.
"""
import argparse
import hashlib
import importlib.util
import json
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

sys.path.insert(0, str(Path.cwd()))
from src.lsa.evaluation.spatial_cv import UTM_CRS  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    'lsa2_2_reinv', 'experiments/lsa/v2/lsa2_2/run_lsa2_2_amatya_reinventory.py')
_reinv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_reinv)
EVENT_TABLE, EVENT_COLS = _reinv.EVENT_TABLE, _reinv.EVENT_COLS

AMATYA_ZIP = Path('data/lsa2_2/amatya2022_Landslides_LMR.zip')
AMATYA_ZIP_SHA256 = 'e20b3dcbda1807af766791e3b39e1b65034a1654c45537209c6b2ce13c1c70f2'
DOMAIN_PATH = Path('data/lsa2_2/northwest_domain_gaul2015.geojson')
DOMAIN_SHA256 = '0a105df4320fd2538e6f1febce9a698199829e487eda874a4dce18f69b5dd864'
REF_STUDY_AREA = {'2018-06-23': (Path('results/lsa2_2/lsa2_2_study_area_amatya.geojson'),
                                 'd4bb138da01ea42f38e71a6c3dbdf5c76dea426d92a568e5d3b7b7e02958958b')}
OHSOME_LENGTH_URL = 'https://api.ohsome.org/v1/elements/length'
OHSOME_FILTER = 'type:way and highway=*'
OSM_SNAPSHOT = '2016-01-01'
COMPLETENESS_COMPARE = {'2018-06-23': '2018-06-01', '2017-10-10': '2017-10-01'}
STUDY_BUFFER_M = 5000
OUT_DIR = Path('results/lsa2_3')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, indent=2, default=str)
        f.write('\n')


def study_area_path(event):
    return REF_STUDY_AREA[event][0] if event in REF_STUDY_AREA else OUT_DIR / f'lsa2_3_study_area_{event}.geojson'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--event', required=True)
    event = ap.parse_args().event
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, h in ((AMATYA_ZIP, AMATYA_ZIP_SHA256), (DOMAIN_PATH, DOMAIN_SHA256)):
        if sha256(p) != h:
            sys.exit(f'STOP: SHA256 mismatch for {p}')

    ev = pd.DataFrame(EVENT_TABLE, columns=EVENT_COLS)
    if event not in set(ev['event_key']):
        sys.exit(f'STOP: unknown event {event}')
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(AMATYA_ZIP).extractall(tmp)
        pts = gpd.read_file(Path(tmp) / 'Landslides_LMR/Landslides_LMR.shp').to_crs(UTM_CRS).reset_index(names='amatya_id')
        fps = gpd.read_file(Path(tmp) / 'Landslides_LMR/Footprint.shp').to_crs(UTM_CRS).reset_index(names='fp_id')
    domain = gpd.read_file(DOMAIN_PATH).to_crs(UTM_CRS).geometry.iloc[0]
    fps = fps.merge(ev[['District', 'event_key']], on='District', how='left')

    vn = pts[pts['Country'] == 'Vietnam'].merge(ev[['District', 'event_key']], on='District', how='left')
    hits = gpd.sjoin(vn[['amatya_id', 'District', 'event_key', 'geometry']],
                     fps[['fp_id', 'District', 'event_key', 'geometry']], predicate='within',
                     lsuffix='pt', rsuffix='fp')
    own = set(hits.loc[hits['District_pt'] == hits['District_fp'], 'amatya_id'])
    amb = set(hits.loc[hits['event_key_pt'] != hits['event_key_fp'], 'amatya_id'])
    ev_pts = vn[vn['event_key'] == event].copy()
    ev_pts['in_own_footprint'] = ev_pts['amatya_id'].isin(own)
    ev_pts['ambiguous'] = ev_pts['amatya_id'].isin(amb)
    ev_pts['in_domain'] = ev_pts.within(domain)
    pos = ev_pts[ev_pts['in_own_footprint'] & ~ev_pts['ambiguous'] & ev_pts['in_domain']].copy()

    per_district = ev_pts.groupby('District').agg(
        n_total=('amatya_id', 'size'),
        n_outside_own_footprint=('in_own_footprint', lambda s: int((~s).sum())),
        n_ambiguous=('ambiguous', 'sum'),
        n_out_of_domain=('in_domain', lambda s: int((~s).sum())),
    ).join(pos.groupby('District').size().rename('n_positives')).fillna(0).astype(int).reset_index()

    hull = pos.union_all().convex_hull.buffer(STUDY_BUFFER_M)
    ev_fp = fps[fps['event_key'] == event]
    area = hull.intersection(ev_fp.union_all()).intersection(domain)
    sa = gpd.GeoDataFrame({'event_key': [event],
                           'construction': ['(convex hull of assigned in-domain Amatya points + 5 km) '
                                            '∩ event footprints ∩ GAUL 2015 domain (D3)'],
                           'footprint_ids': [','.join(map(str, ev_fp['fp_id']))]},
                          geometry=[area], crs=UTM_CRS)
    sa_path = study_area_path(event)
    if event in REF_STUDY_AREA:
        ref_path, ref_hash = REF_STUDY_AREA[event]
        if sha256(ref_path) != ref_hash:
            sys.exit(f'STOP: reference study area hash mismatch for {ref_path}')
        ref = gpd.read_file(ref_path).to_crs(UTM_CRS).geometry.iloc[0]
        sym = ref.symmetric_difference(area).area
        if sym > 1.0:  # m2; tolerance for GeoJSON coordinate rounding
            sys.exit(f'STOP: rebuilt study area differs from reference by {sym:.1f} m2')
    else:
        sa.to_crs(4326).to_file(sa_path, driver='GeoJSON')
        sym = None

    pos_ll = pos.to_crs(4326)
    out = pd.DataFrame({
        'point_id': [f'pos_{i}' for i in pos['amatya_id']],
        'amatya_id': pos['amatya_id'].values, 'district': pos['District'].values,
        'lon': pos_ll.geometry.x.values, 'lat': pos_ll.geometry.y.values,
        'x': pos.geometry.x.values, 'y': pos.geometry.y.values,
    }).sort_values('point_id').reset_index(drop=True)
    pos_path = OUT_DIR / f'lsa2_3_positives_{event}.parquet'
    out.to_parquet(pos_path, index=False)

    # OSM completeness check (pre-registration section 3)
    sa_wgs = gpd.read_file(sa_path)[['geometry']]
    sa_wgs['id'] = f'lsa2_3_study_area_{event}'
    body = {'bpolys': sa_wgs.to_json(), 'filter': OHSOME_FILTER,
            'time': f'{OSM_SNAPSHOT},{COMPLETENESS_COMPARE[event]}'}
    r = requests.post(OHSOME_LENGTH_URL, data=body, timeout=600)
    r.raise_for_status()
    res = {x['timestamp'][:10]: x['value'] for x in r.json()['result']}
    ratio = res[OSM_SNAPSHOT] / res[COMPLETENESS_COMPARE[event]]

    report = {
        'event': event, 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'n_positives': int(len(out)), 'per_district': per_district.to_dict('records'),
        'positives': {'path': pos_path.as_posix(), 'sha256': sha256(pos_path)},
        'study_area': {'path': sa_path.as_posix(), 'sha256': sha256(sa_path), 'area_km2': float(area.area / 1e6),
                       'footprint_ids': ','.join(map(str, ev_fp['fp_id'])),
                       'rebuilt_vs_reference_symdiff_m2': sym},
        'osm_completeness': {'request': {'url': OHSOME_LENGTH_URL, 'filter': OHSOME_FILTER, 'time': body['time'],
                                         'bpolys': 'study area polygon'},
                             'response_sha256': hashlib.sha256(r.content).hexdigest(),
                             'api_version': r.json().get('apiVersion'),
                             'length_m': res, 'ratio': ratio, 'limitation_triggered': ratio < 0.5},
    }
    write_json(OUT_DIR / f'lsa2_3_event_setup_{event}.json', report)
    print(json.dumps(report, indent=2, default=str))


if __name__ == '__main__':
    main()
