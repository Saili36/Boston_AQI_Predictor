"""
debug3_weather.py
Checks which weather columns have NaN and how many.
"""

import requests
import pandas as pd

LAT, LON = 42.3601, -71.0589

resp = requests.get(
    "https://archive-api.open-meteo.com/v1/archive",
    params={
        "latitude":        LAT,
        "longitude":       LON,
        "start_date":      "2010-01-01",
        "end_date":        "2010-12-31",
        "hourly": [
            "temperature_2m",
            "relative_humidity_2m",
            "dew_point_2m",
            "wind_speed_10m",
            "surface_pressure",
            "visibility",
        ],
        "wind_speed_unit": "mph",
        "temperature_unit":"fahrenheit",
        "timezone":        "America/New_York",
    },
    timeout=60
)

data = resp.json()["hourly"]
df   = pd.DataFrame({
    "datetime":    pd.to_datetime(data["time"]),
    "temp_f":      data["temperature_2m"],
    "humidity":    data["relative_humidity_2m"],
    "dew_point_f": data["dew_point_2m"],
    "wind_speed":  data["wind_speed_10m"],
    "pressure":    data["surface_pressure"],
    "visibility":  data["visibility"],
})

print(f"Total rows: {len(df)}")
print(f"\nNaN counts per column:")
for col in df.columns:
    n_nan = df[col].isna().sum()
    pct   = n_nan / len(df) * 100
    print(f"  {col:15s}: {n_nan:6,} NaN  ({pct:6.1f}%)")