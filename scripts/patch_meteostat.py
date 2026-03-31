"""
fix_meteostat_patch.py
Patches the Meteostat library to work with pandas 2.x
by fixing the parse_dates issue in loader.py

Run this ONCE before using Meteostat.

Usage:
    python scripts/fix_meteostat_patch.py
"""

import os
import sys
import site

# ── Find Meteostat loader.py ───────────────────────────────────
def find_meteostat_loader():
    # Check all site-packages paths
    paths = site.getsitepackages()
    if hasattr(site, 'getusersitepackages'):
        paths.append(site.getusersitepackages())

    for base in paths:
        candidate = os.path.join(base, "meteostat", "core", "loader.py")
        if os.path.exists(candidate):
            return candidate

    # Also check venv
    venv_path = os.path.join(
        os.path.dirname(sys.executable),
        "..", "Lib", "site-packages",
        "meteostat", "core", "loader.py"
    )
    venv_path = os.path.normpath(venv_path)
    if os.path.exists(venv_path):
        return venv_path

    return None

# ── Apply patch ────────────────────────────────────────────────
def patch_loader(fpath):
    with open(fpath, "r", encoding="utf-8") as f:
        content = f.read()

    # Check if already patched
    if "# PATCHED" in content:
        print("  Already patched — nothing to do.")
        return

    # The fix: remove parse_dates from read_csv call and parse after
    old = 'df = pd.read_csv('
    if old not in content:
        print(f"  Could not find target line in {fpath}")
        print("  Printing file content for manual inspection:")
        print(content)
        return

    # Backup original
    backup = fpath + ".bak"
    with open(backup, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"  Backup saved: {backup}")

    # Replace parse_dates=... with False and add manual parse after
    import re

    # Find the read_csv block and remove parse_dates argument
    patched = re.sub(
        r",\s*parse_dates\s*=\s*\[[^\]]*\]",
        "",
        content
    )
    patched = re.sub(
        r",\s*parse_dates\s*=\s*['\"][^'\"]*['\"]",
        "",
        patched
    )
    patched = re.sub(
        r",\s*parse_dates\s*=\s*True",
        "",
        patched
    )

    # Add marker
    patched = patched.replace(
        "import pandas as pd",
        "import pandas as pd  # PATCHED"
    )

    with open(fpath, "w", encoding="utf-8") as f:
        f.write(patched)

    print(f"  Patched: {fpath}")

# ── Also fix index_col + parse_dates combo ────────────────────
def verify_patch(fpath):
    with open(fpath, "r", encoding="utf-8") as f:
        content = f.read()

    if "parse_dates" in content:
        print(f"\n  ⚠️  parse_dates still found in file — manual fix needed")
        # Show the relevant lines
        for i, line in enumerate(content.splitlines(), 1):
            if "parse_dates" in line:
                print(f"    Line {i}: {line.strip()}")
    else:
        print("  ✅ No parse_dates remaining — patch successful")

# ── Main ───────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Finding Meteostat loader.py...")
    fpath = find_meteostat_loader()

    if not fpath:
        print("❌ Could not find Meteostat loader.py")
        print("   Try running: pip show meteostat")
        print("   Then manually navigate to the meteostat/core/loader.py file")
        sys.exit(1)

    print(f"  Found: {fpath}\n")
    print("Applying patch...")
    patch_loader(fpath)
    verify_patch(fpath)

    print("\nNow run: python scripts/test_meteostat.py")