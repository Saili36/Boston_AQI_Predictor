"""
fix_pm25_2020_2023.py
Fixes missing PM2.5 data for 2020-2023 by trying alternative
EPA parameter codes used for continuous PM2.5 monitors.

EPA sometimes uses different codes for PM2.5:
  88101 — FRM/FEM PM2.5 (primary)
  88502 — Acceptable PM2.5 (continuous, non-FRM)

Usage:
    python scripts/fix_pm25_2020_2023.py
"""

import io
import os
import time
import zipfile
import requests
import pandas as pd
from tqdm import tqdm

# ── Config ─────────────────────────────────────────────────────
FILTERED_DIR = "raw_data_main/epa/filtered"
STATE_CODE   = "25"
COUNTY_CODE  = "025"
BASE_URL     = "https://aqs.epa.gov/aqsweb/airdata/hourly_{param}_{year}.zip"

# Years and alternative param codes to try
FIX_YEARS    = [2020, 2021, 2022, 2023]
ALT_PARAMS   = ["88502", "88101"]   # try 88502 first, fallback to 88101

os.makedirs(FILTERED_DIR, exist_ok=True)

def try_download_filter(param, year) -> tuple:
    """Returns (dataframe, param_used) or (None, None)"""
    url = BASE_URL.format(param=param, year=year)
    try:
        print(f"    Trying param {param}...", end=" ", flush=True)
        resp = requests.get(url, stream=True, timeout=120)
        resp.raise_for_status()

        buf = io.BytesIO()
        total = int(resp.headers.get("content-length", 0))
        with tqdm(total=total, unit="B", unit_scale=True, leave=False) as bar:
            for chunk in resp.iter_content(chunk_size=65536):
                buf.write(chunk)
                bar.update(len(chunk))
        buf.seek(0)

        with zipfile.ZipFile(buf) as z:
            with z.open(z.namelist()[0]) as f:
                df = pd.read_csv(
                    f,
                    dtype={"State Code": str, "County Code": str},
                    low_memory=False
                )

        if df.empty or "State Code" not in df.columns:
            print("empty file")
            return None, None

        boston = df[
            (df["State Code"]  == STATE_CODE) &
            (df["County Code"] == COUNTY_CODE)
            ].copy()

        if boston.empty:
            print(f"0 Boston rows")
            return None, None

        print(f"{len(boston):,} Boston rows ✅")
        return boston, param

    except Exception as e:
        print(f"failed ({e})")
        return None, None


def main():
    print("Fixing PM2.5 data for 2020–2023\n")
    fixed = []
    still_missing = []

    for year in FIX_YEARS:
        print(f"\n  Year {year}:")
        saved = False

        for param in ALT_PARAMS:
            df, used_param = try_download_filter(param, year)

            if df is not None:
                # Save as standard pm25 file
                out_path = os.path.join(
                    FILTERED_DIR,
                    f"hourly_88101_{year}_boston.csv"
                )
                df.to_csv(out_path, index=False)
                size_kb = os.path.getsize(out_path) / 1024
                print(f"    Saved → {os.path.basename(out_path)} ({size_kb:.0f} KB)")
                fixed.append({"year": year, "param_used": used_param})
                saved = True
                break

            time.sleep(1)

        if not saved:
            still_missing.append(year)

    # ── Summary ────────────────────────────────────────────────
    print(f"\n{'='*50}")
    print(f"Fixed  : {len(fixed)} years — {[f['year'] for f in fixed]}")
    print(f"Still missing: {still_missing}")

    if fixed:
        for f in fixed:
            print(f"  PM2.5 {f['year']} → used param {f['param_used']}")

    if still_missing:
        print(f"\n⚠️  Could not fix: {still_missing}")
        print("  These years may need manual download from EPA AirData:")
        print("  https://www.epa.gov/outdoor-air-quality-data/download-daily-data")


if __name__ == "__main__":
    main()