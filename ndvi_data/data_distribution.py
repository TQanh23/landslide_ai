import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt


# =========================
# CONFIG
# =========================

INPUT_PATH = "data/landslide_inventory/landslide_events_vietnam_coolr.csv"

OUTPUT_DIR = "data/landslide_inventory/coordinate_check"
os.makedirs(OUTPUT_DIR, exist_ok=True)

LAT_COL = "event_lat"
LON_COL = "event_lon"
DATE_COL = "event_date"

# Approximate Vietnam bounding box
VN_LON_MIN = 102
VN_LON_MAX = 110
VN_LAT_MIN = 8
VN_LAT_MAX = 24


# =========================
# LOAD DATA
# =========================

df = pd.read_csv(INPUT_PATH)

print("=" * 80)
print("BASIC FILE INFO")
print("=" * 80)
print("Rows:", len(df))
print("Columns:", df.columns.tolist())
print(df.head())


# =========================
# CLEAN TYPES
# =========================

df[DATE_COL] = pd.to_datetime(df[DATE_COL], errors="coerce")
df[LAT_COL] = pd.to_numeric(df[LAT_COL], errors="coerce")
df[LON_COL] = pd.to_numeric(df[LON_COL], errors="coerce")


# =========================
# MISSING VALUE CHECK
# =========================

print("\n" + "=" * 80)
print("MISSING VALUE CHECK")
print("=" * 80)

print(df[[DATE_COL, LAT_COL, LON_COL]].isna().sum())

missing_coord = df[df[LAT_COL].isna() | df[LON_COL].isna()]
print("Rows with missing coordinate:", len(missing_coord))

if len(missing_coord) > 0:
    missing_coord.to_csv(
        os.path.join(OUTPUT_DIR, "missing_coordinates.csv"),
        index=False,
        encoding="utf-8"
    )


# =========================
# COORDINATE RANGE CHECK
# =========================

print("\n" + "=" * 80)
print("COORDINATE RANGE SUMMARY")
print("=" * 80)

print(df[[LAT_COL, LON_COL]].describe())

# Valid global coordinate check
df["valid_global_coordinate"] = (
    df[LAT_COL].between(-90, 90)
    & df[LON_COL].between(-180, 180)
)

invalid_global = df[~df["valid_global_coordinate"]]
print("Invalid global coordinates:", len(invalid_global))

if len(invalid_global) > 0:
    invalid_global.to_csv(
        os.path.join(OUTPUT_DIR, "invalid_global_coordinates.csv"),
        index=False,
        encoding="utf-8"
    )


# =========================
# VIETNAM BBOX CHECK
# =========================

df["inside_vietnam_bbox"] = (
    df[LON_COL].between(VN_LON_MIN, VN_LON_MAX)
    & df[LAT_COL].between(VN_LAT_MIN, VN_LAT_MAX)
)

inside_count = df["inside_vietnam_bbox"].sum()
outside_count = len(df) - inside_count

print("\n" + "=" * 80)
print("VIETNAM BOUNDING BOX CHECK")
print("=" * 80)
print("Inside Vietnam bbox:", inside_count)
print("Outside Vietnam bbox:", outside_count)
print("Inside percentage:", inside_count / len(df) * 100)

outside_vn = df[~df["inside_vietnam_bbox"]]

if len(outside_vn) > 0:
    outside_vn.to_csv(
        os.path.join(OUTPUT_DIR, "outside_vietnam_bbox.csv"),
        index=False,
        encoding="utf-8"
    )


# =========================
# DATE DISTRIBUTION
# =========================

print("\n" + "=" * 80)
print("DATE DISTRIBUTION")
print("=" * 80)

df["year"] = df[DATE_COL].dt.year
df["month"] = df[DATE_COL].dt.month
df["year_month"] = df[DATE_COL].dt.to_period("M").astype(str)

year_counts = df.groupby("year").size().sort_index()
month_counts = df.groupby(["year", "month"]).size().sort_index()

print("\nEvents by year:")
print(year_counts)

print("\nEvents by year-month:")
print(month_counts)

year_counts.to_csv(
    os.path.join(OUTPUT_DIR, "event_counts_by_year.csv"),
    encoding="utf-8"
)

month_counts.to_csv(
    os.path.join(OUTPUT_DIR, "event_counts_by_year_month.csv"),
    encoding="utf-8"
)


# =========================
# DUPLICATE COORDINATE CHECK
# =========================

print("\n" + "=" * 80)
print("DUPLICATE COORDINATE CHECK")
print("=" * 80)

coord_counts = (
    df.groupby([LAT_COL, LON_COL])
    .size()
    .reset_index(name="count")
    .sort_values("count", ascending=False)
)

print(coord_counts.head(20))

coord_counts.to_csv(
    os.path.join(OUTPUT_DIR, "duplicate_coordinate_counts.csv"),
    index=False,
    encoding="utf-8"
)


# =========================
# GRID DISTRIBUTION
# =========================

print("\n" + "=" * 80)
print("GRID DISTRIBUTION")
print("=" * 80)

# 0.5 degree grid
GRID_SIZE = 0.5

df["lat_bin"] = np.floor(df[LAT_COL] / GRID_SIZE) * GRID_SIZE
df["lon_bin"] = np.floor(df[LON_COL] / GRID_SIZE) * GRID_SIZE

grid_counts = (
    df.groupby(["lat_bin", "lon_bin"])
    .size()
    .reset_index(name="event_count")
    .sort_values("event_count", ascending=False)
)

print(grid_counts.head(30))

grid_counts.to_csv(
    os.path.join(OUTPUT_DIR, "event_counts_by_coordinate_grid.csv"),
    index=False,
    encoding="utf-8"
)


# =========================
# SCATTER PLOT
# =========================

plt.figure(figsize=(8, 10))
plt.scatter(
    df[LON_COL],
    df[LAT_COL],
    s=5,
    alpha=0.4
)

plt.xlim(VN_LON_MIN, VN_LON_MAX)
plt.ylim(VN_LAT_MIN, VN_LAT_MAX)

plt.xlabel("Longitude")
plt.ylabel("Latitude")
plt.title("Landslide Event Coordinate Distribution")
plt.grid(True)

scatter_path = os.path.join(OUTPUT_DIR, "landslide_event_scatter.png")
plt.savefig(scatter_path, dpi=300, bbox_inches="tight")
plt.close()

print("\nSaved scatter plot:", scatter_path)


# =========================
# SCATTER PLOT BY YEAR
# =========================

for year in sorted(df["year"].dropna().unique()):
    year_df = df[df["year"] == year]

    plt.figure(figsize=(8, 10))
    plt.scatter(
        year_df[LON_COL],
        year_df[LAT_COL],
        s=5,
        alpha=0.4
    )

    plt.xlim(VN_LON_MIN, VN_LON_MAX)
    plt.ylim(VN_LAT_MIN, VN_LAT_MAX)

    plt.xlabel("Longitude")
    plt.ylabel("Latitude")
    plt.title(f"Landslide Event Coordinates - {int(year)}")
    plt.grid(True)

    year_plot_path = os.path.join(
        OUTPUT_DIR,
        f"landslide_event_scatter_{int(year)}.png"
    )

    plt.savefig(year_plot_path, dpi=300, bbox_inches="tight")
    plt.close()

    print("Saved year scatter plot:", year_plot_path)


# =========================
# GRID HEATMAP-LIKE PLOT
# =========================

plt.figure(figsize=(8, 10))

plt.scatter(
    grid_counts["lon_bin"],
    grid_counts["lat_bin"],
    s=grid_counts["event_count"] * 2,
    alpha=0.5
)

plt.xlim(VN_LON_MIN, VN_LON_MAX)
plt.ylim(VN_LAT_MIN, VN_LAT_MAX)

plt.xlabel("Longitude Bin")
plt.ylabel("Latitude Bin")
plt.title("Landslide Event Density by 0.5° Grid")
plt.grid(True)

heatmap_path = os.path.join(OUTPUT_DIR, "landslide_event_grid_density.png")
plt.savefig(heatmap_path, dpi=300, bbox_inches="tight")
plt.close()

print("Saved grid density plot:", heatmap_path)


# =========================
# SAVE CLEAN CHECKED FILE
# =========================

checked_path = os.path.join(
    OUTPUT_DIR,
    "landslide_events_coordinate_checked.csv"
)

df.to_csv(
    checked_path,
    index=False,
    encoding="utf-8"
)

print("\n" + "=" * 80)
print("DONE")
print("=" * 80)
print("Saved checked CSV:", checked_path)
print("Saved outputs in:", OUTPUT_DIR)