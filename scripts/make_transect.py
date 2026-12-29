"""Build data/transect.json, the terrain profile drawn in the homepage banner.

Samples USGS 3DEP elevation (public domain) along 40 deg N, from the Continental
Divide to the plains, and block-averages it to several model grid spacings.
Re-run only to change the transect:  python3 scripts/make_transect.py
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

URL = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/getSamples"
LAT = 40.0
LON_WEST = -105.72
LENGTH_KM = 64.0
KM_PER_DEG_LON = 85.394          # WGS84 length of 1 deg longitude at 40 deg N
N = 512                          # 125 m sampling
SPACINGS_KM = [16, 8, 4, 2, 1]   # each divides LENGTH_KM exactly
VIEW_W, VIEW_H = 640.0, 200.0    # SVG viewBox
Z_BASE, Z_TOP = 1200.0, 4200.0   # elevation range mapped to the viewBox, m


def fetch(lons: np.ndarray, chunk: int = 128) -> np.ndarray:
    """Return elevation (m) at each longitude along LAT."""
    z = np.full(lons.size, np.nan)
    for start in range(0, lons.size, chunk):
        pts = [[round(float(x), 6), LAT] for x in lons[start:start + chunk]]
        form = urllib.parse.urlencode({
            "geometry": json.dumps({"points": pts, "spatialReference": {"wkid": 4326}}),
            "geometryType": "esriGeometryMultipoint",
            "returnFirstValueOnly": "true",
            "interpolation": "RSP_BilinearInterpolation",
            "f": "json",
        }).encode()
        with urllib.request.urlopen(URL, data=form, timeout=90) as r:
            for s in json.load(r)["samples"]:
                z[start + int(s["locationId"])] = float(s["value"])
    if np.isnan(z).any():
        raise RuntimeError(f"{int(np.isnan(z).sum())} samples missing")
    return z


def y(z: np.ndarray) -> np.ndarray:
    """Map elevation (m) to SVG y (downward)."""
    return VIEW_H * (1.0 - (z - Z_BASE) / (Z_TOP - Z_BASE))


def main() -> None:
    dx = LENGTH_KM / N
    x_km = (np.arange(N) + 0.5) * dx  # sample at interval centers
    z = fetch(LON_WEST + x_km / KM_PER_DEG_LON)

    px = x_km / LENGTH_KM * VIEW_W
    profile = "M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in zip(px, y(z)))

    grids = []
    for s in SPACINGS_KM:
        cell = z.reshape(int(LENGTH_KM / s), -1).mean(axis=1)  # cell-mean orography
        w = VIEW_W / cell.size
        steps = "".join(f"V{v:.1f}H{(i + 1) * w:.1f}" for i, v in enumerate(y(cell)))
        grids.append({"km": s, "path": f"M0 {VIEW_H:.0f}{steps}V{VIEW_H:.0f}Z",
                      "max_m": int(round(cell.max()))})

    out = {"width": VIEW_W, "height": VIEW_H, "profile": profile,
           "peak_m": int(round(z.max())), "grids": grids}
    path = Path(__file__).resolve().parents[1] / "data" / "transect.json"
    path.write_text(json.dumps(out, indent=1) + "\n")
    print(z.min(), z.max(), x_km[z.argmax()], [(g["km"], g["max_m"]) for g in grids])


if __name__ == "__main__":
    main()
