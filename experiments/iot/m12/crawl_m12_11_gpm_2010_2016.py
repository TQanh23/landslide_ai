"""m12_11: crawl GPM IMERG V07 daily rain 2010-2016 for the 3 m12_10 grid points (plan section 1).

Same code path as notebooks/exploration/GPM_IMERG_data_crawl.ipynb (cells 2-6): NASA/GPM_L3/IMERG_V07 'precipitation',
15 km buffer around the point, daily sum of half-hour images x 0.5 h (mm) and daily max (mm/h), mean over the buffer at
scale 11132, one yearly CSV chunk per request, concatenated and sorted by date. As in the notebook, filterDate(START,
END) excludes END, so the last day (2016-12-31) is NaN (outside May-Sep; m12_10 D2).

Run from the repo root (needs Earth Engine credentials):
    python experiments/iot/m12/crawl_m12_11_gpm_2010_2016.py
Writes satelite_data/data/gpm_imerg_csv/{site}_gpm_imerg_data_crawl_2010-01-01_2016-12-31.csv; yearly chunks go to
data/raw/gpm_m12_11_chunks/ (gitignored). Prints only day counts, NaN counts and SHA256 (LF), no rain statistics
(plan section 1). Data: HISTORICAL_REMOTE_SENSING.
"""
import hashlib
import os
import sys
import time
import urllib.request

import ee
import pandas as pd

PROJECT = "annular-text-470908-b6"  # notebook cell 1
POINTS = {"YenBai_001": (21.81, 104.08), "LaiChau_001": (22.25, 103.25), "SonLa_001": (21.5, 103.5)}  # m12_10 files
START_DATE, END_DATE = "2010-01-01", "2016-12-31"
OUTPUT_DIR = "satelite_data/data/gpm_imerg_csv"
CHUNK_DIR = "data/raw/gpm_m12_11_chunks"
TIMEOUT_S = 600  # per download; the notebook's urlretrieve has no timeout and hung once


def crawl(location_id, lat, lon):
    point = ee.Geometry.Point([lon, lat])
    roi = point.buffer(15000)
    gpm = (ee.ImageCollection("NASA/GPM_L3/IMERG_V07").filterBounds(roi).filterDate(START_DATE, END_DATE)
           .select("precipitation"))

    def daily_gpm_feature(date):
        date = ee.Date(date)
        next_date = date.advance(1, "day")
        daily = gpm.filterDate(date, next_date)
        # GPM precipitation is mm/hr; each image represents 30 minutes = 0.5 hour.
        daily_rain_mm_img = daily.map(lambda img: img.multiply(0.5).rename("rainfall_mm")).sum()
        max_intensity_img = daily.max().rename("max_rainfall_intensity_mm_hr")
        combined = daily_rain_mm_img.addBands(max_intensity_img)
        stats = combined.reduceRegion(reducer=ee.Reducer.mean(), geometry=roi, scale=11132, maxPixels=1e13)
        return ee.Feature(None, stats).set({"date": date.format("YYYY-MM-dd"), "location_id": location_id,
                                            "lat": lat, "lon": lon})

    chunk_files = []
    start_year, end_year = int(START_DATE[:4]), int(END_DATE[:4])
    for year in range(start_year, end_year + 1):
        year_start = f"{year}-01-01"
        year_end = (ee.Date(END_DATE).advance(1, "day").format("YYYY-MM-dd").getInfo() if year == end_year
                    else f"{year + 1}-01-01")
        start, end = ee.Date(year_start), ee.Date(year_end)
        n_days = end.difference(start, "day")
        date_list = ee.List.sequence(0, n_days.subtract(1)).map(lambda d: start.advance(d, "day"))
        fc = ee.FeatureCollection(date_list.map(daily_gpm_feature))
        path = os.path.join(CHUNK_DIR, f"{location_id}_gpm_raw_chunk_{year}.csv")
        if os.path.exists(path):  # resume: chunk already downloaded
            chunk_files.append(path)
            print(f"{location_id} {year}: chunk exists", flush=True)
            continue
        for attempt in range(5):
            try:
                print(f"{location_id} {year}: requesting (attempt {attempt + 1})", flush=True)
                url = fc.getDownloadURL(filetype="csv", filename=f"{location_id}_gpm_{year}")
                with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:
                    data = r.read()
                with open(path + ".part", "wb") as f:
                    f.write(data)
                os.replace(path + ".part", path)
                break
            except Exception as e:  # retry transient EE/network errors
                print(f"{location_id} {year}: attempt {attempt + 1} failed: {e}", flush=True)
                time.sleep(10)
        else:
            raise SystemExit(f"{location_id} {year}: download failed")
        chunk_files.append(path)
        print(f"{location_id} {year}: saved chunk", flush=True)
        time.sleep(2)
    df = pd.concat([pd.read_csv(f) for f in chunk_files], ignore_index=True)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    df = df.drop(columns=["system:index", ".geo"], errors="ignore")
    out = os.path.join(OUTPUT_DIR, f"{location_id}_gpm_imerg_data_crawl_{START_DATE}_{END_DATE}.csv")
    df.to_csv(out, index=False, lineterminator="\n")
    return out


def check(path):
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    df = pd.read_csv(path, parse_dates=["date"])
    season = df[df["date"].dt.month.between(5, 9)]
    nan_rows = df.loc[df[["rainfall_mm", "max_rainfall_intensity_mm_hr"]].isna().any(axis=1), "date"]
    contiguous = bool((df["date"].diff().dropna() == pd.Timedelta("1D")).all())
    return {"rows": len(df), "first": str(df["date"].iloc[0].date()), "last": str(df["date"].iloc[-1].date()),
            "contiguous": contiguous, "columns": list(df.columns),
            "nan_may_sep": int(season[["rainfall_mm", "max_rainfall_intensity_mm_hr"]].isna().sum().sum()),
            "nan_dates": [str(d.date()) for d in nan_rows], "sha256_lf": sha}


if __name__ == "__main__":
    os.makedirs(CHUNK_DIR, exist_ok=True)
    ee.Initialize(project=PROJECT)
    ee.data.setDeadline(TIMEOUT_S * 1000)  # getDownloadURL hung once with no deadline (LaiChau 2014)
    sites = sys.argv[1:] or list(POINTS)
    for site in sites:
        lat, lon = POINTS[site]
        p = crawl(site, lat, lon)
        print(site, p, check(p), flush=True)
