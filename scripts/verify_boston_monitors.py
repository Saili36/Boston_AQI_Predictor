"""
verify_boston_monitors.py
Checks EPA AQS API to see exactly which pollutants have monitoring
stations in Suffolk County (Boston) and wider Massachusetts.

Usage:
    pip install requests
    python verify_boston_monitors.py

Get a free EPA AQS API key at:
    https://aqs.epa.gov/aqsweb/documents/data_api.html#signup
"""

import requests

EPA_EMAIL = "petebadger3@gmail.com"   # replace with your email
EPA_KEY   = "ochrewren67"    # replace with your AQS key

BASE = "https://aqs.epa.gov/data/api"

POLLUTANTS = {
    "88101": "PM2.5",
    "44201": "Ozone (O3)",
    "42602": "NO2",
    "42101": "CO",
    "42401": "SO2",
}

def check_monitors(state, county=None):
    label = f"county={county}" if county else "all MA"
    print(f"\n{'='*55}")
    print(f"Checking monitors — state={state}, {label}")
    print(f"{'='*55}")

    for code, name in POLLUTANTS.items():
        url = f"{BASE}/monitors/byCounty"
        params = {
            "email":   EPA_EMAIL,
            "key":     EPA_KEY,
            "param":   code,
            "bdate":   "20150101",
            "edate":   "20231231",
            "state":   state,
            "county":  county if county else "000",  # 000 = all counties
        }
        # For all counties we use a different endpoint
        if not county:
            url = f"{BASE}/monitors/byState"
            params.pop("county")

        try:
            r = requests.get(url, params=params, timeout=30)
            data = r.json()
            monitors = data.get("Data", [])
            if monitors:
                sites = list({m.get("site_number", "?") for m in monitors})
                cities = list({m.get("local_site_name", m.get("city_name","?")) for m in monitors})
                print(f"  {name:20s} ✅  {len(monitors)} monitor(s) — {', '.join(cities[:4])}")
            else:
                print(f"  {name:20s} ❌  No monitors found")
        except Exception as e:
            print(f"  {name:20s} ⚠️  Error: {e}")

if __name__ == "__main__":
    # Check 1: Suffolk County only (strict Boston)
    check_monitors(state="25", county="025")

    # Check 2: All Massachusetts (broader region)
    check_monitors(state="25")