"""lsa2_2 D4: re-evaluate the pre-registered gates on the Amatya et al. (2022) inventory.

COOLR holds an incomplete copy of the Amatya inventory (see lsa2_2 deviation D3/D4).
Same thresholds and N_eff definition as artifacts/decisions/lsa2_2_gate_preregistration.md;
the record itself is not edited. Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_2/run_lsa2_2_amatya_reinventory.py

Event assignment (fixed before counting):
  1. point District -> Table 1 event date (Vietnam rows only)
  2. point must lie inside >= 1 footprint of its own District
  3. point is AMBIGUOUS if it also lies inside a footprint of a District with a different
     Table 1 event; ambiguous points are excluded from every event and counted
  4. point must lie inside the six-province GAUL 2015 domain
Labels: HISTORICAL_EVENT.
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd

sys.path.insert(0, str(Path.cwd()))
from src.lsa.evaluation.spatial_cv import UTM_CRS, assign_spatial_blocks  # noqa: E402

AMATYA_ZIP = Path('data/lsa2_2/amatya2022_Landslides_LMR.zip')
AMATYA_ZIP_SHA256 = 'e20b3dcbda1807af766791e3b39e1b65034a1654c45537209c6b2ce13c1c70f2'
COOLR_PATH = Path('satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv')
DOMAIN_PATH = Path('data/lsa2_2/northwest_domain_gaul2015.geojson')
V1_CROSSWALK_PATH = Path('results/m2/event_sample_crosswalk.csv')  # v1 positives with source (no negatives)
V1_DATASET_PATH = Path('results/m5/temporally_valid_dataset.parquet')  # frozen; read only, for v1 negatives
V1_DATASET_SHA256 = '9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711'
COOLR_GATE_PATH = Path('results/lsa2_2/lsa2_2_label_inventory.csv')
PLANET_SOURCE = 'Rainfall-induced landslide inventories for Lower Mekong'
OUT_DIR = Path('results/lsa2_2')
P = 'lsa2_2_'

# Amatya et al. accepted manuscript (NTRS 20210026415): Table 1 (p. 20) event dates,
# Table 2 (p. 21) satellite and pre/post image dates. Vietnam rows, transcribed verbatim.
EVENT_TABLE = [
    # district,        province,          event_key,    table1_date,               satellite,     pre_image,               post_image
    ('Mu Chang Chai', 'Yen Bai',         '2017-08-02', '2 - 3 August, 2017',       'RapidEye',    '2016-02-09',            '2017-12-22'),
    ('Muong La',      'Son La',          '2017-08-02', '2 - 3 August, 2017',       'RapidEye',    '2016-02-09',            '2017-12-22'),
    ('Bat Xat',       'Lao Cai',         '2017-08-23', '23 - 28 August, 2017',     'PlanetScope', '2017-05-28',            '2017-12-20'),
    ('Da Bac',        'Hoa Binh',        '2017-10-10', '10 - 11 October, 2017',    'RapidEye',    '2016-02-08',            '2017-12-19'),
    ('Phu Yen',       'Son La',          '2017-10-10', '10 - 11 October, 2017',    'RapidEye',    '2016-02-08/2016-02-11', '2017-12-19/2017-12-22'),
    ('Tram Tau',      'Yen Bai',         '2017-10-10', '10 - 11 October, 2017',    'RapidEye',    '2016-02-08/09/11',      '2017-12-19/2017-12-22'),
    ('Sin Ho',        'Lai Chau',        '2018-06-23', '23 - 24 June, 2018',       'RapidEye',    '2016-02-08',            '2019-02-07'),
    ('Tam Duong',     'Lai Chau',        '2018-06-23', '23 - 24 June, 2018',       'PlanetScope', '2018-02-16',            '2018-11-03'),
    ('Than Uyen',     'Lai Chau',        '2018-06-23', '23 - 24 June, 2018',       'PlanetScope', '2018-04-08',            '2018-11-03'),
    ('Vi Xuyen',      'Ha Giang',        '2018-06-23', '23 - 24 June, 2018',       'PlanetScope', '2017-05-28',            '2018-11-02'),
    ('Phong Tho',     'Lai Chau',        '2018-08-03', '3 August, 2018',           'PlanetScope', '2018-03-02',            '2018-11-29'),
    ('Muong Lat',     'Thanh Hoa',       '2018-08-27', '27 August - 1 September, 2018', 'PlanetScope', '2017-12-19',       '2018-11-01'),
    ('Nha Trang',     'Khanh Hoa',       '2018-11-18', '18 November, 2018',        'PlanetScope', '2018-11-02',            '2018-11-21'),
    ('Phong Dien',    'Thua Thien-Hue',  '2020-10-12', '12 October 2020',          'PlanetScope', '2020-01-14',            '2021-01-25'),
    ('Huong Hua',     'Quang Tri',       '2020-10-18', '18 October 2020',          'PlanetScope', '2020-03-07/08',         '2020-12-28/29'),
]
EVENT_COLS = ['District', 'province', 'event_key', 'table1_date', 'satellite', 'pre_image', 'post_image']

# Thresholds quoted from the pre-registration, section 3 (unchanged).
G_LABEL_MIN_POINTS, G_LABEL_PASS_NEFF, G_LABEL_LIMITATION_NEFF = 300, 15, 10
G_EVENTS_MIN_EVENTS, G_EVENTS_MIN_POINTS, G_EVENTS_MIN_NEFF = 3, 50, 3
STUDY_BUFFER_M = 5000
EXCLUSION_M = 250


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def block_metrics(df, size):
    b = assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=size)
    n_b = b.value_counts().to_numpy(dtype=float)
    return len(n_b), float(n_b.sum() ** 2 / (n_b ** 2).sum()), float(n_b.max() / n_b.sum())


def evaluate_gates(inv):
    best = inv.sort_values(['n_eff_5km', 'n_points', 'event_key'], ascending=[False, False, True]).iloc[0]
    n, neff = int(best['n_points']), float(best['n_eff_5km'])
    if n >= G_LABEL_MIN_POINTS and neff >= G_LABEL_PASS_NEFF:
        g_label = 'PASS'
    elif n >= G_LABEL_MIN_POINTS and G_LABEL_LIMITATION_NEFF <= neff < G_LABEL_PASS_NEFF:
        g_label = 'PASS_WITH_LIMITATION'
    else:
        g_label = 'FAIL'
    q = inv[(inv['n_points'] >= G_EVENTS_MIN_POINTS) & (inv['n_eff_5km'] >= G_EVENTS_MIN_NEFF)]
    g_events = 'PASS' if len(q) >= G_EVENTS_MIN_EVENTS else 'FAIL'
    return best, g_label, q, g_events


def main():
    if sha256(AMATYA_ZIP) != AMATYA_ZIP_SHA256:
        sys.exit('STOP: Amatya zip hash mismatch')
    tmp = OUT_DIR / '_amatya_unzip'
    zipfile.ZipFile(AMATYA_ZIP).extractall(tmp)
    pts = gpd.read_file(tmp / 'Landslides_LMR/Landslides_LMR.shp').to_crs(UTM_CRS).reset_index(names='amatya_id')
    fps = gpd.read_file(tmp / 'Landslides_LMR/Footprint.shp').to_crs(UTM_CRS).reset_index(names='fp_id')
    domain = gpd.read_file(DOMAIN_PATH).to_crs(UTM_CRS).geometry.iloc[0]

    ev = pd.DataFrame(EVENT_TABLE, columns=EVENT_COLS)
    missing = set(ev['District']) - set(pts['District']) | set(ev['District']) - set(fps['District'])
    if missing:
        sys.exit(f'STOP: Table 1 districts not found in shapefiles: {missing}')
    fps = fps.merge(ev[['District', 'event_key']], on='District', how='left')
    ev['footprint_ids'] = ev['District'].map(fps.groupby('District')['fp_id'].apply(lambda s: ','.join(map(str, s))))

    vn = pts[pts['Country'] == 'Vietnam'].merge(ev[['District', 'event_key']], on='District', how='left')
    assert vn['event_key'].notna().all(), 'Vietnam point with a district not in Table 1'

    # footprint containment
    hits = gpd.sjoin(vn[['amatya_id', 'District', 'event_key', 'geometry']],
                     fps[['fp_id', 'District', 'event_key', 'geometry']], predicate='within',
                     lsuffix='pt', rsuffix='fp')
    own = hits[hits['District_pt'] == hits['District_fp']].groupby('amatya_id').size()
    other_event = hits[hits['event_key_pt'] != hits['event_key_fp']].groupby('amatya_id')['event_key_fp'] \
        .agg(lambda s: ','.join(sorted(set(s))))
    vn['in_own_footprint'] = vn['amatya_id'].isin(own.index)
    vn['other_event_footprints'] = vn['amatya_id'].map(other_event)
    vn['ambiguous'] = vn['other_event_footprints'].notna()
    vn['in_domain'] = vn.within(domain)
    vn['assigned'] = vn['in_own_footprint'] & ~vn['ambiguous']

    # match to COOLR (context: which Amatya points COOLR lacks)
    c = pd.read_csv(COOLR_PATH, low_memory=False, dtype={'event_date': str})
    cg = gpd.GeoDataFrame(c, geometry=gpd.points_from_xy(c['event_lon'], c['event_lat']), crs=4326).to_crs(UTM_CRS)
    near = gpd.sjoin_nearest(vn[['amatya_id', 'geometry']], cg[['geometry']], distance_col='d')
    vn['in_coolr'] = vn['amatya_id'].map(near.groupby('amatya_id')['d'].min() < 1.0)

    # per-district accounting table (C1)
    acc = vn.groupby('District').agg(
        n_total=('amatya_id', 'size'), n_outside_own_footprint=('in_own_footprint', lambda s: int((~s).sum())),
        n_ambiguous=('ambiguous', 'sum'), n_assigned=('assigned', 'sum'),
        n_assigned_in_domain=('assigned', lambda s: int((s & vn.loc[s.index, 'in_domain']).sum())),
        n_in_coolr=('in_coolr', 'sum'),
        ambiguous_with=('other_event_footprints', lambda s: ','.join(sorted(set(','.join(s.dropna()).split(',')) - {''})))
    ).reset_index()
    ev_out = ev.merge(acc, on='District', how='left')
    ev_out.to_csv(OUT_DIR / f'{P}amatya_event_table.csv', index=False)

    # inventory on assigned, in-domain points (C2)
    lab = vn[vn['assigned'] & vn['in_domain']].copy()
    ll = lab.to_crs(4326)
    lab['lon'], lab['lat'] = ll.geometry.x.values, ll.geometry.y.values
    rows = []
    for key, g in lab.groupby('event_key'):
        nb5, ne5, mx5 = block_metrics(g, 5000)
        nb2, ne2, mx2 = block_metrics(g, 2000)
        rows.append({'event_key': key, 'districts': ','.join(sorted(g['District'].unique())), 'n_points': len(g),
                     'n_blocks_5km': nb5, 'n_eff_5km': ne5, 'largest_block_share_5km': mx5,
                     'n_blocks_2km': nb2, 'n_eff_2km': ne2, 'largest_block_share_2km': mx2,
                     'n_in_coolr': int(g['in_coolr'].sum())})
    inv = pd.DataFrame(rows).sort_values('n_eff_5km', ascending=False).reset_index(drop=True)
    inv.to_csv(OUT_DIR / f'{P}amatya_label_inventory.csv', index=False)

    best, g_label, q, g_events = evaluate_gates(inv)
    coolr_inv = pd.read_csv(COOLR_GATE_PATH, dtype={'event_date': str})
    cb, c_label, cq, c_events = evaluate_gates(coolr_inv.rename(columns={'event_date': 'event_key'}))

    # study area of the selected event: (hull + 5 km) ∩ event footprints ∩ domain
    sel = lab[lab['event_key'] == best['event_key']]
    hull = sel.union_all().convex_hull.buffer(STUDY_BUFFER_M)
    ev_fp = fps[fps['event_key'] == best['event_key']].union_all()
    area = hull.intersection(ev_fp).intersection(domain)
    sa = gpd.GeoDataFrame({'event_key': [best['event_key']],
                           'construction': ['(convex hull of assigned in-domain Amatya points + 5 km) '
                                            '∩ event footprints ∩ GAUL 2015 domain (D3)'],
                           'footprint_ids': [','.join(map(str, fps.loc[fps['event_key'] == best['event_key'], 'fp_id']))]},
                          geometry=[area], crs=UTM_CRS)
    sa_path = OUT_DIR / f'{P}study_area_amatya.geojson'
    sa.to_crs(4326).to_file(sa_path, driver='GeoJSON')

    # C3 context: v1 samples within 250 m of an Amatya point that COOLR lacks
    if sha256(V1_DATASET_PATH) != V1_DATASET_SHA256:
        sys.exit('STOP: frozen M5 dataset hash mismatch')
    lacking = vn[~vn['in_coolr']][['geometry']]

    def n_near(df):
        g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df['lon'], df['lat']), crs=4326).to_crs(UTM_CRS)
        j = gpd.sjoin_nearest(g[['geometry']], lacking, distance_col='d', max_distance=EXCLUSION_M)
        return int(len(j.index.unique()))

    xw = pd.read_csv(V1_CROSSWALK_PATH)
    v1_pos_planet = xw[(xw['label'] == 1) & (xw['event_source'] == PLANET_SOURCE)]
    m5 = pd.read_parquet(V1_DATASET_PATH, columns=['lon', 'lat', 'label'])
    v1_neg = m5[m5['label'] == 0]
    c3 = {'v1_planet_positives': int(len(v1_pos_planet)),
          'v1_planet_positives_within_250m_of_missing_amatya': n_near(v1_pos_planet),
          'v1_negatives_m5': int(len(v1_neg)),
          'v1_negatives_within_250m_of_missing_amatya': n_near(v1_neg),
          'n_amatya_vietnam_missing_from_coolr': int(len(lacking))}

    result = {
        'deviation': 'D4 (re-evaluation on Amatya inventory; thresholds and N_eff definition unchanged)',
        'inputs': {'amatya_zip': {'path': AMATYA_ZIP.as_posix(), 'sha256': AMATYA_ZIP_SHA256},
                   'domain': {'path': DOMAIN_PATH.as_posix(), 'sha256': sha256(DOMAIN_PATH)},
                   'coolr': {'path': COOLR_PATH.as_posix(), 'sha256': sha256(COOLR_PATH)}},
        'accounting_vietnam': {'n_total': int(len(vn)), 'n_outside_own_footprint': int((~vn['in_own_footprint']).sum()),
                               'n_ambiguous_excluded': int(vn['ambiguous'].sum()),
                               'n_assigned': int(vn['assigned'].sum()), 'n_assigned_in_domain': int(len(lab))},
        'amatya': {'G_label': {'outcome': g_label, 'event_key': best['event_key'], 'n_points': int(best['n_points']),
                               'n_eff_5km': float(best['n_eff_5km']),
                               'largest_block_share_5km': float(best['largest_block_share_5km'])},
                   'G_events': {'outcome': g_events, 'n_qualifying': int(len(q)),
                                'qualifying': q[['event_key', 'n_points', 'n_eff_5km']].to_dict('records')}},
        'coolr_3aa1abf': {'G_label': {'outcome': c_label, 'event_key': cb['event_key'], 'n_points': int(cb['n_points']),
                                      'n_eff_5km': float(cb['n_eff_5km'])},
                          'G_events': {'outcome': c_events, 'n_qualifying': int(len(cq))}},
        'selected_event_study_area': {'path': sa_path.as_posix(), 'area_km2': float(area.area / 1e6),
                                      'sha256': sha256(sa_path)},
        'c3_context_not_gating': c3,
    }
    (OUT_DIR / f'{P}amatya_gate_result.json').write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')

    pd.set_option('display.width', 250)
    print(ev_out[['District', 'event_key', 'satellite', 'pre_image', 'post_image', 'footprint_ids', 'n_total',
                  'n_outside_own_footprint', 'n_ambiguous', 'ambiguous_with', 'n_assigned', 'n_assigned_in_domain',
                  'n_in_coolr']].to_string())
    print(inv.to_string())
    print(json.dumps({k: result[k] for k in ('accounting_vietnam', 'amatya', 'coolr_3aa1abf',
                                             'selected_event_study_area', 'c3_context_not_gating')}, indent=2, default=str))


if __name__ == '__main__':
    main()
