"""
download_epa_data.py
Downloads EPA AQS hourly CSVs, instantly filters to Suffolk County
(Boston), saves only the Boston rows, and discards the national file.
Tracks files with no Boston data and saves a report at the end.

Usage:
    pip install requests tqdm pandas
    python scripts/download_epa_data.py
"""

import os
import io
import sys
import time
import zipfile
import requests
import pandas as pd
from tqdm import tqdm
from datetime import datetime

# ── Configuration ──────────────────────────────────────────────
START_YEAR   = 2010
END_YEAR     = 2024
STATE_CODE   = "25"
COUNTY_CODE  = "025"
FILTERED_DIR = "raw_data_main/epa/filtered"
LOG_DIR      = "raw_data_main/epa"
BASE_URL     = "https://aqs.epa.gov/aqsweb/airdata/hourly_{param}_{year}.zip"

POLLUTANTS = {
    "88101": "PM2.5",
    "44201": "Ozone",
    "42602": "NO2",
    "42101": "CO",
    "42401": "SO2",
}

os.makedirs(FILTERED_DIR, exist_ok=True)
os.makedirs(LOG_DIR,      exist_ok=True)

# ── Tracking ───────────────────────────────────────────────────
no_boston_data = []   # files downloaded but had 0 Boston rows
failed         = []   # files that failed to download
success        = 0

# ── Core function ──────────────────────────────────────────────
def download_filter_save(param, name, year) -> str:
    """
    Returns one of: 'skipped' | 'saved' | 'empty' | 'failed'
    """
    global success

    url       = BASE_URL.format(param=param, year=year)
    out_fname = f"hourly_{param}_{year}_boston.csv"
    out_path  = os.path.join(FILTERED_DIR, out_fname)

    # Already processed — skip
    if os.path.exists(out_path):
        success += 1
        return "skipped"

    # ── Download zip into memory (no disk write) ───────────────
    try:
        resp = requests.get(url, stream=True, timeout=120)
        resp.raise_for_status()

        total_size = int(resp.headers.get("content-length", 0))
        buf = io.BytesIO()
        with tqdm(
                total=total_size, unit="B", unit_scale=True,
                leave=False, desc=f"    {name} {year}"
        ) as bar:
            for chunk in resp.iter_content(chunk_size=65536):
                buf.write(chunk)
                bar.update(len(chunk))
        buf.seek(0)

    except requests.exceptions.HTTPError as e:
        failed.append({
            "param": param, "name": name, "year": year,
            "url": url, "reason": str(e)
        })
        return "failed"
    except Exception as e:
        failed.append({
            "param": param, "name": name, "year": year,
            "url": url, "reason": str(e)
        })
        return "failed"

    # ── Unzip in memory, filter instantly ─────────────────────
    try:
        with zipfile.ZipFile(buf) as z:
            csv_name = z.namelist()[0]
            with z.open(csv_name) as f:
                df = pd.read_csv(
                    f,
                    dtype={"State Code": str, "County Code": str},
                    low_memory=False
                )

        boston = df[
            (df["State Code"]  == STATE_CODE) &
            (df["County Code"] == COUNTY_CODE)
            ].copy()

        # No Boston rows in this file
        if boston.empty:
            no_boston_data.append({
                "param": param, "name": name, "year": year,
                "url": url, "national_rows": len(df)
            })
            return "empty"

        # Save filtered Boston rows only
        boston.to_csv(out_path, index=False)
        size_kb = os.path.getsize(out_path) / 1024
        success += 1
        return f"saved ({len(boston):,} rows, {size_kb:.0f} KB)"

    except Exception as e:
        failed.append({
            "param": param, "name": name, "year": year,
            "url": url, "reason": f"Parse error: {e}"
        })
        return "failed"


# ── Save report ────────────────────────────────────────────────
def save_report():
    ts          = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(LOG_DIR, f"download_report_{ts}.txt")
    total       = len(POLLUTANTS) * (END_YEAR - START_YEAR + 1)

    with open(report_path, "w") as f:
        f.write(f"EPA AQS Download Report\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Period: {START_YEAR}–{END_YEAR} | Region: Suffolk County MA (25-025)\n")
        f.write(f"{'='*60}\n\n")

        f.write(f"SUMMARY\n")
        f.write(f"  Total files attempted : {total}\n")
        f.write(f"  Successfully saved    : {success}\n")
        f.write(f"  No Boston data        : {len(no_boston_data)}\n")
        f.write(f"  Failed downloads      : {len(failed)}\n\n")

        if no_boston_data:
            f.write(f"FILES WITH NO BOSTON DATA ({len(no_boston_data)})\n")
            f.write(f"  These files downloaded fine but had 0 rows for Suffolk County.\n")
            f.write(f"  Review these — the pollutant may not have been monitored that year.\n\n")
            for item in no_boston_data:
                f.write(f"  [{item['name']} {item['year']}]\n")
                f.write(f"    National rows : {item['national_rows']:,}\n")
                f.write(f"    URL           : {item['url']}\n\n")

        if failed:
            f.write(f"FAILED DOWNLOADS ({len(failed)})\n")
            f.write(f"  These files could not be downloaded or parsed.\n\n")
            for item in failed:
                f.write(f"  [{item['name']} {item['year']}]\n")
                f.write(f"    Reason : {item['reason']}\n")
                f.write(f"    URL    : {item['url']}\n\n")

    return report_path


# ── Main ───────────────────────────────────────────────────────
def main():
    total = len(POLLUTANTS) * (END_YEAR - START_YEAR + 1)
    print(f"Boston AQI — EPA Download & Filter")
    print(f"Period  : {START_YEAR}–{END_YEAR}")
    print(f"Region  : Suffolk County, MA (state=25, county=025)")
    print(f"Files   : {total} total ({len(POLLUTANTS)} pollutants × {END_YEAR - START_YEAR + 1} years)")
    print(f"Output  : {os.path.abspath(FILTERED_DIR)}\n")

    for param, name in POLLUTANTS.items():
        print(f"\n  ── {name} (param {param}) ──────────────────────────")
        for year in range(START_YEAR, END_YEAR + 1):
            result = download_filter_save(param, name, year)

            if result == "skipped":
                print(f"    {year} → SKIP (already exists)")
            elif result == "empty":
                print(f"    {year} → EMPTY (no Boston rows in national file)")
            elif result == "failed":
                print(f"    {year} → FAILED")
            else:
                print(f"    {year} → ✅ {result}")

            time.sleep(1)  # be polite to EPA server

    # ── Final summary ──────────────────────────────────────────
    print(f"\n{'='*55}")
    print(f"Done.")
    print(f"  Saved    : {success} files")
    print(f"  Empty    : {len(no_boston_data)} files (no Boston data)")
    print(f"  Failed   : {len(failed)} files")

    report_path = save_report()
    print(f"\n  Full report saved to: {report_path}")

    if no_boston_data:
        print(f"\n  ⚠️  Files with no Boston data:")
        for item in no_boston_data:
            print(f"     {item['name']} {item['year']}")

    if failed:
        print(f"\n  ❌ Failed downloads:")
        for item in failed:
            print(f"     {item['name']} {item['year']} — {item['reason']}")

    # Final size check
    import glob
    filtered_files = glob.glob(os.path.join(FILTERED_DIR, "*_boston.csv"))
    total_mb = sum(os.path.getsize(f) for f in filtered_files) / (1024 * 1024)
    print(f"\n  Total filtered data: {len(filtered_files)} files, {total_mb:.1f} MB")


if __name__ == "__main__":
    main()