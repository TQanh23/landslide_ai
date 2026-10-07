"""lsa2_8 addendum: wording on lift (A1), limits of the domain mask (A2), source of missing-data pixels (A3).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_8/run_lsa2_8_addendum_nodata.py

Written after the lsa2_8 results (f987487). No model is loaded or fitted, nothing is scored, no capture, lift or
AUC is computed, no Earth Engine call is made and no lsa2_8 result file is changed. A1 only reads committed
numbers and asserts the quoted text. A3 rebuilds the lsa2_8 map features from the cached rasters in data/lsa2_8/
with the lsa2_8 code (same grid, same FeatureSource.at, same mask lines) and counts missing values per layer.
"""
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


m8 = _load('m8', HERE / 'run_lsa2_8_yenbai_map.py')
l7, p2, ev, fx = m8.l7, m8.p2, m8.ev, m8.fx

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from shapely.geometry import shape  # noqa: E402

A8, A7 = Path('artifacts/results/lsa2_8'), Path('artifacts/results/lsa2_7')
OUT = m8.OUT
CSV_NAME, MD_NAME = 'lsa2_8_addendum_nodata_by_layer.csv', 'lsa2_8_report_addendum.md'
BASE_COMMIT = 'f987487'
N_NODATA, N_WATER = 192850, 112656
TERRAIN = ['elevation', 'slope', 'aspect', 'roughness']
# (file, first line, last line, text that must occur in those lines): the cited code is checked, not assumed
CITES = {
    'mask': ('experiments/lsa/v2/lsa2_8/run_lsa2_8_yenbai_map.py', 481, 485,
             ['f = src.at(xs[i:i + CHUNK], ys[i:i + CHUNK])', 'nan_px = f[feats].isna().any(axis=1).to_numpy()',
              'water = f[ev.CAT].to_numpy() == p2.WATER', 'nan_all[i:i + CHUNK] = water, nan_px & ~water']),
    'feats': ('experiments/lsa/v2/lsa2_8/run_lsa2_8_yenbai_map.py', 342, 343,
              ["feats, cats = data[E18]['features']", 'fx.FEATURES and len(feats) == 9']),
    'features_list': ('experiments/lsa/v2/lsa2_3/run_lsa2_3_feature_extraction.py', 57, 58,
                      ["FEATURES = ['elevation'", "'dist_to_river', 'dist_to_road']"]),
    'dist_cols': ('experiments/lsa/v2/lsa2_4/run_lsa2_4_part2.py', 188, 189,
                  ["df['dist_to_river'] = self.rivers.dist(", "df['dist_to_road'] = self.roads.dist("]),
    'dist_fn': ('experiments/lsa/v2/lsa2_4/run_lsa2_4_part2.py', 164, 170,
                ['out = np.empty(len(x))', 'self.tree.query_nearest(pts, return_distance=True, all_matches=False)',
                 'out[i + idx[0]] = d']),
}


def vn(x, nd):
    return f'{x:.{nd}f}'.replace('.', ',')


def vi_int(n):
    return f'{int(n):,}'.replace(',', '.')


def check_cites():
    for key, (path, a, b, needles) in CITES.items():
        block = '\n'.join(Path(path).read_text(encoding='utf-8').split('\n')[a - 1:b])
        for s in needles:
            assert s in block, f'cited code not found at {path}:{a}-{b}: {s}'


def a1_numbers():
    """Numbers quoted in A1, read from the committed files; STOP if a quoted value does not match."""
    c8 = pd.read_csv(A8 / 'lsa2_8_capture.csv')
    c7 = pd.read_csv(A7 / 'lsa2_7_mcc_capture.csv')
    m7 = pd.read_csv(A7 / 'lsa2_7_tt_metrics.csv')
    q = lambda df, **kw: df[np.logical_and.reduce([np.isclose(df[k], v) if isinstance(v, float) else df[k] == v
                                                   for k, v in kw.items()])].iloc[0]
    mcc8 = q(c8[c8['set'].str.startswith('Mu Cang Chai')], top_q=0.20)['lift']
    tt8 = q(c8[c8['set'].str.startswith('Tram Tau')], top_q=0.20)['lift']
    mcc7 = q(c7, buffer_km=13, model='ExtraTrees', top_q=0.20)['lift']
    r = q(m7, buffer_km=13, model='ExtraTrees')
    rows = [('lift toàn tỉnh, Mù Cang Chải top 20%', '2,94', mcc8, 2, 'lsa2_8_capture.csv'),
            ('lift toàn tỉnh, Trạm Tấu top 20%', '3,58', tt8, 2, 'lsa2_8_capture.csv'),
            ('lift vùng nghiên cứu lsa2_7, Mù Cang Chải top 20%', '1,54', mcc7, 2, 'lsa2_7_mcc_capture.csv'),
            ('Trạm Tấu ROC-AUC', '0,798', r['roc_auc'], 3, 'lsa2_7_tt_metrics.csv'),
            ('Trạm Tấu ROC-AUC, CI dưới', '0,765', r['roc_auc_ci95_lo'], 3, 'lsa2_7_tt_metrics.csv'),
            ('Trạm Tấu ROC-AUC, CI trên', '0,831', r['roc_auc_ci95_hi'], 3, 'lsa2_7_tt_metrics.csv')]
    tab = pd.DataFrame(rows, columns=['what', 'quoted', 'source_value', 'nd', 'source'])
    tab['ok'] = [vn(v, nd) == s for s, v, nd in zip(tab['quoted'], tab['source_value'], tab['nd'])]
    print(tab.to_string(index=False), flush=True)
    if not tab['ok'].all():
        raise SystemExit('STOP: a number quoted in A1 does not match its source')
    return tab


def a3_counts():
    cfg = json.loads((A8 / 'lsa2_8_experiment_config.json').read_text(encoding='utf-8'))
    for c in cfg['rasters']['terrain']['caches'] + [cfg['rasters']['landcover_cache'], cfg['lines']['rivers']]:
        if not Path(c['path']).exists():
            return None, f'cache missing: {c["path"]}'
        assert ev.sha256(c['path']) == c['sha256'], f'cache differs from the lsa2_8 run: {c["path"]}'
    yb, _ = l7.yenbai_polygon()
    yb_wgs = shape(json.loads(l7.YB_PATH.read_text(encoding='utf-8'))['features'][0]['geometry'])
    dist_gdf, _ = m8.districts(yb)  # stored GeoJSON, hash checked; no download
    # every cache exists, so p2.ee_window returns it and no Earth Engine request is built
    terr, _ = m8.tiled_window(None, None, None, None, None, yb_wgs.bounds, f'{m8.P}terrain')
    lc = p2.ee_window(None, None, None, None, None, None, Path(cfg['rasters']['landcover_cache']['path']))
    rivers, roads, line_meta = m8.lines(yb_wgs)  # cached rivers; roads from the OSM snapshots
    assert line_meta['rivers'].get('from_cache') and line_meta['n_road_ways'] == cfg['lines']['n_road_ways']
    src = p2.FeatureSource(terr, lc, p2.Lines(list(roads.geometry.values)), p2.Lines(rivers))
    grid = p2.map_grid(yb)
    ins = grid['inside']
    xs, ys = grid['XX'][ins], grid['YY'][ins]
    flat_idx = np.flatnonzero(ins.ravel())
    del grid['XX'], grid['YY']
    drast = rasterize([(g, i + 1) for i, g in enumerate(dist_gdf.geometry)], out_shape=(grid['H'], grid['W']),
                      transform=from_origin(grid['gx0'], grid['gy1'], p2.PIX, p2.PIX), fill=0, dtype='uint8')
    d_ins = drast.ravel()[flat_idx]
    feats = fx.FEATURES
    n, nd = len(xs), len(dist_gdf) + 1
    cols = ['any', 'terrain_any'] + feats
    cnt = {c: np.zeros(nd, np.int64) for c in cols + ['water', 'pixels', 'n_layers_ge2']}
    for i in range(0, n, m8.CHUNK):
        print(f'  chunk {i // m8.CHUNK + 1}/{(n + m8.CHUNK - 1) // m8.CHUNK}', flush=True)
        f = src.at(xs[i:i + m8.CHUNK], ys[i:i + m8.CHUNK])
        d = d_ins[i:i + m8.CHUNK]
        isna = f[feats].isna()
        water = f[ev.CAT].to_numpy() == p2.WATER
        nan_px = isna.any(axis=1).to_numpy()            # as run_lsa2_8_yenbai_map.py:482
        nodata = nan_px & ~water                        # as run_lsa2_8_yenbai_map.py:485
        add = lambda key, mask: cnt[key].__iadd__(np.bincount(d[mask], minlength=nd))
        add('pixels', np.ones(len(d), bool))
        add('water', water)
        add('any', nodata)
        add('terrain_any', isna[TERRAIN].any(axis=1).to_numpy() & ~water)
        add('n_layers_ge2', (isna.sum(axis=1).to_numpy() >= 2) & ~water)
        for c in feats:
            add(c, isna[c].to_numpy() & ~water)
    names = ['unassigned'] + dist_gdf['district'].tolist()
    order = list(range(1, nd)) + ([0] if cnt['pixels'][0] else [])
    tab = pd.DataFrame({'district': [names[k] for k in order], 'n_pixels': cnt['pixels'][order],
                        'n_masked_water_class80': cnt['water'][order], 'n_missing_any_layer': cnt['any'][order],
                        'n_missing_terrain_any': cnt['terrain_any'][order],
                        **{f'n_missing_{c}': cnt[c][order] for c in feats},
                        'n_missing_two_or_more_layers': cnt['n_layers_ge2'][order]})
    total = tab.drop(columns='district').sum().to_dict()
    tab = pd.concat([tab, pd.DataFrame([{'district': 'Yen Bai (province)', **total}])], ignore_index=True)
    tab['counting_rule'] = 'missing in the layer and not masked as water (LC100 class 80)'
    # must reproduce lsa2_8 exactly: province totals and every district
    ref = pd.read_csv(A8 / 'lsa2_8_district_summary.csv').set_index('district')
    assert int(total['n_missing_any_layer']) == N_NODATA == int(ref.loc['Yen Bai (province)', 'n_masked_nodata']), total
    assert int(total['n_masked_water_class80']) == N_WATER
    for _, r in tab.iterrows():
        assert int(r['n_missing_any_layer']) == int(ref.loc[r['district'], 'n_masked_nodata']), r['district']
        assert int(r['n_pixels']) == int(ref.loc[r['district'], 'n_pixels']), r['district']
    return tab, None


def addendum(a1, tab, why_not):
    L = ['# lsa2_8 report addendum', '',
         f'Addendum viết sau khi có kết quả; không thay đổi số nào trong report lsa2_8 (`{BASE_COMMIT}`).', '',
         'Không fit mô hình, không chấm điểm lại, không tính capture, lift hay AUC mới, không gọi Earth Engine. '
         'Nguyên mẫu nghiên cứu; không có tuyên bố vận hành. Nhãn: `HISTORICAL_EVENT`. '
         'Code: `experiments/lsa/v2/lsa2_8/run_lsa2_8_addendum_nodata.py`.', '',
         '## A1. Lift toàn tỉnh và lift trong vùng nghiên cứu', '',
         'Lift tính theo ngưỡng toàn tỉnh (Mù Cang Chải top 20%: 2,94; Trạm Tấu top 20%: 3,58) cao hơn lift trong vùng '
         'nghiên cứu ở lsa2_7 (Mù Cang Chải top 20%: 1,54) vì vùng tham chiếu toàn tỉnh gồm cả các thung lũng thấp phía '
         'đông có điểm số thấp. Các số này mô tả bản đồ, không đánh giá mô hình; hiệu năng chuyển giao là số của lsa2_7 '
         '(Trạm Tấu ROC-AUC 0,798 [0,765; 0,831]; Mù Cang Chải lift top 20% 1,54). Capture và lift toàn tỉnh của Trạm Tấu '
         'không được trích dẫn như hiệu năng mô hình.', '',
         'Đối chiếu (mọi số trong đoạn trên được đọc từ file nguồn và assert khớp ở đúng số chữ số đã viết):', '',
         '| Số trong đoạn | Giá trị nguồn | File nguồn |', '|---|---|---|']
    for _, r in a1.iterrows():
        L.append(f'| {r["what"]}: {r["quoted"]} | {r["source_value"]:.6f} | `{r["source"]}` |')
    L += ['', 'Các dòng nguồn: `lsa2_8_capture.csv` (`top_q` = 0,2, cột `lift`); `lsa2_7_mcc_capture.csv` và '
          '`lsa2_7_tt_metrics.csv` (`model` = ExtraTrees, `buffer_km` = 13).', '',
          '## A2. Giới hạn của mặt nạ ngoại suy', '',
          'Mặt nạ ngoài miền huấn luyện xét từng biến riêng lẻ (khoảng [min, max] của TRAIN). Một pixel có mọi biến nằm '
          'trong khoảng vẫn có thể mang tổ hợp giá trị không có trong TRAIN, nên vùng không đánh dấu không có nghĩa là chắc '
          'chắn tin cậy. Điểm số thấp ở các huyện phía đông phản ánh cả địa hình thoải hơn lẫn việc mô hình chưa học kiểu '
          'địa hình này.', '',
          '## A3. Nguồn của pixel thiếu dữ liệu', '']
    if tab is None:
        L += [f'Không xác định được từ cache ({why_not}). Không tải thêm dữ liệu.', '']
        return '\n'.join(L)
    c = lambda key: CITES[key]
    ref = lambda key: f'`{c(key)[0]}:{c(key)[1]}-{c(key)[2]}`'
    prov = tab[tab['district'] == 'Yen Bai (province)'].iloc[0]
    L += [f'**Quy tắc đếm:** thiếu ít nhất một lớp và không bị che là nước (LC100 lớp 80). Vì một pixel có thể thiếu ở '
          f'nhiều lớp, các cột theo từng lớp có thể cộng lại lớn hơn {vi_int(N_NODATA)}; cột "ít nhất một lớp" bằng đúng '
          f'{vi_int(N_NODATA)} (assert), và khớp `n_masked_nodata` của `lsa2_8_district_summary.csv` ở từng huyện (assert).', '',
          '**Mặt nạ xét những lớp nào (đọc từ code, không suy ra).** Mặt nạ thiếu dữ liệu của lsa2_8 được dựng tại '
          f'{ref("mask")}: `nan_px = f[feats].isna().any(axis=1)` rồi `nan_all = nan_px & ~water`. `feats` là cả 9 đặc trưng '
          f'({ref("feats")}; danh sách tại {ref("features_list")}), **gồm cả `dist_to_river` và `dist_to_road`**. Vì mặt nạ '
          'có xét hai lớp này nên chúng được đếm thật, không gán bằng 0: toàn bộ đặc trưng của mọi pixel trong tỉnh được '
          'dựng lại bằng chính `FeatureSource.at` mà lsa2_8 dùng, từ raster đã cache trong `data/lsa2_8/` (SHA256 khớp '
          '`lsa2_8_experiment_config.json`), sông đã cache và đường từ ảnh chụp OSM 2016-01-01. Hai lớp khoảng cách được '
          f'tính tại {ref("dist_cols")}, bằng `Lines.dist` ({ref("dist_fn")}), trả về khoảng cách tới đường gần nhất cho '
          'mọi điểm.', '',
          f'**Kết quả theo lớp (toàn tỉnh, {vi_int(prov["n_pixels"])} pixel trong ranh; {vi_int(prov["n_masked_water_class80"])} '
          'pixel bị che là nước không tính ở đây):**', '',
          '| Lớp | Số pixel thiếu | Tỷ lệ trong số pixel thiếu dữ liệu |', '|---|---|---|']
    for label, key in [('Ít nhất một lớp', 'n_missing_any_layer'),
                       ('Địa hình (ít nhất một trong elevation, slope, aspect, roughness)', 'n_missing_terrain_any')] + \
                      [(f'`{f}`', f'n_missing_{f}') for f in fx.FEATURES] + \
                      [('Thiếu ở từ hai lớp trở lên', 'n_missing_two_or_more_layers')]:
        L.append(f'| {label} | {vi_int(prov[key])} | {vn(100 * prov[key] / N_NODATA, 1)}% |')
    used = [f for f in fx.FEATURES if prov[f'n_missing_{f}'] > 0]
    L += ['', '**Theo huyện** (chỉ các lớp có ít nhất một pixel thiếu; số đầy đủ ở '
          f'`{CSV_NAME}`):', '',
          '| Huyện (GAUL 2015) | Ít nhất một lớp | ' + ' | '.join(f'`{f}`' for f in used) + ' |',
          '|---|---|' + '---|' * len(used)]
    for _, r in tab.iterrows():
        L.append(f'| {r["district"]} | {vi_int(r["n_missing_any_layer"])} | '
                 + ' | '.join(vi_int(r[f'n_missing_{f}']) for f in used) + ' |')
    zero = [f for f in fx.FEATURES if prov[f'n_missing_{f}'] == 0]
    L += ['', 'Các lớp không thiếu ở pixel nào ngoài vùng nước: ' + (', '.join(f'`{f}`' for f in zero) or 'không có') + '.',
          'Bảng này chỉ mô tả nguồn của mặt nạ; không số nào của report lsa2_8 thay đổi.', '']
    return '\n'.join(L)


def main():
    t0 = time.perf_counter()
    check_cites()
    a1 = a1_numbers()
    tab, why_not = a3_counts()
    if tab is not None:
        for d in (OUT, A8):
            ev.write_csv(d / CSV_NAME, tab)
        print(tab.drop(columns='counting_rule').T.to_string(), flush=True)
    text = addendum(a1, tab, why_not)
    for d in (OUT, A8, Path('reports')):
        ev.write_text(d / MD_NAME, text)
    print(f'wrote {A8 / MD_NAME} ({time.perf_counter() - t0:.0f} s)', flush=True)


if __name__ == '__main__':
    main()
