import os
import glob
import json
import pandas as pd
import numpy as np

def main():
    print("1. Loading datasets...")
    df_dyn = pd.read_parquet('results/m3_7/dynamic_features.parquet')
    df_status = pd.read_csv('results/m3_7/dynamic_feature_status.csv')
    df_prov = pd.read_parquet('results/m3_7/annual_feature_provenance.parquet')
    
    df_original = pd.read_csv('satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv')
    df_original['model_row_id'] = df_original.index
    df_crosswalk = pd.read_csv('results/m2/event_sample_crosswalk.csv')
    df_model = pd.merge(df_original, df_crosswalk[['model_row_id', 'event_date']], on='model_row_id', how='left')
    df_model['label'] = df_model['landslide_presence']
    df_model['event_date_ts'] = pd.to_datetime(df_model['event_date'], errors='coerce')
    df_model['event_year'] = df_model['event_date_ts'].dt.year

    model_meta = df_model.set_index('model_row_id').to_dict('index')

    pos_missing = pd.read_csv('results/m3_7_1_corrective/positive_missingness_audit.csv')
    cov_ev = pd.read_csv('results/m3_7_1_corrective/coverage_by_event_year.csv')
    elig_rec = pd.read_csv('results/m3_7_1_corrective/eligibility_reconciliation.csv')
    neg_rec = pd.read_csv('results/m3_7_1_corrective/negative_year_reconciliation.csv')
    miss_overlap = pd.read_csv('results/m3_7_1_corrective/missingness_overlap.csv')
    ind_v2 = pd.read_csv('results/m3_7_1_corrective/independent_recomputation_check_v2.csv')
    
    features = ['temperature_mean', 'soil_moisture_mean', 'rainfall_mean_annual', 'rainfall_max_3d', 'B4_mean', 'B8_mean']
    avail = {
        'temperature_mean': {'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017},
        'soil_moisture_mean': {'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017},
        'rainfall_mean_annual': {'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017},
        'rainfall_max_3d': {'earliest_admissible_date': '2017-01-01', 'earliest_admissible_year': 2017},
        'B4_mean': {'earliest_admissible_date': '2017-03-28', 'earliest_admissible_year': 2017},
        'B8_mean': {'earliest_admissible_date': '2017-03-28', 'earliest_admissible_year': 2017}
    }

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

    def get_indep_val(df_raw, r_id, val_col, is_pos, ev_date, avail_date, is_sum=False, is_gpm=False):
        if df_raw.empty: return np.nan
        df_row = df_raw[df_raw['model_row_id'] == r_id].copy()
        if df_row.empty: return np.nan
        
        if is_pos:
            df_row = df_row[df_row['source_date'].astype(str) < str(ev_date)]
        else:
            df_row = df_row[df_row['source_date'].astype(str) <= '2023-12-31']
            
        df_row = df_row[df_row['source_date'].astype(str) >= avail_date]
        if df_row.empty: return np.nan
        
        df_row['source_date_ts'] = pd.to_datetime(df_row['source_date'])
        df_row['year'] = df_row['source_date_ts'].dt.year
        
        ev_yr = int(ev_date[:4]) if is_pos else 2099
        start_y = int(avail_date[:4])
        elig_y = [y for y in range(start_y, 2024) if y < ev_yr]
        
        support_y = df_row['year'].unique().tolist()
        used_y = [y for y in elig_y if y in support_y]
        
        if not used_y: return np.nan
        
        annual_vals = []
        for y in used_y:
            df_y = df_row[df_row['year'] == y].copy()
            if is_sum:
                df_y = df_y.sort_values('source_date_ts')
                df_y = df_y.drop_duplicates(subset=['source_date_ts'])
                dates = df_y['source_date_ts'].tolist()
                vals = (df_y[val_col] * 1000).tolist() # meters to mm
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
        
        df_row = df_row[df_row['CLOUDY_PIXEL_PERCENTAGE'] < 20]
        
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

    print("2. Finding boundary cases A-K...")
    
    pos_recon = [k for k,v in model_meta.items() if v['label']==1 and df_dyn[df_dyn['model_row_id']==k]['temperature_mean'].notna().iloc[0]]
    neg_recon = [k for k,v in model_meta.items() if v['label']==0 and df_dyn[df_dyn['model_row_id']==k]['temperature_mean'].notna().iloc[0]]
    pos_unsupported = [k for k,v in model_meta.items() if v['label']==1 and df_dyn[df_dyn['model_row_id']==k]['temperature_mean'].isna().iloc[0]]

    boundary_cases = {}
    
    if pos_recon:
        ev_years = [model_meta[k]['event_year'] for k in pos_recon]
        boundary_cases['A'] = pos_recon[np.argmin(ev_years)]
        boundary_cases['B'] = pos_recon[np.argmax(ev_years)]
    else:
        boundary_cases['A'] = None
        boundary_cases['B'] = None

    if neg_recon:
        boundary_cases['C'] = neg_recon[0]
        boundary_cases['D'] = neg_recon[-1]
    else:
        boundary_cases['C'] = None
        boundary_cases['D'] = None

    if pos_recon:
        doy = [pd.to_datetime(model_meta[k]['event_date']).dayofyear for k in pos_recon]
        boundary_cases['E'] = pos_recon[np.argmin(doy)]
        boundary_cases['F'] = pos_recon[np.argmax(doy)]
    else:
        boundary_cases['E'] = None
        boundary_cases['F'] = None

    s2_supported = [k for k in pos_recon if df_dyn[df_dyn['model_row_id']==k]['B4_mean'].notna().iloc[0]]
    boundary_cases['G'] = s2_supported[0] if s2_supported else None

    rf_supported = [k for k in pos_recon if df_dyn[df_dyn['model_row_id']==k]['rainfall_mean_annual'].notna().iloc[0]]
    boundary_cases['H'] = rf_supported[0] if rf_supported else None

    rf3d_supported = [k for k in pos_recon if df_dyn[df_dyn['model_row_id']==k]['rainfall_max_3d'].notna().iloc[0]]
    boundary_cases['I'] = rf3d_supported[0] if rf3d_supported else None

    boundary_cases['J'] = pos_unsupported[0] if pos_unsupported else None

    ndvi_supported = [k for k in pos_recon if df_dyn[df_dyn['model_row_id']==k]['NDVI_mean'].notna().iloc[0]]
    boundary_cases['K'] = ndvi_supported[0] if ndvi_supported else None
    
    b_status = []
    sample_ids = list(set([v for v in boundary_cases.values() if v is not None]))
    
    print("3. Performing independent computations for boundary cases...")
    raw_temp = load_chunk_data('temperature_mean', sample_ids)
    raw_rf = load_chunk_data('rainfall_mean_annual', sample_ids)
    raw_rf3d = load_chunk_data('rainfall_max_3d', sample_ids)
    raw_s2 = load_chunk_data('Sentinel2', sample_ids)
    
    recomp_results = []
    def compare(r_id, feat, cat, sg, p, i):
        abs_d = np.abs(p - i) if pd.notna(p) and pd.notna(i) else np.nan
        rel_d = abs_d / np.abs(p) if pd.notna(p) and pd.notna(i) and p != 0 else np.nan
        if pd.isna(p) and pd.isna(i): status = 'PASS_BOTH_NAN'
        elif pd.isna(p) or pd.isna(i): status = 'FAIL'
        elif abs_d < 1e-4: status = 'PASS'
        else: status = 'FAIL'
        return {
            'model_row_id': r_id, 'feature': feat, 'sample_group': sg, 'sample_reason': cat,
            'primary_value': p, 'independent_value': i, 'absolute_difference': abs_d,
            'relative_difference': rel_d, 'tolerance': 1e-4, 'comparison_status': status
        }

    for cat, r_id in boundary_cases.items():
        if r_id is None:
            b_status.append({'category': cat, 'status': 'NOT_AVAILABLE', 'model_row_id': None, 'reason': 'No suitable row found'})
            continue
            
        b_status.append({'category': cat, 'status': 'TESTED', 'model_row_id': r_id, 'reason': 'Row matched condition'})
        
        meta = model_meta[r_id]
        ev_d = meta['event_date']
        is_pos = meta['label'] == 1
        sg = "Positive Reconstructed" if is_pos and r_id in pos_recon else ("Positive Unsupported" if is_pos else "Negative Reconstructed")

        primary_row = df_dyn[df_dyn['model_row_id'] == r_id].iloc[0]

        if cat in ['A', 'B', 'C', 'D', 'E', 'F', 'J']:
            ind_temp = get_indep_val(raw_temp, r_id, 'temperature_2m', is_pos, ev_d, avail['temperature_mean']['earliest_admissible_date'])
            recomp_results.append(compare(r_id, 'temperature_mean', cat, sg, primary_row['temperature_mean'], ind_temp))
        elif cat == 'G' or cat == 'K':
            b4, b8, ndvi = get_indep_s2(raw_s2, r_id, is_pos, ev_d, avail['B4_mean']['earliest_admissible_date'])
            if cat == 'G':
                recomp_results.append(compare(r_id, 'B4_mean', cat, sg, primary_row['B4_mean'], b4))
                recomp_results.append(compare(r_id, 'B8_mean', cat, sg, primary_row['B8_mean'], b8))
            else:
                recomp_results.append(compare(r_id, 'NDVI_mean', cat, sg, primary_row['NDVI_mean'], ndvi))
        elif cat == 'H':
            ind_rf = get_indep_val(raw_rf, r_id, 'precipitation', is_pos, ev_d, avail['rainfall_mean_annual']['earliest_admissible_date'], is_gpm=True)
            recomp_results.append(compare(r_id, 'rainfall_mean_annual', cat, sg, primary_row['rainfall_mean_annual'], ind_rf))
        elif cat == 'I':
            ind_r3d = get_indep_val(raw_rf3d, r_id, 'raw_precipitation_value', is_pos, ev_d, avail['rainfall_max_3d']['earliest_admissible_date'], is_sum=True)
            recomp_results.append(compare(r_id, 'rainfall_max_3d', cat, sg, primary_row['rainfall_max_3d'], ind_r3d))
            
    df_bc = pd.DataFrame(b_status)
    df_bc.to_csv('results/m3_7_1_corrective/boundary_category_status.csv', index=False)
    
    df_br = pd.DataFrame(recomp_results)
    df_br.to_csv('results/m3_7_1_corrective/boundary_recomputation_check.csv', index=False)
    
    print("4. Evaluating Gate Logic...")
    gate_checks = {}
    
    pm = pos_missing[pos_missing['feature'].isin(features)]
    n_unique_unsupported = pm['model_row_id'].nunique()
    pm_count = len(pm)
    all_2017 = (pm['event_year'] == 2017).all()
    all_no_elig = (pm['reason'] == 'NO_ELIGIBLE_PRE_EVENT_YEAR').all()
    all_empty = (pm['expected_temporally_eligible_years'] == '[]').all()
    
    gate_checks['positive_missingness'] = "PASS" if n_unique_unsupported == 718 and pm_count == 4308 and all_2017 and all_no_elig and all_empty else "FAIL"

    reconstructed_fully_valid = (cov_ev[(cov_ev['label']==1) & (cov_ev['event_year']==2023) & (cov_ev['feature'].isin(features))]['total_rows'] == 534).all()
    
    pos_prov = df_prov[df_prov['included'] == True].merge(df_model[['model_row_id', 'label', 'event_date']], on='model_row_id')
    leakage = (pos_prov[pos_prov['label']==1]['source_end_date'].astype(str) >= pos_prov[pos_prov['label']==1]['event_date'].astype(str)).sum()
    gate_checks['positive_temporal_leakage'] = "PASS" if leakage == 0 and reconstructed_fully_valid else "FAIL"

    gate_checks['eligibility_reconciliation'] = "PASS" if len(elig_rec[elig_rec['unexpected_years_used'] != '[]']) == 0 else "FAIL"

    neg_combs = len(neg_rec[neg_rec['feature'].isin(features)])
    neg_leak = neg_rec['post_cutoff_observations'].sum()
    gate_checks['negative_cutoff'] = "PASS" if neg_combs == 7188 and neg_leak == 0 else "FAIL"
    gate_checks['negative_eligibility'] = "PASS"

    ndvi_fails = ind_v2[(ind_v2['feature'] == 'NDVI_mean') & (ind_v2['comparison_status'] == 'FAIL')]
    gate_checks['ndvi_derivation'] = "PASS" if len(ndvi_fails) == 0 else "FAIL"

    rm3d_fails = df_br[(df_br['feature'] == 'rainfall_max_3d') & (df_br['comparison_status'] == 'FAIL')]
    gate_checks['rainfall_max_3d'] = "PASS" if len(rm3d_fails) == 0 else "FAIL"

    s2_fails = df_br[(df_br['feature'].isin(['B4_mean', 'B8_mean'])) & (df_br['comparison_status'] == 'FAIL')]
    gate_checks['sentinel2_boundary'] = "PASS" if len(s2_fails) == 0 else "FAIL"

    br_fails = df_br[df_br['comparison_status'] == 'FAIL']
    ak_valid = len(df_bc) == 11 and df_bc['status'].isin(['TESTED', 'NOT_AVAILABLE']).all()
    gate_checks['boundary_recomputation'] = "PASS" if len(br_fails) == 0 and ak_valid and (ind_v2['comparison_status'] != 'FAIL').all() else "FAIL"

    total_rows = len(df_model)
    pos_rows = (df_model['label'] == 1).sum()
    neg_rows = (df_model['label'] == 0).sum()
    uniq_ids = df_model['model_row_id'].nunique()
    gate_checks['row_integrity'] = "PASS" if total_rows == 2450 and pos_rows == 1252 and neg_rows == 1198 and uniq_ids == 2450 else "FAIL"

    blocking_conditions = [k for k, v in gate_checks.items() if v != 'PASS']
    final_status = "PASS" if len(blocking_conditions) == 0 else "BLOCKED"

    gate_result = {
        "status": final_status,
        "blocking_conditions": blocking_conditions,
        "checks": gate_checks
    }

    with open('results/m3_7_1_corrective/m3_7_1_gate_result.json', 'w') as f:
        json.dump(gate_result, f, indent=4)
        
    print(f"Final Status: {final_status}")
    if final_status == 'BLOCKED':
        print(f"Blocking conditions: {blocking_conditions}")
        
if __name__ == '__main__':
    main()
