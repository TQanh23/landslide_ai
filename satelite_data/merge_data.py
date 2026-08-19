"""
Landslide AI - Satellite & Environmental Data Merge Script
Merges multi-source satellite, meteorological, optical, topographic, and geotechnical data
into two master datasets:
1. Master Dataset WITHOUT simulated Factor of Safety (FOS)
2. Master Dataset WITH simulated Factor of Safety (FOS) and stability classes
"""

import os
import argparse
import numpy as np
import pandas as pd


def get_processing_level(image_id):
    """Determine Sentinel-2 processing level (L2A > L1C)."""
    if pd.isna(image_id):
        return 0
    return 2 if "L2A" in str(image_id) else 1


def merge_satellite_data(
    location_id: str = "YenBai_001",
    start_date: str = "2017-01-01",
    end_date: str = "2023-12-31",
    base_dir: str = ".",
    output_dir: str = "data/master_dataset/",
):
    """
    Merge ERA5-Land, GPM IMERG, Sentinel-2, SRTM Terrain, and Soil Geotechnical data,
    then produce two master CSV datasets (without FOS and with FOS).
    """
    dir_era5 = os.path.join(base_dir, "data/era5_land_csv")
    dir_gpm = os.path.join(base_dir, "data/gpm_imerg_csv")
    dir_s2 = os.path.join(base_dir, "data/sentinel2_csv")
    dir_srtm = os.path.join(base_dir, "data/srtm_terrain_csv")
    dir_soil = os.path.join(base_dir, "data/geotechnical_csv")
    out_dir = os.path.join(base_dir, output_dir)

    os.makedirs(out_dir, exist_ok=True)

    file_era5 = os.path.join(dir_era5, f"{location_id}_era5_land_data_crawl_{start_date}_{end_date}.csv_model_ready_features.csv")
    file_gpm = os.path.join(dir_gpm, f"{location_id}_gpm_imerg_data_crawl_{start_date}_{end_date}.csv_model_ready_rainfall.csv")
    file_s2 = os.path.join(dir_s2, f"Sentinel2_{location_id}_raw_and_rgb_indices_timeseries.csv")
    file_srtm = os.path.join(dir_srtm, f"srtm_terrain_{location_id}_srtm_terrain_features.csv")
    file_soil = os.path.join(dir_soil, f"{location_id}_soil_properties.csv")

    # Verify input files exist
    for label, path in [("ERA5", file_era5), ("GPM", file_gpm), ("Sentinel-2", file_s2), ("SRTM", file_srtm), ("Soil", file_soil)]:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Missing required input file for {label}: {path}")

    print("=" * 80)
    print(f"MERGING DATA FOR LOCATION: {location_id} ({start_date} to {end_date})")
    print("=" * 80)

    # ---------------------------------------------------------
    # 1. Load and Clean Sentinel-2 Optical Data
    # ---------------------------------------------------------
    print("[1/5] Processing Sentinel-2 Optical Data...")
    df_s2 = pd.read_csv(file_s2)
    df_s2["date"] = pd.to_datetime(df_s2["date"])

    # Drop cloudy observations missing core bands
    df_s2 = df_s2.dropna(subset=["B2", "B3", "B4", "B8"])

    # Prioritize L2A over L1C, then sort by cloud percentage
    df_s2["processing_level"] = df_s2["image_id"].apply(get_processing_level)
    df_s2 = df_s2.sort_values(
        by=["date", "processing_level", "cloud_percentage"],
        ascending=[True, False, True]
    )

    # Deduplicate same-day images
    df_s2_clean = df_s2.drop_duplicates(subset=["date"], keep="first").copy()
    df_s2_clean = df_s2_clean.drop(
        columns=["processing_level", "image_id", "cloud_percentage"],
        errors="ignore"
    )

    # Continuous daily spine and backward/forward fill
    full_date_range = pd.date_range(start=start_date, end=end_date, freq="D")
    df_s2_daily = pd.DataFrame({"date": full_date_range})
    df_s2_clean = df_s2_clean.sort_values("date")
    df_s2_daily = pd.merge_asof(df_s2_daily, df_s2_clean, on="date", direction="backward")
    df_s2_daily = df_s2_daily.bfill()

    # ---------------------------------------------------------
    # 2. Merge Meteorological & Hydrological Time-Series (ERA5 + GPM)
    # ---------------------------------------------------------
    print("[2/5] Merging ERA5-Land and GPM-IMERG Weather & Precipitation...")
    df_era5 = pd.read_csv(file_era5)
    df_gpm = pd.read_csv(file_gpm)

    df_era5["date"] = pd.to_datetime(df_era5["date"])
    df_gpm["date"] = pd.to_datetime(df_gpm["date"])

    df_master = pd.merge(df_era5, df_gpm, on=["date", "location_id", "lat", "lon"], how="outer")
    df_master = df_master.sort_values("date").reset_index(drop=True)

    # ---------------------------------------------------------
    # 3. Merge Optical Time-Series
    # ---------------------------------------------------------
    print("[3/5] Merging Daily Sentinel-2 Features...")
    if "lat" in df_s2_daily.columns:
        df_s2_daily = df_s2_daily.drop(columns=["lat", "lon", "location_id"], errors="ignore")

    df_master = pd.merge(df_master, df_s2_daily, on="date", how="left")

    # ---------------------------------------------------------
    # 4. Merge Static Terrain (SRTM) and Soil Geotechnical Properties
    # ---------------------------------------------------------
    print("[4/5] Merging Topographic (SRTM) and Soil Geotechnical Properties...")
    df_srtm = pd.read_csv(file_srtm)
    df_soil = pd.read_csv(file_soil)

    srtm_cols = ["location_id", "slope_deg_mean", "elevation_mean", "aspect_deg_mean", "roughness_mean"]
    soil_cols = ["location_id", "clay_percent", "sand_percent", "gamma_kN_m3"]

    # Filter to only existing columns
    srtm_cols_present = [c for c in srtm_cols if c in df_srtm.columns]
    soil_cols_present = [c for c in soil_cols if c in df_soil.columns]

    df_master = pd.merge(df_master, df_srtm[srtm_cols_present], on="location_id", how="left")
    df_master = pd.merge(df_master, df_soil[soil_cols_present], on="location_id", how="left")

    # ---------------------------------------------------------
    # 5. Export Master Dataset WITHOUT Simulated FOS
    # ---------------------------------------------------------
    start_year = pd.to_datetime(start_date).year
    end_year = pd.to_datetime(end_date).year

    output_file_without_fos = os.path.join(
        out_dir, f"{location_id}_master_dataset_without_fos_{start_year}_{end_year}.csv"
    )
    df_without_fos = df_master.copy()
    df_without_fos.to_csv(output_file_without_fos, index=False)
    print(f"\n-> [FILE 1] Successfully saved dataset WITHOUT FOS:")
    print(f"   Path:  {output_file_without_fos}")
    print(f"   Shape: {df_without_fos.shape} (Rows: {df_without_fos.shape[0]}, Cols: {df_without_fos.shape[1]})")

    # ---------------------------------------------------------
    # 6. Physical Geotechnical Simulation (Factor of Safety - FOS)
    # ---------------------------------------------------------
    print("\n[5/5] Computing Geotechnical Simulation (Infinite Slope FOS)...")
    df_with_fos = df_master.copy()

    # Soil texture fractions & friction angle
    silt_percent = (100.0 - df_with_fos["sand_percent"] - df_with_fos["clay_percent"]).clip(lower=0)
    sand_frac = df_with_fos["sand_percent"] / 100.0
    clay_frac = df_with_fos["clay_percent"] / 100.0
    silt_frac = silt_percent / 100.0

    df_with_fos["phi_prime_deg"] = (sand_frac * 34.0) + (silt_frac * 28.0) + (clay_frac * 20.0)
    base_c_prime = (sand_frac * 0.0) + (silt_frac * 5.0) + (clay_frac * 15.0)

    df_with_fos["slip_depth_m"] = 2.0
    gamma_w = 9.81  # Unit weight of water (kN/m3)

    beta_rad = np.radians(df_with_fos["slope_deg_mean"])
    phi_rad = np.radians(df_with_fos["phi_prime_deg"])

    # Degree of Saturation (Sr) & Dynamic Cohesion Loss
    porosity = 0.65
    saturation_ratio = (df_with_fos["soil_moisture_28_100cm_mean"] / porosity).clip(upper=1.0)
    residual_cohesion = 0.55
    df_with_fos["c_prime_kPa"] = base_c_prime * (1.0 - saturation_ratio * (1.0 - residual_cohesion))

    # Transient pore-water pressure
    df_with_fos["pore_pressure_u"] = saturation_ratio * df_with_fos["slip_depth_m"] * gamma_w * (np.cos(beta_rad) ** 2)

    # Infinite Slope Stability Equation
    driving_force = df_with_fos["gamma_kN_m3"] * df_with_fos["slip_depth_m"] * np.sin(beta_rad) * np.cos(beta_rad)
    friction_force = (
        df_with_fos["gamma_kN_m3"] * df_with_fos["slip_depth_m"] * (np.cos(beta_rad) ** 2)
        - df_with_fos["pore_pressure_u"]
    ) * np.tan(phi_rad)
    friction_force = friction_force.clip(lower=0)

    resisting_force = df_with_fos["c_prime_kPa"] + friction_force
    df_with_fos["simulated_FOS"] = resisting_force / driving_force

    # Categorical Stability Classification
    conditions = [
        (df_with_fos["simulated_FOS"] <= 1.0),
        (df_with_fos["simulated_FOS"] > 1.0) & (df_with_fos["simulated_FOS"] <= 1.2),
        (df_with_fos["simulated_FOS"] > 1.2),
    ]
    choices = ["Unstable", "Marginally Stable", "Stable"]
    df_with_fos["stability_class"] = np.select(conditions, choices, default="Unknown")

    # ---------------------------------------------------------
    # 7. Export Master Dataset WITH Simulated FOS
    # ---------------------------------------------------------
    output_file_with_fos = os.path.join(
        out_dir, f"{location_id}_master_dataset_with_fos_{start_year}_{end_year}.csv"
    )
    df_with_fos.to_csv(output_file_with_fos, index=False)
    print(f"-> [FILE 2] Successfully saved dataset WITH FOS:")
    print(f"   Path:  {output_file_with_fos}")
    print(f"   Shape: {df_with_fos.shape} (Rows: {df_with_fos.shape[0]}, Cols: {df_with_fos.shape[1]})")

    print("\n" + "=" * 80)
    print("MERGE SUMMARY & COMPARISON")
    print("=" * 80)
    print(f"Location:           {location_id}")
    print(f"Timeline:           {df_master['date'].min().date()} to {df_master['date'].max().date()}")
    print(f"File without FOS:   {output_file_without_fos} (Columns: {df_without_fos.shape[1]})")
    print(f"File with FOS:      {output_file_with_fos} (Columns: {df_with_fos.shape[1]})")
    added_cols = [c for c in df_with_fos.columns if c not in df_without_fos.columns]
    print(f"FOS Simulation Cols Added ({len(added_cols)}): {added_cols}")
    print("=" * 80)

    return df_without_fos, df_with_fos


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Merge multi-source satellite and environmental data.")
    parser.add_argument("--location", type=str, default="YenBai_001", help="Location identifier (e.g., YenBai_001, SonLa_001)")
    parser.add_argument("--start-date", type=str, default="2017-01-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", type=str, default="2023-12-31", help="End date (YYYY-MM-DD)")
    parser.add_argument("--base-dir", type=str, default=".", help="Base directory of the project/satelite_data folder")
    parser.add_argument("--output-dir", type=str, default="data/master_dataset/", help="Output directory for master datasets")

    args = parser.parse_args()
    merge_satellite_data(
        location_id=args.location,
        start_date=args.start_date,
        end_date=args.end_date,
        base_dir=args.base_dir,
        output_dir=args.output_dir,
    )
