"""lsa2_3: feature extraction for one event (pre-registration section 3; specifications S1-S6).

Run from the repo root (after run_lsa2_3_event_setup.py and run_lsa2_3_negative_sampling.py):

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_3/run_lsa2_3_feature_extraction.py --event 2018-06-23

Features: elevation, slope, aspect, roughness (USGS/SRTMGL1_003); clay, gamma (OpenLandMap b60);
landcover_2015 (COPERNICUS LC100 2015, raw class code; one-hot happens at model time);
dist_to_river (WWF/HydroSHEDS/v1/FreeFlowingRivers); dist_to_road (OSM at 2016-01-01; Geofabrik dated snapshot, deviation D1).
Distances in EPSG:32648. No labels are used by any feature computation.
Outputs: results/lsa2_3/lsa2_3_dataset_<event>.parquet (rows sorted by point_id) unless the S1
STOP condition triggers, in which case only the raw table and the report are written.
"""
import argparse
import hashlib
import importlib.metadata
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import osmium
import pyproj
import requests
import shapely
from shapely.geometry import box, shape
from shapely.ops import transform as shp_transform

sys.path.insert(0, str(Path.cwd()))
from src.lsa.evaluation.spatial_cv import UTM_CRS  # noqa: E402

EE_PROJECT = 'annular-text-470908-b6'
SRTM = 'USGS/SRTMGL1_003'
CLAY = 'OpenLandMap/SOL/SOL_CLAY-WFRACTION_USDA-3A1A1A_M/v02'
BULKDENS = 'OpenLandMap/SOL/SOL_BULKDENS-FINEEARTH_USDA-4A1H_M/v02'
LC = 'COPERNICUS/Landcover/100m/Proba-V-C3/Global/2015'
RIVERS = 'WWF/HydroSHEDS/v1/FreeFlowingRivers'
OHSOME_LENGTH_URL = 'https://api.ohsome.org/v1/elements/length'
OSM_PBF_URL = 'https://download.geofabrik.de/asia/vietnam-160101.osm.pbf'
OSM_PBF = Path('data/lsa2_3/vietnam-160101.osm.pbf')
OSM_PBF_SHA256 = 'e1fcee6b353ec0ce13e7c4da155e0d1290a89318e5937c6a63a5324aa38dcc42'
# D5: cross-border roads from the China snapshot of the same date
OSM_SOURCES = [
    (OSM_PBF_URL, OSM_PBF, OSM_PBF_SHA256),
    ('https://download.geofabrik.de/asia/china-160101.osm.pbf', Path('data/lsa2_3/china-160101.osm.pbf'),
     'b337542d246e7a3f4608d234f4cc7768c23b0be0af4ec44038097d02e2f6a5d2'),
]
OHSOME_FILTER = 'type:way and highway=*'
OSM_SNAPSHOT = '2016-01-01'
TERRAIN_SCALE_M, LC_SCALE_M = 30, 100
EE_BATCH = 500
FEATURES = ['elevation', 'slope', 'aspect', 'roughness', 'clay', 'gamma', 'landcover_2015',
            'dist_to_river', 'dist_to_road']
S1_MAX_RATE_DIFF_PP, S1_MAX_CLASS_NAN_PCT = 2.0, 5.0
WATER_CLASS = 80          # D3: permanent-water mask applied to positives too
LINE_BUFFER_M = 50000     # D4: lines retrieved within the study-area bbox + 50 km
RIVER_TILE_DEG = 0.5      # tiles keep each getInfo under the 5000-feature limit
GAUL0 = 'FAO/GAUL/2015/level0'
OUT_DIR = Path('results/lsa2_3')
DATA_DIR = Path('data/lsa2_3')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, indent=2, default=str)
        f.write('\n')


def study_area_path(event):
    setup = json.loads((OUT_DIR / f'lsa2_3_event_setup_{event}.json').read_text(encoding='utf-8'))
    p = Path(setup['study_area']['path'])
    if sha256(p) != setup['study_area']['sha256']:
        sys.exit(f'STOP: study area hash mismatch for {p}')
    return p


def terrain_image():
    dem = ee.Image(SRTM).select('elevation')
    terr = ee.Terrain.products(dem)
    rough = dem.focal_max(1).subtract(dem.focal_min(1)).rename('roughness')
    clay = ee.Image(CLAY).select('b60').rename('clay')
    gamma = ee.Image(BULKDENS).select('b60').multiply(10).multiply(9.81).divide(1000).rename('gamma')
    return dem.addBands(terr.select(['slope', 'aspect'])).addBands(rough).addBands(clay).addBands(gamma)


def ee_sample(lon, lat, log, label=''):
    """Point values for the EE features; batches of EE_BATCH, one retry, every batch logged."""
    img_t = terrain_image()
    img_lc = ee.Image(LC).select('discrete_classification').rename('landcover_2015')
    out = pd.DataFrame(index=range(len(lon)), columns=['elevation', 'slope', 'aspect', 'roughness', 'clay',
                                                       'gamma', 'landcover_2015'], dtype=float)
    for start in range(0, len(lon), EE_BATCH):
        idx = range(start, min(start + EE_BATCH, len(lon)))
        fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([float(lon[i]), float(lat[i])]), {'i': i})
                                   for i in idx])
        rec = {'set': label, 'batch_start': start, 'requested': len(idx), 'returned': 0, 'failed': len(idx),
               'attempts': 0, 'reason': ''}
        for attempt in (1, 2):
            rec['attempts'] = attempt
            try:
                t = img_t.reduceRegions(collection=fc, reducer=ee.Reducer.first(), scale=TERRAIN_SCALE_M).getInfo()
                c = img_lc.reduceRegions(collection=fc, reducer=ee.Reducer.first(), scale=LC_SCALE_M).getInfo()
                for f in t['features']:
                    p = f['properties']
                    for k in ('elevation', 'slope', 'aspect', 'roughness', 'clay', 'gamma'):
                        out.at[p['i'], k] = p.get(k)
                for f in c['features']:
                    out.at[f['properties']['i'], 'landcover_2015'] = f['properties'].get('first')
                rec.update(returned=len(t['features']), failed=len(idx) - len(t['features']), reason='')
                break
            except Exception as exc:
                rec['reason'] = f'{type(exc).__name__}: {exc}'[:200]
        log.append(rec)
    return out.astype(float)


def bbox_of(area_wgs):
    return tuple(float(v) for v in area_wgs.bounds)  # minlon, minlat, maxlon, maxlat


def buffered_bbox(area_wgs, buffer_m=LINE_BUFFER_M):
    """D4: study-area bbox expanded by buffer_m in EPSG:32648, returned as a WGS84 bbox."""
    minx, miny, maxx, maxy = gpd.GeoSeries([area_wgs], crs=4326).to_crs(UTM_CRS).total_bounds
    rect = box(minx - buffer_m, miny - buffer_m, maxx + buffer_m, maxy + buffer_m).segmentize(1000)
    return tuple(float(v) for v in gpd.GeoSeries([rect], crs=UTM_CRS).to_crs(4326).total_bounds)


def fetch_rivers(bbox, event):
    """FreeFlowingRivers reaches intersecting bbox, fetched in tiles and de-duplicated by REACH_ID."""
    feats, n_tiles = {}, 0
    for x0 in np.arange(bbox[0], bbox[2], RIVER_TILE_DEG):
        for y0 in np.arange(bbox[1], bbox[3], RIVER_TILE_DEG):
            rect = [float(x0), float(y0), float(min(x0 + RIVER_TILE_DEG, bbox[2])),
                    float(min(y0 + RIVER_TILE_DEG, bbox[3]))]
            fc = ee.FeatureCollection(RIVERS).filterBounds(ee.Geometry.Rectangle(rect, 'EPSG:4326', False))
            n = fc.size().getInfo()
            if n >= 5000:
                sys.exit(f'STOP: {n} river reaches in one tile exceed the getInfo limit')
            for ft in fc.select(['REACH_ID', 'UPLAND_SKM', 'DIS_AV_CMS']).getInfo()['features']:
                feats[ft['properties']['REACH_ID']] = ft
            n_tiles += 1
    gj = {'type': 'FeatureCollection', 'features': [feats[k] for k in sorted(feats)]}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / f'lsa2_3_rivers_{event}.geojson'
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(gj, f, sort_keys=True, separators=(',', ':'))
    return [shape(ft['geometry']) for ft in gj['features']], {
        'asset': RIVERS, 'n_reaches': len(feats), 'n_tiles': n_tiles, 'bbox_wgs84': bbox,
        'path': path.as_posix(), 'sha256': sha256(path)}


def vietnam_border(bbox):
    """Land border of Viet Nam (GAUL 2015 level 0) inside bbox, and the part of it NOT adjacent to a
    country whose roads are loaded (China, D5). Roads beyond the uncovered part are absent."""
    rect = box(*bbox)
    ee_rect = ee.Geometry.Rectangle(list(bbox), 'EPSG:4326', False)
    g0 = ee.FeatureCollection(GAUL0)
    vn = shape(g0.filter(ee.Filter.eq('ADM0_NAME', 'Viet Nam')).geometry().intersection(ee_rect, 10).getInfo())
    cn = shape(g0.filter(ee.Filter.eq('ADM0_NAME', 'China')).geometry().intersection(ee_rect, 10).getInfo())
    border = vn.boundary.difference(rect.exterior.buffer(1e-6))
    return border, border.difference(cn.buffer(0.005))


class _HighwayWays(osmium.SimpleHandler):
    """Ways with a highway tag whose geometry intersects bbox (D5a: pyosmium parser)."""

    def __init__(self, bbox):
        super().__init__()
        self.bbox = box(*bbox)
        shapely.prepare(self.bbox)
        self.wkb = osmium.geom.WKBFactory()
        self.ids, self.geoms, self.n_invalid = [], [], 0

    def way(self, w):
        if 'highway' not in w.tags:
            return
        try:
            g = shapely.from_wkb(self.wkb.create_linestring(w))
        except Exception:  # missing node locations at an extract edge or degenerate way
            self.n_invalid += 1
            return
        if self.bbox.intersects(g):
            self.ids.append(w.id)
            self.geoms.append(g)


def read_roads(bbox):
    """OSM ways with highway=* at 2016-01-01 within bbox, from the Vietnam and China snapshots (D1, D5, D5a)."""
    parts, invalid = [], {}
    for _, path, digest in OSM_SOURCES:
        if sha256(path) != digest:
            sys.exit(f'STOP: SHA256 mismatch for {path}')
        h = _HighwayWays(bbox)
        h.apply_file(str(path), locations=True)
        parts.append(gpd.GeoDataFrame({'osm_id': h.ids, 'source': path.name}, geometry=h.geoms, crs=4326))
        invalid[path.name] = h.n_invalid
    roads = pd.concat(parts, ignore_index=True).drop_duplicates(subset='osm_id')
    roads = gpd.GeoDataFrame(roads, geometry='geometry', crs=4326)
    roads.attrs['n_invalid_ways'] = invalid
    return roads


def fetch_roads(bbox, event, area_wgs):
    """OSM ways with highway=* at 2016-01-01 (deviation D1: ohsome geometry endpoint disabled,
    Geofabrik dated snapshots used; D5: China snapshot added for cross-border roads).
    Cross-checked against ohsome /elements/length at 2016-01-01."""
    roads = read_roads(bbox)
    geoms = list(roads.geometry.values)
    # cross-check: highway length inside the study area vs ohsome at the same date
    area_utm = gpd.GeoSeries([area_wgs], crs=4326).to_crs(UTM_CRS).iloc[0]
    length_pbf = float(roads.to_crs(UTM_CRS).intersection(area_utm).length.sum())
    sa = gpd.GeoDataFrame({'id': ['study_area']}, geometry=[area_wgs], crs=4326)
    r = requests.post(OHSOME_LENGTH_URL, data={'bpolys': sa.to_json(), 'filter': OHSOME_FILTER,
                                               'time': OSM_SNAPSHOT}, timeout=600)
    r.raise_for_status()
    length_ohsome = float(r.json()['result'][0]['value'])
    return geoms, {'sources': [{'url': u, 'path': p.as_posix(), 'sha256': h} for u, p, h in OSM_SOURCES],
                   'n_ways_by_source': {k: int(v) for k, v in roads['source'].value_counts().items()},
                   'n_invalid_ways_skipped': roads.attrs['n_invalid_ways'],
                   'parser': 'pyosmium ' + importlib.metadata.version('osmium'),
                   'filter': 'ways with highway=*', 'bbox_wgs84': bbox, 'n_ways': len(geoms),
                   'length_in_study_area_m': length_pbf, 'ohsome_length_2016_01_01_m': length_ohsome,
                   'ratio_pbf_to_ohsome': length_pbf / length_ohsome, 'deviations': ['D1', 'D5']}


def line_distance(x, y, lines_wgs, bbox):
    """Distance (m, EPSG:32648) to the nearest line, plus the bbox edge-effect flag (D4)."""
    to_utm = pyproj.Transformer.from_crs('EPSG:4326', UTM_CRS, always_xy=True).transform
    lines = [shp_transform(to_utm, g) for g in lines_wgs]
    tree = shapely.STRtree(lines)
    pts = shapely.points(np.column_stack([x, y]))
    idx, d = tree.query_nearest(pts, return_distance=True, all_matches=False)
    dist = np.full(len(pts), np.nan)
    dist[idx[0]] = d
    edge = shp_transform(to_utm, box(*bbox).segmentize(0.001)).exterior
    d_edge = shapely.distance(pts, edge)
    return dist, dist > d_edge


def nan_table(df):
    rows = []
    for lab, g in df.groupby('label'):
        for f in FEATURES:
            rows.append({'label': int(lab), 'feature': f, 'n': len(g), 'n_nan': int(g[f].isna().sum()),
                         'pct_nan': 100.0 * g[f].isna().mean()})
        rows.append({'label': int(lab), 'feature': 'ANY', 'n': len(g), 'n_nan': int(g[FEATURES].isna().any(axis=1).sum()),
                     'pct_nan': 100.0 * g[FEATURES].isna().any(axis=1).mean()})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--event', required=True)
    event = ap.parse_args().event
    t0 = time.perf_counter()
    ee.Initialize(project=EE_PROJECT)

    area_path = study_area_path(event)
    area_wgs = gpd.read_file(area_path).geometry.iloc[0]
    bbox = bbox_of(area_wgs)
    line_bbox = buffered_bbox(area_wgs)
    pos = pd.read_parquet(OUT_DIR / f'lsa2_3_positives_{event}.parquet')
    neg_path = OUT_DIR / f'lsa2_3_negatives_{event}.geojson'
    neg = gpd.read_file(neg_path)
    neg_utm = neg.to_crs(UTM_CRS)
    neg = pd.DataFrame({'point_id': [f'neg_{int(o):05d}' for o in neg['neg_order']],
                        'neg_order': neg['neg_order'].astype(int).values,
                        'lon': neg['lon'].values, 'lat': neg['lat'].values,
                        'x': neg_utm.geometry.x.values, 'y': neg_utm.geometry.y.values})
    pos = pos.assign(label=1, neg_order=pd.NA)
    neg = neg.assign(label=0, district=None, amatya_id=pd.NA)
    pts = pd.concat([pos, neg], ignore_index=True)
    n_pos, n_neg_cand = int((pts['label'] == 1).sum()), int((pts['label'] == 0).sum())

    log = []
    feats = ee_sample(pts['lon'].to_numpy(), pts['lat'].to_numpy(), log, label='points')
    rivers, river_meta = fetch_rivers(line_bbox, event)
    roads, road_meta = fetch_roads(line_bbox, event, area_wgs)
    pts = pd.concat([pts, feats], axis=1)
    pts['dist_to_river'], river_edge = line_distance(pts['x'], pts['y'], rivers, line_bbox)
    pts['dist_to_road'], road_edge = line_distance(pts['x'], pts['y'], roads, line_bbox)
    border, uncovered = vietnam_border(line_bbox)
    to_utm = pyproj.Transformer.from_crs('EPSG:4326', UTM_CRS, always_xy=True).transform
    xy = shapely.points(np.column_stack([pts['x'], pts['y']]))
    road_beyond_border = pts['dist_to_road'].to_numpy() > shapely.distance(xy, shp_transform(to_utm, border))
    d_unc = (np.full(len(pts), np.inf) if uncovered.is_empty
             else shapely.distance(xy, shp_transform(to_utm, uncovered)))
    road_beyond_uncovered = pts['dist_to_road'].to_numpy() > d_unc
    pts['provenance'] = 'HISTORICAL_EVENT'

    # D3: permanent-water mask on positives (negatives already exclude class 80)
    water = (pts['landcover_2015'] == WATER_CLASS).to_numpy()
    if (water & (pts['label'] == 0).to_numpy()).any():
        sys.exit('STOP: negative on class 80 despite the sampling exclusion')
    d3 = {'removed_positives': int(water.sum()),
          'removed_positives_by_district': {str(k): int(v) for k, v in
                                            pts.loc[water, 'district'].value_counts().sort_index().items()}}
    pts['d3_water_masked'] = water
    raw_path = OUT_DIR / f'lsa2_3_features_raw_{event}.parquet'
    pts.sort_values('point_id').to_parquet(raw_path, index=False)
    pts = pts[~water].reset_index(drop=True)
    n_pos = int((pts['label'] == 1).sum())

    # S1 / S4: NaN rates on all positives and all extracted negative candidates
    nt = nan_table(pts)
    piv = nt.pivot(index='feature', columns='label', values='pct_nan')
    rate_diff = (piv[1] - piv[0]).abs()
    stop_reasons = [f'{f}: NaN rate differs by {v:.2f} pp' for f, v in rate_diff.drop('ANY').items()
                    if v > S1_MAX_RATE_DIFF_PP]
    stop_reasons += [f'label {lab}: {v:.2f}% rows with NaN' for lab, v in piv.loc['ANY'].items()
                     if v > S1_MAX_CLASS_NAN_PCT]
    nt.to_csv(OUT_DIR / f'lsa2_3_nan_table_{event}.csv', index=False, lineterminator='\n')
    pd.DataFrame(log).to_csv(OUT_DIR / f'lsa2_3_feature_batch_log_{event}.csv', index=False, lineterminator='\n')

    report = {
        'event': event, 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'inputs': {'study_area': {'path': area_path.as_posix(), 'sha256': sha256(area_path)},
                   'positives': {'path': (OUT_DIR / f'lsa2_3_positives_{event}.parquet').as_posix(),
                                 'sha256': sha256(OUT_DIR / f'lsa2_3_positives_{event}.parquet')},
                   'negatives': {'path': neg_path.as_posix(), 'sha256': sha256(neg_path)}},
        'ee_assets': {'srtm': SRTM, 'clay': CLAY, 'bulk_density': BULKDENS, 'landcover': LC, 'rivers': RIVERS},
        'scales_m': {'terrain_soil': TERRAIN_SCALE_M, 'landcover': LC_SCALE_M},
        'bbox_wgs84': bbox, 'line_bbox_wgs84': line_bbox, 'line_buffer_m': LINE_BUFFER_M,
        'rivers': river_meta, 'roads_osm': road_meta,
        'd4_edge_effect': {'dist_to_river_n_points_beyond_buffered_bbox': int(river_edge.sum()),
                           'dist_to_road_n_points_beyond_buffered_bbox': int(road_edge.sum()),
                           'dist_to_road_n_points_nearer_to_vn_border_than_to_a_road': int(road_beyond_border.sum()),
                           'dist_to_road_n_points_nearer_to_uncovered_border_than_to_a_road':
                               int(road_beyond_uncovered.sum()),
                           'uncovered_border': 'Viet Nam land border not adjacent to China (roads not loaded)',
                           'note': 'roads from the Vietnam and China 2016-01-01 extracts (D5); other neighbours not included'},
        'd3_water_mask': d3,
        'n_positives_extracted': n_pos + d3['removed_positives'], 'n_positives_after_d3': n_pos, 'n_negative_candidates_extracted': n_neg_cand,
        'ee_batches': len(log), 'ee_batches_failed': int(sum(r['failed'] > 0 for r in log)),
        'nan_table': nt.to_dict('records'), 's1_stop': bool(stop_reasons), 's1_stop_reasons': stop_reasons,
        'raw_table': {'path': raw_path.as_posix(), 'sha256': sha256(raw_path)},
    }

    if not stop_reasons:
        clean = pts.dropna(subset=FEATURES)
        n_pos_final = int((clean['label'] == 1).sum())
        n_neg_target = 3 * n_pos_final
        cneg = clean[clean['label'] == 0].sort_values('neg_order')
        if len(cneg) < n_neg_target:
            print(f'WARNING: negative shortfall {n_neg_target - len(cneg)}')
        cneg = cneg.head(n_neg_target).copy()
        cneg['ratio_set'] = np.where(np.arange(len(cneg)) < n_pos_final, '1:1', '1:3 only')
        cpos = clean[clean['label'] == 1].copy()
        cpos['ratio_set'] = '1:1'
        ds = pd.concat([cpos, cneg]).sort_values('point_id').reset_index(drop=True)
        ds = ds[['point_id', 'label', 'ratio_set', 'neg_order', 'lon', 'lat', 'x', 'y', 'district', 'amatya_id',
                 'provenance'] + FEATURES]
        ds['neg_order'] = ds['neg_order'].astype('Int64')
        ds['amatya_id'] = ds['amatya_id'].astype('Int64')
        ds_path = OUT_DIR / f'lsa2_3_dataset_{event}.parquet'
        ds.to_parquet(ds_path, index=False)
        report['dataset'] = {
            'path': ds_path.as_posix(), 'sha256': sha256(ds_path), 'n_rows': int(len(ds)),
            'n_pos_final': n_pos_final, 'n_neg': int(len(cneg)),
            'n_neg_1to1': int((cneg['ratio_set'] == '1:1').sum()),
            'n_neg_1to3_only': int((cneg['ratio_set'] == '1:3 only').sum()),
            'dropped_d3_water_positives': d3['removed_positives'],
            'dropped_nan_positives': n_pos - n_pos_final,
            'dropped_nan_negative_candidates': n_neg_cand - int((clean['label'] == 0).sum()),
            'negative_candidates_unused_after_truncation': int((clean['label'] == 0).sum()) - len(cneg),
            'neg_shortfall': max(0, n_neg_target - len(cneg)),
            'feature_columns': FEATURES,
        }
    report['runtime_s'] = round(time.perf_counter() - t0, 1)
    write_json(OUT_DIR / f'lsa2_3_feature_extraction_{event}.json', report)
    print(json.dumps({k: v for k, v in report.items() if k != 'nan_table'}, indent=2, default=str))
    print(nt.pivot(index='feature', columns='label', values='n_nan').to_string())
    if stop_reasons:
        print('S1 STOP:', stop_reasons)


if __name__ == '__main__':
    main()
