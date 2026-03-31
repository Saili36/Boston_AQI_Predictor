"""
test_meteostat.py
Quick test to verify Meteostat works for Boston
and check visibility data availability.

Usage:
    pip install meteostat
    python scripts/test_meteostat.py
"""

from meteostat import Point, Hourly
from datetime import datetime
import pandas as pd

# Boston Logan Airport
boston = Point(42.3601, -71.0589, 9)

# Test on just 1 month first
print("Fetching 1 month of hourly data from Meteostat...")
data = Hourly(boston, datetime(2010, 1, 1), datetime(2010, 1, 31))
df   = data.fetch()

print(f"\nTotal rows fetched: {len(df)}")
print(f"Columns: {list(df.columns)}")
print(f"\nNaN counts:")
for col in df.columns:
    n   = df[col].isna().sum()
    pct = n / len(df) * 100
    print(f"  {col:10s}: {n:4} NaN ({pct:5.1f}%)")

print(f"\nSample data:")
print(df[["temp", "rhum", "wspd", "pres", "vism"]].head(10).to_string())
print(f"\nVisibility unit: km (vism column)")
print(f"Visibility range: {df['vism'].min():.1f} – {df['vism'].max():.1f} km")