"""
build_dataset.py
Builds the final Boston AQI hourly dataset from:
  1. Filtered EPA AQS CSVs     (raw_data_main/epa/filtered/)
  2. Open-Meteo weather API    (fetched automatically)

Output: Data/boston_aqi_hourly.csv

Usage:
    pip install pandas requests openmeteo-requests retry-requests tqdm
    python scripts/build_dataset.py
"""

import os
import glob
import warnings
import requests
import numpy as np
import pandas as pd
from tqdm import tqdm

warnings.filterwarnings("ignore")

# ── Configuration ──────────────────────────────────────────────
START_YEAR   = 2010
END_YEAR     = 2024
FILTERED_DIR = "raw_data_main/epa/filtered"
OUTPUT_DIR   = "Data"
OUTPUT_FILE  = os.path.join(OUTPUT_DIR, "boston_aqi_hourly.csv")
LAT, LON     = 42.3601, -71.0589   # Boston

PARAM_MAP = {
    "88101": "pm25",
    "44201": "o3",
    "42602": "no2",
    "42101": "co",
    "42401": "so2",
}

os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── US EPA AQI Breakpoints ─────────────────────────────────────
AQI_BREAKPOINTS = {
    "pm25": [
        (0.0,   12.0,   0,  50),
        (12.1,  35.4,  51, 100),
        (35.5,  55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5,250.4, 201, 300),
        (250.5,350.4, 301, 400),
        (350.5,500.4, 401, 500),
    ],
    "o3": [
        (0.000, 0.054,   0,  50),
        (0.055, 0.070,  51, 100),
        (0.071, 0.085, 101, 150),
        (0.086, 0.105, 151, 200),
        (0.106, 0.200, 201, 300),
    ],
    "no2": [
        (0,    53,    0,  50),
        (54,   100,  51, 100),
        (101,  360, 101, 150),
        (361,  649, 151, 200),
        (650, 1249, 201, 300),
        (1250,1649, 301, 400),
        (1650,2049, 401, 500),
    ],
    "co": [
        (0.0,  4.4,   0,  50),
        (4.5,  9.4,  51, 100),
        (9.5, 12.4, 101, 150),
        (12.5,15.4, 151, 200),
        (15.5,30.4, 201, 300),
        (30.5,40.4, 301, 400),
        (40.5,50.4, 401, 500),
    ],
    "so2": [
        (0,    35,   0,  50),
        (36,   75,  51, 100),
        (76,  185, 101, 150),
        (186, 304, 151, 200),
        (305, 604, 201, 300),
        (605, 804, 301, 400),
        (805,1004, 401, 500),
    ],
}

AQI_CATEGORIES = [
    (0,   50,  "Good"),
    (51,  100, "Moderate"),
    (101, 150, "Unhealthy for Sensitive Groups"),
    (151, 200, "Unhealthy"),
    (201, 300, "Very Unhealthy"),
    (301, 500, "Hazardous"),
]

# ── Helpers ────────────────────────────────────────────────────
def calc_sub_index(conc, breakpoints):
    if pd.isna(conc) or conc < 0:
        return np.nan
    for c_lo, c_hi, aqi_lo, aqi_hi in breakpoints:
        if c_lo <= conc <= c_hi:
            return ((aqi_hi - aqi_lo) / (c_hi - c_lo)) * (conc - c_lo) + aqi_lo
    return np.nan

def get_aqi_category(aqi):
    if pd.isna(aqi):
        return "Unknown"
    for lo, hi, label in AQI_CATEGORIES:
        if lo <= aqi <= hi:
            return label
    return "Hazardous"

# ── Step 1: Load filtered EPA CSVs ────────────────────────────
def load_epa() -> pd.DataFrame:
    print("\n── Step 1: Loading filtered EPA data ─────────────────")
    frames = []

    for param_code, col_name in PARAM_MAP.items():
        files = sorted(glob.glob(
            os.path.join(FILTERED_DIR, f"hourly_{param_code}_*_boston.csv")
        ))

        if not files:
            print(f"  {col_name:6s} → ⚠️  No files found — will be all NaN")
            continue

        param_frames = []
        for fpath in tqdm(files, desc=f"  {col_name:6s}", leave=False):
            try:
                df = pd.read_csv(fpath, low_memory=False)

                if "Date Local" not in df.columns or "Time Local" not in df.columns:
                    continue

                df["datetime"] = pd.to_datetime(
                    df["Date Local"] + " " + df["Time Local"],
                    format="%Y-%m-%d %H:%M",
                    errors="coerce"
                )

                df = (df.dropna(subset=["datetime", "Sample Measurement"])
                      .groupby("datetime", as_index=False)["Sample Measurement"]
                      .mean())
                df.rename(columns={"Sample Measurement": col_name}, inplace=True)
                param_frames.append(df)

            except Exception as e:
                print(f"\n  [ERROR] {os.path.basename(fpath)}: {e}")

        if param_frames:
            combined = pd.concat(param_frames, ignore_index=True)
            combined = combined.groupby("datetime", as_index=False)[col_name].mean()
            frames.append(combined)
            yr_min = combined["datetime"].dt.year.min()
            yr_max = combined["datetime"].dt.year.max()
            print(f"  {col_name:6s} → {len(combined):>8,} rows  ({yr_min}–{yr_max})")

    if not frames:
        raise RuntimeError("No EPA data loaded — check filtered directory.")

    # Outer join all pollutants on datetime
    print("\n  Merging pollutants...")
    merged = frames[0]
    for df in frames[1:]:
        merged = pd.merge(merged, df, on="datetime", how="outer")

    merged = merged.sort_values("datetime").reset_index(drop=True)

    # Ensure all pollutant columns exist even if missing
    for col in ["pm25", "o3", "no2", "co", "so2"]:
        if col not in merged.columns:
            merged[col] = np.nan

    print(f"\n  Pollutants merged: {len(merged):,} rows")
    return merged

# ── Step 2: Fetch Open-Meteo weather ──────────────────────────
def fetch_weather() -> pd.DataFrame:
    print("\n── Step 2: Fetching Open-Meteo weather ───────────────")
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude":        LAT,
        "longitude":       LON,
        "start_date":      f"{START_YEAR}-01-01",
        "end_date":        f"{END_YEAR}-12-31",
        "hourly": [
            "temperature_2m",
            "relative_humidity_2m",
            "dew_point_2m",
            "wind_speed_10m",
            "surface_pressure",
        ],
        "wind_speed_unit": "mph",
        "temperature_unit":"fahrenheit",
        "timezone":        "America/New_York",
    }

    print("  Calling API (may take ~30s)...", end=" ", flush=True)
    resp = requests.get(url, params=params, timeout=180)
    resp.raise_for_status()
    data = resp.json()["hourly"]

    df = pd.DataFrame({
        "datetime":    pd.to_datetime(data["time"]),
        "temp_f":      data["temperature_2m"],
        "humidity":    data["relative_humidity_2m"],
        "dew_point_f": data["dew_point_2m"],
        "wind_speed":  data["wind_speed_10m"],
        "pressure":    data["surface_pressure"],
    })
    print(f"{len(df):,} rows ✅")
    return df

# ── Step 3: Merge ──────────────────────────────────────────────
def merge_datasets(epa: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    print("\n── Step 3: Merging EPA + weather ──────────────────────")
    df = pd.merge(epa, weather, on="datetime", how="inner")
    print(f"  After merge: {len(df):,} rows, {df.shape[1]} columns")
    return df

# ── Step 4: Compute AQI ────────────────────────────────────────
def compute_aqi(df: pd.DataFrame) -> pd.DataFrame:
    print("\n── Step 4: Computing AQI ──────────────────────────────")

    df["aqi_pm25"] = df["pm25"].apply(
        lambda x: calc_sub_index(x, AQI_BREAKPOINTS["pm25"]))
    df["aqi_o3"]   = df["o3"].apply(
        lambda x: calc_sub_index(x / 1000 if pd.notna(x) else x,
                                 AQI_BREAKPOINTS["o3"]))
    df["aqi_no2"]  = df["no2"].apply(
        lambda x: calc_sub_index(x, AQI_BREAKPOINTS["no2"]))
    df["aqi_co"]   = df["co"].apply(
        lambda x: calc_sub_index(x, AQI_BREAKPOINTS["co"]))
    df["aqi_so2"]  = df["so2"].apply(
        lambda x: calc_sub_index(x, AQI_BREAKPOINTS["so2"]))

    sub_cols = ["aqi_pm25", "aqi_o3", "aqi_no2", "aqi_co", "aqi_so2"]

    # AQI = max sub-index across available pollutants
    df["AQI"] = df[sub_cols].max(axis=1, skipna=True)
    df["AQI_category"] = df["AQI"].apply(get_aqi_category)

    # Drop helper sub-index columns
    df.drop(columns=sub_cols, inplace=True)

    print(f"  AQI range: {df['AQI'].min():.1f} – {df['AQI'].max():.1f}")
    print(f"\n  Category distribution:")
    print(df["AQI_category"].value_counts().to_string())
    return df

# ── Step 5: Feature engineering ───────────────────────────────
def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    print("\n── Step 5: Engineering features ──────────────────────")
    df = df.sort_values("datetime").reset_index(drop=True)

    # Lag & rolling features
    df["lag_aqi_1hr"] = df["AQI"].shift(1)
    df["lag_aqi_3hr"] = df["AQI"].shift(3)
    df["rolling_7hr"] = df["AQI"].shift(1).rolling(7).mean()

    # Time features
    df["hour"]        = df["datetime"].dt.hour
    df["month"]       = df["datetime"].dt.month
    df["day_of_week"] = df["datetime"].dt.dayofweek
    df["year"]        = df["datetime"].dt.year

    pollutant_cols = ["pm25", "o3", "no2", "co", "so2"]
    # visibility and dew_point_f are optional — often sparse in historical data
    weather_cols   = ["temp_f", "humidity", "wind_speed", "pressure"]
    before = len(df)

    # Rule 1: Drop rows where ALL pollutants are NaN
    # (can't compute AQI at all)
    all_missing_mask = df[pollutant_cols].isna().all(axis=1)
    df = df[~all_missing_mask]
    dropped_all = before - len(df)

    # Rule 2: Drop rows where AQI couldn't be computed
    # (shouldn't happen after rule 1, but safety check)
    df.dropna(subset=["AQI"], inplace=True)
    dropped_aqi = before - dropped_all - len(df)

    # Rule 3: Drop rows missing any weather feature
    # (model always needs weather inputs)
    before_weather = len(df)
    df.dropna(subset=weather_cols, inplace=True)
    dropped_weather = before_weather - len(df)

    print(f"  Dropped {dropped_all:,} rows — all pollutants missing")
    print(f"  Dropped {dropped_aqi:,} rows — AQI could not be computed")
    print(f"  Dropped {dropped_weather:,} rows — weather features missing")
    print(f"  Kept   {len(df):,} rows total")

    # Per-pollutant coverage report
    print(f"\n  Pollutant coverage:")
    for col in pollutant_cols:
        n     = df[col].notna().sum()
        pct   = n / len(df) * 100
        years = sorted(df[df[col].notna()]["year"].unique())
        yr_str = f"{min(years)}–{max(years)}" if years else "none"
        print(f"    {col:6s}: {n:>8,} rows ({pct:5.1f}%)  years: {yr_str}")
    return df

# ── Step 6: Save ───────────────────────────────────────────────
def save(df: pd.DataFrame):
    print("\n── Step 6: Saving ─────────────────────────────────────")
    df.to_csv(OUTPUT_FILE, index=False)
    size_mb = os.path.getsize(OUTPUT_FILE) / (1024 * 1024)
    print(f"  File  : {OUTPUT_FILE}")
    print(f"  Rows  : {len(df):,}")
    print(f"  Cols  : {df.shape[1]}")
    print(f"  Size  : {size_mb:.1f} MB")
    print(f"\n  Columns: {list(df.columns)}")

# ── Main ───────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 55)
    print("  Boston AQI Dataset Builder")
    print(f"  Period : {START_YEAR}–{END_YEAR}")
    print(f"  Source : {os.path.abspath(FILTERED_DIR)}")
    print("=" * 55)

    epa     = load_epa()
    weather = fetch_weather()
    df      = merge_datasets(epa, weather)
    df      = compute_aqi(df)
    df      = engineer_features(df)
    save(df)

    print("\n✅ Dataset ready!")
    print(f"   Next: python notebooks/EDA.ipynb")