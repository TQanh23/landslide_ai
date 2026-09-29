"""lsa2_3: dataset manifest for both events (specification S2 category lists; CLAUDE.md invariant 7 inputs).

Run from the repo root after event setup, negative sampling, feature extraction and block size:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_3/run_lsa2_3_dataset_manifest.py

S2 (+ D3: class 80 never kept): land-cover categories with < 1% of an event's full sample (positives + all 3 x N_pos negatives)
are merged into "other"; labels are not used. For out-of-event validation the training event's list
is applied to the test event and unseen classes map to "other".
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

EVENTS = ['2018-06-23', '2017-10-10']
OUT_DIR = Path('results/lsa2_3')
MIN_CATEGORY_SHARE = 0.01
WATER_CLASS = 80  # D3: never kept as a category


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(name):
    return json.loads((OUT_DIR / name).read_text(encoding='utf-8'))


def category_list(lc):
    share = lc.astype(int).value_counts(normalize=True).sort_index()
    kept = [int(c) for c, s in share.items() if s >= MIN_CATEGORY_SHARE and int(c) != WATER_CLASS]
    merged = [int(c) for c, s in share.items() if s < MIN_CATEGORY_SHARE or int(c) == WATER_CLASS]
    return {'categories': kept, 'merged_into_other': merged,
            'shares': {str(int(c)): float(s) for c, s in share.items()}}


def main():
    manifest = {'milestone': 'lsa2_3', 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                'preregistration': {'path': 'artifacts/decisions/lsa2_3_preregistration.md', 'commit': '16e0958'},
                'specification_log': 'artifacts/decisions/lsa2_3_deviations.md',
                'deviations_applied': ['D1 road source', 'D2 range estimator', 'D3 water mask on positives',
                                       'D4 lines within bbox + 50 km',
                                       'D5 Vietnam + China 2016-01-01 roads (pyosmium, D5a)'],
                'caveat_C1': 'OSM completeness 2016 vs event: 0.878 (2018-06-23), 0.565 (2017-10-10)',
                'provenance': 'HISTORICAL_EVENT (Amatya et al. 2022 positives; sampled negatives)',
                'one_hot_rule': 'S2: <1% of the event full sample -> "other"; training list applied to test event',
                'events': {}}
    cats = {}
    for ev in EVENTS:
        setup = load(f'lsa2_3_event_setup_{ev}.json')
        neg = load(f'lsa2_3_negatives_{ev}_run.json')
        fx = load(f'lsa2_3_feature_extraction_{ev}.json')
        bs = load(f'lsa2_3_block_size_{ev}.json')
        ds_path = Path(fx['dataset']['path'])
        if sha256(ds_path) != fx['dataset']['sha256']:
            raise SystemExit(f'STOP: dataset hash changed for {ds_path}')
        ds = pd.read_parquet(ds_path)
        cats[ev] = category_list(ds['landcover_2015'])
        counts = ds.groupby(['label', 'ratio_set']).size().reset_index(name='n')
        manifest['events'][ev] = {
            'dataset': {'path': ds_path.as_posix(), 'sha256': fx['dataset']['sha256'], 'n_rows': int(len(ds)),
                        'rows_sorted_by': 'point_id',
                        'counts_by_label_and_ratio_set': counts.to_dict('records'),
                        'n_pos': fx['dataset']['n_pos_final'], 'n_neg': fx['dataset']['n_neg'],
                        'dropped_d3_water_positives': fx['d3_water_mask'],
                        'dropped_nan': {'positives': fx['dataset']['dropped_nan_positives'],
                                        'negative_candidates': fx['dataset']['dropped_nan_negative_candidates']},
                        'columns': list(ds.columns)},
            'feature_list_ordered': fx['dataset']['feature_columns'],
            'categorical_features': ['landcover_2015'],
            's2_landcover_categories': cats[ev],
            'positives': setup['positives'] | {'per_district': setup['per_district']},
            'study_area': setup['study_area'],
            'negatives': {'sampling_run': f'results/lsa2_3/lsa2_3_negatives_{ev}_run.json',
                          'geojson_sha256': neg['output']['sha256'], 'n_target': neg['params']['n_target'],
                          'n_kept_oversampled': neg['n_accepted'], 'shortfall': neg['shortfall'],
                          'checks': neg['checks'], 'seed': neg['params']['seed']},
            'ee_assets': fx['ee_assets'], 'ee_scales_m': fx['scales_m'],
            'rivers': fx['rivers'],
            'roads': fx['roads_osm'],
            'osm_completeness_ohsome_length': setup['osm_completeness'],
            'line_bbox_wgs84': fx['line_bbox_wgs84'], 'line_buffer_m': fx['line_buffer_m'],
            'd4_edge_effect': fx['d4_edge_effect'],
            'block_size': {'primary_m': bs['primary_block_size_m'], 'estimator': 'D2',
                           'median_range_m': bs['d2']['median_range_m'], 'max_lag_m': bs['d2']['max_lag_m'],
                           'feature_ranges': {f: {'method': v['method'], 'range_m': v['range_m']}
                                              for f, v in bs['d2']['fits'].items()},
                           'prereg_estimator_m': bs['prereg_estimator']['block_size_m'],
                           'prereg_estimator_use': bs['prereg_estimator']['use'],
                           'variogram_grid_sha256': bs['grid']['sha256']},
            'n_eff_positives': bs['n_eff_positives'],
            'limitation_primary_n_eff_below_10': bs['limitation_n_eff_below_10'],
            'threshold_method': 'top 10% / top 20% of study-area pixels (pre-registration section 7); set at model time',
        }
    manifest['out_of_event_category_mapping'] = {
        f'train_{a}_test_{b}': {'categories': cats[a]['categories'],
                                'test_classes_mapped_to_other': sorted(set(map(int, cats[b]['shares'])) -
                                                                      set(cats[a]['categories']))}
        for a in EVENTS for b in EVENTS if a != b}
    path = OUT_DIR / 'lsa2_3_dataset_manifest.json'
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(manifest, f, indent=2, default=str)
        f.write('\n')
    print(json.dumps({ev: {'cats': m['s2_landcover_categories']['categories'],
                           'merged': m['s2_landcover_categories']['merged_into_other']}
                      for ev, m in manifest['events'].items()}, indent=1))
    print(json.dumps(manifest['out_of_event_category_mapping'], indent=1))
    print(path, sha256(path))


if __name__ == '__main__':
    main()
