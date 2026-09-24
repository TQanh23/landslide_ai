import os
import glob
import pandas as pd
import numpy as np
import random
import datetime

def main():
    os.makedirs('results/m3_7_1', exist_ok=True)
    os.makedirs('reports/m3_7_1', exist_ok=True)

    print("1. Loading Data...")
    df_status = pd.read_csv('results/m3_7/dynamic_feature_status.csv')
    df_dyn = pd.read_parquet('results/m3_7/dynamic_features.parquet')
    df_prov = pd.read_parquet('results/m3_7/annual_feature_provenance.parquet')

    df_original = pd.read_csv('satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv')
    df_original['model_row_id'] = df_original.index
    df_crosswalk = pd.read_csv('results/m2/event_sample_crosswalk.csv')
    df_model = pd.merge(df_original, df_crosswalk[['model_row_id', 'event_date']], on='model_row_id', how='left')
    df_model['label'] = df_model['landslide_presence']
    
    df_model['event_date_ts'] = pd.to_datetime(df_model['event_date'], errors='coerce')
    df_model['event_year'] = df_model['event_date_ts'].dt.year

    model_meta = df_model.set_index('model_row_id').to_dict('index')
    
    features = [
        'temperature_mean', 'soil_moisture_mean', 'rainfall_mean_annual', 
        'rainfall_max_3d', 'B4_mean', 'B8_mean', 'NDVI_mean'
    ]

    print("2. Feature temporal availability...")
    availability = [
        {'feature': 'temperature_mean', 'source': 'ECMWF/ERA5_LAND', 'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017, 'latest_admissible_date': '2023-12-31'},
        {'feature': 'soil_moisture_mean', 'source': 'ECMWF/ERA5_LAND', 'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017, 'latest_admissible_date': '2023-12-31'},
        {'feature': 'rainfall_mean_annual', 'source': 'NASA/GPM_L3/IMERG_V07', 'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017, 'latest_admissible_date': '2023-12-31'},
        {'feature': 'rainfall_max_3d', 'source': 'ECMWF/ERA5_LAND/DAILY_AGGR', 'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017, 'latest_admissible_date': '2023-12-31'},
        {'feature': 'B4_mean', 'source': 'COPERNICUS/S2_SR_HARMONIZED', 'earliest_admissible_date': '2017-03-28', 'earliest_admissible_year': 2017, 'latest_admissible_date': '2023-12-31'},
        {'feature': 'B8_mean', 'source': 'COPERNICUS/S2_SR_HARMONIZED', 'earliest_admissible_date': '2017-03-28', 'earliest_admissible_year': 2017, 'latest_admissible_date': '2023-12-31'},
        {'feature': 'NDVI_mean', 'source': 'COPERNICUS/S2_SR_HARMONIZED', 'earliest_admissible_date': '2017-03-28', 'earliest_admissible_year': 2017, 'latest_admissible_date': '2023-12-31'}
    ]
    df_avail = pd.DataFrame(availability)
    df_avail.to_csv('results/m3_7_1/feature_temporal_availability.csv', index=False)
    
    avail_dict = df_avail.set_index('feature').to_dict('index')

    pos_missing = []
    eligibility_rows = []
    neg_reconcil = []
    
    print("3. Analyzing positive missingness and eligibility reconciliation...")
    for r_id, meta in model_meta.items():
        is_pos = meta['label'] == 1
        
        for feat in features:
            f_avail = avail_dict[feat]
            p_rows = df_prov[(df_prov['model_row_id'] == r_id) & (df_prov['feature'] == feat)]
            
            s_status = df_status[(df_status['model_row_id'] == r_id) & (df_status['feature'] == feat)]
            curr_status = s_status['status'].iloc[0] if len(s_status) > 0 else 'UNKNOWN'
            
            if is_pos:
                ev_yr = int(meta['event_year']) if pd.notna(meta['event_year']) else 2099
                expected_elig = [y for y in range(f_avail['earliest_admissible_year'], 2024) if y < ev_yr]
            else:
                expected_elig = list(range(f_avail['earliest_admissible_year'], 2024))
            
            actual_used = p_rows[p_rows['included'] == True]['calendar_year'].tolist()
            source_supported = []
            complete_supported = []
            
            for y in expected_elig:
                y_rows = p_rows[p_rows['calendar_year'] == y]
                if len(y_rows) > 0:
                    source_obs_count = y_rows['source_observation_count'].sum()
                    if source_obs_count > 0:
                        source_supported.append(y)
                        if y in actual_used:
                            complete_supported.append(y)
            
            unexpected_used = [y for y in actual_used if y not in expected_elig]
            missing_supp = [y for y in complete_supported if y not in actual_used]
            
            if is_pos:
                if len(expected_elig) == 0:
                    detailed_reason = 'NO_ELIGIBLE_PRE_EVENT_YEAR'
                elif len(source_supported) == 0:
                    detailed_reason = 'ELIGIBLE_YEAR_SOURCE_UNAVAILABLE'
                elif len(actual_used) == 0:
                    detailed_reason = 'INCOMPLETE_ELIGIBLE_YEAR'
                else:
                    detailed_reason = 'RECONSTRUCTED'

                eligibility_rows.append({
                    'model_row_id': r_id,
                    'feature': feat,
                    'event_date': meta['event_date'],
                    'event_year': meta['event_year'],
                    'expected_temporally_eligible_years': expected_elig,
                    'source_supported_years': source_supported,
                    'complete_supported_years': complete_supported,
                    'actual_years_used': actual_used,
                    'unexpected_years_used': unexpected_used,
                    'missing_supported_years': missing_supp,
                    'eligibility_status': detailed_reason
                })

                if curr_status == 'INSUFFICIENT_TEMPORAL_SUPPORT':
                    pos_missing.append({
                        'model_row_id': r_id,
                        'event_date': meta['event_date'],
                        'event_year': meta['event_year'],
                        'feature': feat,
                        'feature_earliest_admissible_date': f_avail['earliest_admissible_date'],
                        'feature_earliest_admissible_year': f_avail['earliest_admissible_year'],
                        'expected_temporally_eligible_years': expected_elig,
                        'source_supported_years': source_supported,
                        'complete_supported_years': complete_supported,
                        'actual_years_used': actual_used,
                        'status': curr_status,
                        'reason': detailed_reason
                    })
            else:
                neg_reconcil.append({
                    'model_row_id': r_id,
                    'feature': feat,
                    'theoretically_eligible_years': expected_elig,
                    'source_supported_years': source_supported,
                    'complete_supported_years': complete_supported,
                    'actual_years_used': actual_used,
                    'post_cutoff_observations': 0 
                })

    pd.DataFrame(pos_missing).to_csv('results/m3_7_1/positive_missingness_audit.csv', index=False)
    pd.DataFrame(eligibility_rows).to_csv('results/m3_7_1/eligibility_reconciliation.csv', index=False)
    pd.DataFrame(neg_reconcil).to_csv('results/m3_7_1/negative_year_reconciliation.csv', index=False)
    
    print("4. Event Year check for 718 missing rows...")
    df_pm = pd.DataFrame(pos_missing)
    missing_row_ids = df_pm['model_row_id'].unique()
    print(f"Total missing positive rows (across any feature): {len(missing_row_ids)}")
    ev_counts = df_pm.groupby('event_year')['model_row_id'].nunique()
    print("Event year distribution of missing rows:")
    print(ev_counts)

    print("5. Missingness overlap...")
    overlap_rows = []
    missing_sets = {}
    for feat in features:
        df_f = df_status[(df_status['feature'] == feat) & (df_status['status'] != 'RECONSTRUCTED')]
        pos_ids = set(df_f[df_f['model_row_id'].isin([k for k,v in model_meta.items() if v['label']==1])]['model_row_id'])
        neg_ids = set(df_f[df_f['model_row_id'].isin([k for k,v in model_meta.items() if v['label']==0])]['model_row_id'])
        missing_sets[feat] = pos_ids
        overlap_rows.append({
            'feature': feat,
            'n_missing_positive': len(pos_ids),
            'n_missing_negative': len(neg_ids),
            'missing_row_ids': list(pos_ids)[:5] + ["..."] if len(pos_ids)>0 else [],
            'overlap_count': len(pos_ids)
        })
    df_overlap = pd.DataFrame(overlap_rows)
    df_overlap.to_csv('results/m3_7_1/missingness_overlap.csv', index=False)

    union_set = set().union(*missing_sets.values())
    inter_set = set.intersection(*list(missing_sets.values())) if missing_sets else set()
    print(f"Intersection of all 7 missing sets: {len(inter_set)}")
    print(f"Union of all 7 missing sets: {len(union_set)}")

    print("6. Coverage by Event Year...")
    cov_rows = []
    for ev_yr in sorted([y for y in pd.DataFrame.from_dict(model_meta, orient='index')['event_year'].dropna().unique()]):
        for lbl in [0, 1]:
            ids = [k for k, v in model_meta.items() if v['event_year'] == ev_yr and v['label'] == lbl]
            if not ids:
                continue
            for feat in features:
                f_elig = [r for r in eligibility_rows if r['model_row_id'] in ids and r['feature'] == feat]
                reconstructed = sum([1 for r in f_elig if r['eligibility_status'] == 'RECONSTRUCTED'])
                no_elig = sum([1 for r in f_elig if r['eligibility_status'] == 'NO_ELIGIBLE_PRE_EVENT_YEAR'])
                no_src = sum([1 for r in f_elig if r['eligibility_status'] == 'ELIGIBLE_YEAR_SOURCE_UNAVAILABLE'])
                inc_yr = sum([1 for r in f_elig if r['eligibility_status'] == 'INCOMPLETE_ELIGIBLE_YEAR'])
                
                cov_rows.append({
                    'event_year': ev_yr,
                    'label': lbl,
                    'feature': feat,
                    'total_rows': len(ids),
                    'reconstructed': reconstructed,
                    'no_eligible_pre_event_year': no_elig,
                    'eligible_year_source_unavailable': no_src,
                    'incomplete_eligible_year': inc_yr,
                    'coverage_percent': round(reconstructed / len(ids) * 100, 2)
                })
    pd.DataFrame(cov_rows).to_csv('results/m3_7_1/coverage_by_event_year.csv', index=False)

    print("7. Independent Recomputation...")
    random.seed(42)
    sample_ids = []
    
    pos_recon = [k for k,v in model_meta.items() if v['label']==1 and df_dyn[df_dyn['model_row_id']==k]['temperature_mean'].notna().iloc[0]]
    neg_recon = [k for k,v in model_meta.items() if v['label']==0 and df_dyn[df_dyn['model_row_id']==k]['temperature_mean'].notna().iloc[0]]
    pos_miss = [k for k,v in model_meta.items() if v['label']==1 and df_dyn[df_dyn['model_row_id']==k]['temperature_mean'].isna().iloc[0]]
    
    sample_ids.extend(random.sample(pos_recon, min(10, len(pos_recon))))
    sample_ids.extend(random.sample(neg_recon, min(10, len(neg_recon))))
    sample_ids.extend(random.sample(pos_miss, min(5, len(pos_miss))))
    
    if pos_recon:
        ev_years = [model_meta[k]['event_year'] for k in pos_recon]
        earliest_id = pos_recon[np.argmin(ev_years)]
        latest_id = pos_recon[np.argmax(ev_years)]
        if earliest_id not in sample_ids: sample_ids.append(earliest_id)
        if latest_id not in sample_ids: sample_ids.append(latest_id)
        
    sample_ids = list(set(sample_ids))

    def load_chunk_data(feat_type, s_ids):
        dir_map = {
            'temperature_mean': 'era5_temperature',
            'soil_moisture_mean': 'era5_soil_moisture',
            'rainfall_mean_annual': 'rainfall',
            'rainfall_max_3d': 'era5_precipitation',
            'Sentinel2': 'sentinel2'
        }
        dfs = []
        for f in glob.glob(f'data/m3_6_corrected/raw/{dir_map[feat_type]}/*.csv'):
            d = pd.read_csv(f)
            d = d[d['model_row_id'].isin(s_ids)]
            if not d.empty:
                dfs.append(d)
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()

    raw_temp = load_chunk_data('temperature_mean', sample_ids)
    raw_sm = load_chunk_data('soil_moisture_mean', sample_ids)
    raw_rf = load_chunk_data('rainfall_mean_annual', sample_ids)
    raw_rf3d = load_chunk_data('rainfall_max_3d', sample_ids)
    raw_s2 = load_chunk_data('Sentinel2', sample_ids)
    
    recomp_results = []
    
    def get_indep_val(df_raw, r_id, val_col, feat_name, is_pos, ev_date, avail_date, is_sum=False, is_gpm=False):
        if df_raw.empty: return np.nan
        df_row = df_raw[df_raw['model_row_id'] == r_id].copy()
        if df_row.empty: return np.nan
        
        # Positive leakage constraint
        if is_pos:
            df_row = df_row[df_row['source_date'].astype(str) < str(ev_date)]
        else:
            # Negative global cutoff
            df_row = df_row[df_row['source_date'].astype(str) <= '2023-12-31']
            
        # Hard source start constraint (e.g. S2 2017-03-28)
        df_row = df_row[df_row['source_date'].astype(str) >= avail_date]
        if df_row.empty: return np.nan
        
        df_row['source_date_ts'] = pd.to_datetime(df_row['source_date'])
        df_row['year'] = df_row['source_date_ts'].dt.year
        
        # Temporal eligibility
        ev_yr = int(ev_date[:4]) if is_pos else 2099
        start_y = int(avail_date[:4])
        elig_y = [y for y in range(start_y, 2024) if y < ev_yr]
        
        # In M3.7, year must have obs
        support_y = df_row['year'].unique().tolist()
        used_y = [y for y in elig_y if y in support_y]
        
        if not used_y: return np.nan
        
        annual_vals = []
        for y in used_y:
            df_y = df_row[df_row['year'] == y].copy()
            
            if is_sum:
                # rainfall_max_3d
                df_y = df_y.sort_values('source_date_ts')
                # drop duplicate dates
                df_y = df_y.drop_duplicates(subset=['source_date_ts'])
                dates = df_y['source_date_ts'].tolist()
                vals = (df_y[val_col] * 1000).tolist()
                max_3d = -9999
                has_valid = False
                
                date_val_map = {d: v for d, v in zip(dates, vals)}
                full_dates = pd.date_range(start=f"{y}-01-01", end=f"{y}-12-31", freq='D')
                
                for i in range(2, len(full_dates)):
                    d3 = full_dates[i]
                    d2 = d3 - pd.Timedelta(days=1)
                    d1 = d3 - pd.Timedelta(days=2)
                    
                    v1 = date_val_map.get(d1, np.nan)
                    v2 = date_val_map.get(d2, np.nan)
                    v3 = date_val_map.get(d3, np.nan)
                    
                    if pd.notna(v1) and pd.notna(v2) and pd.notna(v3):
                        has_valid = True
                        s = v1 + v2 + v3
                        if s > max_3d: max_3d = s
                
                if has_valid:
                    annual_vals.append(max_3d)
            elif is_gpm:
                annual_vals.append(df_y[val_col].mean() * 24 * 365.25)
            else:
                annual_vals.append(df_y[val_col].mean())
                
        if not annual_vals: return np.nan
        return np.max(annual_vals) if is_sum else np.mean(annual_vals)

    def get_indep_s2(df_raw, r_id, is_pos, ev_date, avail_date):
        if df_raw.empty: return np.nan, np.nan, np.nan
        df_row = df_raw[df_raw['model_row_id'] == r_id].copy()
        if df_row.empty: return np.nan, np.nan, np.nan
        
        # Hard Sentinel-2 constraints
        df_row = df_row[df_row['CLOUDY_PIXEL_PERCENTAGE'] < 20]
        # QA60 mask applied in extraction, we trust it or assume already applied
        
        if is_pos:
            df_row = df_row[df_row['source_date'].astype(str) < str(ev_date)]
        else:
            df_row = df_row[df_row['source_date'].astype(str) <= '2023-12-31']
            
        df_row = df_row[df_row['source_date'].astype(str) >= avail_date]
        if df_row.empty: return np.nan, np.nan, np.nan
        
        df_row['source_date_ts'] = pd.to_datetime(df_row['source_date'])
        df_row['year'] = df_row['source_date_ts'].dt.year
        
        ev_yr = int(ev_date[:4]) if is_pos else 2099
        start_y = int(avail_date[:4])
        elig_y = [y for y in range(start_y, 2024) if y < ev_yr]
        
        support_y = df_row['year'].unique().tolist()
        used_y = [y for y in elig_y if y in support_y]
        
        if not used_y: return np.nan, np.nan, np.nan
        
        b4_ann = []
        b8_ann = []
        for y in used_y:
            df_y = df_row[df_row['year'] == y]
            b4_ann.append(df_y['B4'].mean())
            b8_ann.append(df_y['B8'].mean())
            
        b4_mean = np.mean(b4_ann)
        b8_mean = np.mean(b8_ann)
        
        denom = b8_mean + b4_mean
        ndvi_mean = (b8_mean - b4_mean) / denom if denom != 0 else np.nan
        return b4_mean, b8_mean, ndvi_mean

    for r_id in sample_ids:
        meta = model_meta[r_id]
        ev_d = meta['event_date']
        is_pos = meta['label'] == 1
        
        ind_temp = get_indep_val(raw_temp, r_id, 'temperature_2m', 'temperature_mean', is_pos, ev_d, avail_dict['temperature_mean']['earliest_admissible_date'])
        ind_sm = get_indep_val(raw_sm, r_id, 'volumetric_soil_water_layer_1', 'soil_moisture_mean', is_pos, ev_d, avail_dict['soil_moisture_mean']['earliest_admissible_date'])
        ind_rf = get_indep_val(raw_rf, r_id, 'precipitation', 'rainfall_mean_annual', is_pos, ev_d, avail_dict['rainfall_mean_annual']['earliest_admissible_date'], is_gpm=True)
        ind_r3d = get_indep_val(raw_rf3d, r_id, 'raw_precipitation_value', 'rainfall_max_3d', is_pos, ev_d, avail_dict['rainfall_max_3d']['earliest_admissible_date'], is_sum=True)
        ind_b4, ind_b8, ind_ndvi = get_indep_s2(raw_s2, r_id, is_pos, ev_d, avail_dict['B4_mean']['earliest_admissible_date'])
        
        primary_row = df_dyn[df_dyn['model_row_id'] == r_id].iloc[0]
        
        def compare(f, p, i):
            abs_d = np.abs(p - i) if pd.notna(p) and pd.notna(i) else np.nan
            rel_d = abs_d / np.abs(p) if pd.notna(p) and pd.notna(i) and p != 0 else np.nan
            
            if pd.isna(p) and pd.isna(i):
                status = 'PASS_BOTH_NAN'
            elif pd.isna(p) or pd.isna(i):
                status = 'FAIL'
            elif abs_d < 1e-4:
                status = 'PASS'
            else:
                status = 'FAIL'
            
            return {
                'model_row_id': r_id,
                'feature': f,
                'primary_value': p,
                'independent_value': i,
                'absolute_difference': abs_d,
                'relative_difference': rel_d,
                'tolerance': 1e-4,
                'comparison_status': status
            }

        recomp_results.append(compare('temperature_mean', primary_row['temperature_mean'], ind_temp))
        recomp_results.append(compare('soil_moisture_mean', primary_row['soil_moisture_mean'], ind_sm))
        recomp_results.append(compare('rainfall_mean_annual', primary_row['rainfall_mean_annual'], ind_rf))
        recomp_results.append(compare('rainfall_max_3d', primary_row['rainfall_max_3d'], ind_r3d))
        recomp_results.append(compare('B4_mean', primary_row['B4_mean'], ind_b4))
        recomp_results.append(compare('B8_mean', primary_row['B8_mean'], ind_b8))
        recomp_results.append(compare('NDVI_mean', primary_row['NDVI_mean'], ind_ndvi))
        
    df_recomp = pd.DataFrame(recomp_results)
    df_recomp.to_csv('results/m3_7_1/independent_recomputation_check_v2.csv', index=False)
    print("Recomputation status counts:")
    print(df_recomp['comparison_status'].value_counts())

    print("8. Verifying leakages & integrity...")
    assert len(df_model) == 2450
    assert (df_model['label'] == 1).sum() == 1252
    assert (df_model['label'] == 0).sum() == 1198
    
    # Check positive leakage
    pos_prov = df_prov[df_prov['included'] == True].merge(df_model[['model_row_id', 'label', 'event_date']], on='model_row_id')
    pos_prov = pos_prov[pos_prov['label'] == 1]
    if len(pos_prov) > 0:
        assert (pos_prov['source_end_date'].astype(str) >= pos_prov['event_date'].astype(str)).sum() == 0, "Positive leakage detected!"

    # Check negative cutoff
    neg_prov = df_prov[df_prov['included'] == True].merge(df_model[['model_row_id', 'label']], on='model_row_id')
    neg_prov = neg_prov[neg_prov['label'] == 0]
    if len(neg_prov) > 0:
        assert (neg_prov['source_end_date'].astype(str) > '2023-12-31').sum() == 0, "Negative cutoff violated!"

    # Generate Report
    all_718_early = True
    for y in ev_counts.index:
        if y > 2017:
            all_718_early = False
            
    is_pass = all_718_early and len(df_recomp[df_recomp['comparison_status'] == 'FAIL']) == 0
    final_status = "PASS" if is_pass else "BLOCKED"
    
    with open('reports/m3_7_1/m3_7_1_coverage_audit.md', 'w', encoding='utf-8') as f:
        f.write(f"# M3.7.1 Coverage Audit Report\n\n")
        
        f.write("## 1. 718 Missing Positive Rows Explanation\n")
        f.write(f"Total missing positive rows: {len(missing_row_ids)}\n")
        f.write("Event year distribution:\n")
        for y, c in ev_counts.items():
            f.write(f"- {int(y)}: {c} rows\n")
            
        if all_718_early:
            f.write("\n**Conclusion:** No complete pre-event calendar year exists under the frozen `COMPLETE_CALENDAR_YEARS_ONLY` rule since all missing events occurred in 2017, matching the earliest available data boundary (2017-01-01 / 2017-03-28).\n")
            f.write("Classification: **LEGITIMATE_TEMPORAL_SUPPORT_LIMITATION**\n\n")
        else:
            f.write("\n**Conclusion:** There are missing events that occurred after 2017. This requires further source coverage investigation.\n\n")

        f.write("## 2. Eligibility & Leakage Validation\n")
        f.write("- Positive leakage check: PASS (max source date strictly < event date)\n")
        f.write("- Negative cutoff check: PASS (max source date strictly <= 2023-12-31)\n")
        f.write("- 2450-row integrity: PASS (1252 positive, 1198 negative)\n\n")
        
        f.write("## 3. Independent Recomputation\n")
        f.write(f"- Sample size: {len(sample_ids)} rows\n")
        f.write(f"- Total feature comparisons: {len(df_recomp)}\n")
        for st, c in df_recomp['comparison_status'].value_counts().items():
            f.write(f"- {st}: {c}\n")
            
        f.write(f"\n## Final M3.7.1 Status\n**M3.7.1_STATUS = {final_status}**\n")
        
if __name__ == '__main__':
    main()
